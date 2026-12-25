import json
import re
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# ================================================================
# ZERO-COST AUTO JOB FETCHER FOR NOUNEMPLOYMENT
# Sources: Remotive API, Arbeitnow API, Jobicy API, Google News RSS
# Extracts HR emails/phones & classifies IT / Non-IT (Voice/Non-Voice)
# ================================================================

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NoUnemploymentBot/1.0)"}

def fetch_url(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def strip_html(text):
    return re.sub(r"<[^>]+>", " ", text or "").strip()

def extract_contact(text):
    if not text:
        return "", ""
    # Extract HR / recruiter email
    emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    email = emails[0] if emails else ""
    # Extract Indian mobile number (+91 or 10 digits starting with 6-9)
    phones = re.findall(r"(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b", text)
    phone = phones[0] if phones else ""
    return email, phone

def classify_job(title, desc="", tags_text=""):
    hay = f"{title} {desc} {tags_text}".lower()

    # Determine Group & Category
    group = "IT"
    category = "Software Development"
    if any(k in hay for k in ["voice process", "inbound voice", "outbound voice", "telecaller", "telesales", "call center"]):
        group, category = "NonIT", "BPO — Voice"
    elif any(k in hay for k in ["non-voice", "non voice", "chat support", "email support", "back office", "data entry"]):
        group, category = "NonIT", "BPO — Non-Voice"
    elif any(k in hay for k in ["bpo", "customer care", "customer service", "customer support"]):
        group, category = "NonIT", "Customer Service"
    elif any(k in hay for k in ["nurse", "nursing", "gnm", "icu", "hospital", "clinical", "medical"]):
        group, category = "NonIT", "Nursing"
    elif any(k in hay for k in ["account", "tally", "gst", "finance", "audit", "payroll"]):
        group, category = "NonIT", "Accounting"
    elif any(k in hay for k in ["bank", "kyc", "loan", "credit officer", "branch"]):
        group, category = "NonIT", "Banking"
    elif any(k in hay for k in ["hr ", "recruiter", "talent acquisition", "human resource"]):
        group, category = "NonIT", "Human Resources"
    elif any(k in hay for k in ["warehouse", "packer", "picker", "delivery", "logistics", "dispatch", "driver"]):
        group, category = "NonIT", "Logistics"
    elif any(k in hay for k in ["iti", "electrician", "fitter", "welder", "diploma", "technician", "maintenance"]):
        group, category = "NonIT", "Skilled Trades"
    elif any(k in hay for k in ["teacher", "tutor", "faculty", "lecturer"]):
        group, category = "NonIT", "Teaching"
    elif any(k in hay for k in ["sales", "marketing", "seo", "social media", "business development"]):
        group, category = "NonIT", "Digital Marketing"
    elif any(k in hay for k in ["sql", "pl/sql", "oracle", "dba", "postgres", "mysql"]):
        group, category = "IT", "Database Development"
    elif any(k in hay for k in ["data analyst", "power bi", "tableau", "mis", "excel"]):
        group, category = "IT", "Data Analytics"
    elif any(k in hay for k in ["data engineer", "etl", "snowflake", "databricks", "spark"]):
        group, category = "IT", "Data Engineering"
    elif any(k in hay for k in ["qa ", "tester", "selenium", "automation test", "sdet"]):
        group, category = "IT", "Testing & QA"
    elif any(k in hay for k in ["aws", "azure", "gcp", "cloud", "devops", "kubernetes"]):
        group, category = "IT", "Cloud Computing"
    elif any(k in hay for k in ["react", "angular", "vue", "frontend", "front-end", "ui developer"]):
        group, category = "IT", "Frontend Development"
    elif any(k in hay for k in ["python", "java", "node", "backend", "back-end", ".net", "golang"]):
        group, category = "IT", "Backend Development"
    elif any(k in hay for k in ["support", "help desk", "service desk", "l1", "l2"]):
        group, category = "IT", "IT Support"

    # Special tags
    special = []
    if any(k in hay for k in ["intern", "internship", "trainee", "ppo"]):
        special.append("Internships")
    if any(k in hay for k in ["walk-in", "walkin", "walk in drive"]):
        special.append("Walk-In Jobs")
    if any(k in hay for k in ["fresher", "0-1", "0-2", "junior", "graduate", "entry level"]):
        special.append("Fresher Jobs")
    if any(k in hay for k in ["10th", "12th", "hsc", "ssc"]):
        special.append("10th/12th Pass")
    if any(k in hay for k in ["diploma", "iti", "gnm"]):
        special.append("Diploma Jobs")
    if any(k in hay for k in ["remote", "work from home", "wfh"]):
        special.append("Work From Home")

    # Scam risk warning check
    scam_flag = any(k in hay for k in ["registration fee", "security deposit", "pay to apply", "whatsapp only guaranteed"])

    # Experience guess
    min_exp, exp_label = 0, "0–2 yrs"
    if "5+" in hay or "senior" in hay or "lead" in hay or "staff" in hay:
        min_exp, exp_label = 5, "5+ yrs"
    elif "3+" in hay or "3-5" in hay:
        min_exp, exp_label = 3, "3–5 yrs"
    elif "1-3" in hay or "2+" in hay:
        min_exp, exp_label = 1, "1–3 yrs"
    elif "fresher" in hay or "intern" in hay:
        min_exp, exp_label = 0, "Fresher"

    return group, category, list(set(special)), min_exp, exp_label, scam_flag

def days_since(date_str):
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - dt).days)
    except Exception:
        return 1

def fetch_remotive():
    jobs = []
    try:
        data = json.loads(fetch_url("https://remotive.com/api/remote-jobs?limit=150"))
        for idx, j in enumerate(data.get("jobs", [])):
            title = j.get("title", "").strip()
            company = j.get("company_name", "Employer").strip()
            raw_desc = strip_html(j.get("description", ""))
            email, phone = extract_contact(raw_desc)
            desc = raw_desc[:260]
            tags = j.get("tags", [])
            group, category, special, min_exp, exp_label, scam_flag = classify_job(title, desc, " ".join(tags))
            if "Work From Home" not in special:
                special.append("Work From Home")
            jobs.append({
                "id": f"rem-{j.get('id', idx)}",
                "title": title,
                "company": company,
                "group": group,
                "category": category,
                "source": "Remotive",
                "isDirect": False,
                "location": j.get("candidate_required_location") or "Remote",
                "mode": "Remote",
                "type": (j.get("job_type") or "Full-time").replace("_", " ").title(),
                "salary": j.get("salary") or "Not disclosed",
                "minExp": min_exp,
                "expLabel": exp_label,
                "daysAgo": 1,
                "special": special,
                "applyUrl": j.get("url", "#"),
                "skills": tags[:5] if tags else [category],
                "hrEmail": email,
                "hrPhone": phone,
                "scamFlag": scam_flag,
                "desc": desc or "Apply directly on the linked career page."
            })
    except Exception as e:
        print("Remotive error:", e)
    return jobs

def fetch_arbeitnow():
    jobs = []
    try:
        data = json.loads(fetch_url("https://www.arbeitnow.com/api/job-board-api"))
        for idx, j in enumerate(data.get("data", [])[:150]):
            title = (j.get("title") or "").strip()
            company = (j.get("company_name") or "Employer").strip()
            raw_desc = strip_html(j.get("description", ""))
            email, phone = extract_contact(raw_desc)
            desc = raw_desc[:260]
            tags = j.get("tags") or []
            group, category, special, min_exp, exp_label, scam_flag = classify_job(title, desc, " ".join(tags))
            is_remote = bool(j.get("remote"))
            if is_remote and "Work From Home" not in special:
                special.append("Work From Home")
            job_types = j.get("job_types") or []
            j_type = job_types[0] if isinstance(job_types, list) and job_types else "Full-time"
            jobs.append({
                "id": f"arb-{idx}-{re.sub(r'[^a-z0-9]', '', title.lower())[:12]}",
                "title": title,
                "company": company,
                "group": group,
                "category": category,
                "source": "Arbeitnow",
                "isDirect": False,
                "location": j.get("location") or ("Remote" if is_remote else "Europe / Remote"),
                "mode": "Remote" if is_remote else "On-site",
                "type": j_type,
                "salary": "Not disclosed",
                "minExp": min_exp,
                "expLabel": exp_label,
                "daysAgo": 1,
                "special": special,
                "applyUrl": j.get("url") or "#",
                "skills": tags[:5] if tags else [category],
                "hrEmail": email,
                "hrPhone": phone,
                "scamFlag": scam_flag,
                "desc": desc or "Apply directly on the linked career page."
            })
    except Exception as e:
        print("Arbeitnow error:", e)
    return jobs

def fetch_jobicy():
    jobs = []
    try:
        data = json.loads(fetch_url("https://jobicy.com/api/v2/remote-jobs?count=50"))
        for idx, j in enumerate(data.get("jobs", [])):
            title = (j.get("jobTitle") or "").strip()
            company = (j.get("companyName") or "Employer").strip()
            raw_desc = strip_html(j.get("jobDescription", ""))
            email, phone = extract_contact(raw_desc)
            desc = raw_desc[:260]
            tags = j.get("jobIndustry") or []
            if isinstance(tags, str):
                tags = [tags]
            group, category, special, min_exp, exp_label, scam_flag = classify_job(title, desc, " ".join(tags))
            if "Work From Home" not in special:
                special.append("Work From Home")
            jobs.append({
                "id": f"jbc-{j.get('id', idx)}",
                "title": title,
                "company": company,
                "group": group,
                "category": category,
                "source": "Jobicy",
                "isDirect": False,
                "location": j.get("jobGeo") or "Remote",
                "mode": "Remote",
                "type": (j.get("jobType") or ["Full-time"])[0] if isinstance(j.get("jobType"), list) else "Full-time",
                "salary": "Not disclosed",
                "minExp": min_exp,
                "expLabel": exp_label,
                "daysAgo": 1,
                "special": special,
                "applyUrl": j.get("url", "#"),
                "skills": tags[:5] if tags else [category],
                "hrEmail": email,
                "hrPhone": phone,
                "scamFlag": scam_flag,
                "desc": desc or "Apply directly on the linked career page."
            })
    except Exception as e:
        print("Jobicy error:", e)
    return jobs

def fetch_himalayas():
    jobs = []
    try:
        data = json.loads(fetch_url("https://himalayas.app/jobs/api?limit=50"))
        for idx, j in enumerate(data.get("jobs", [])):
            title = (j.get("title") or "").strip()
            company = (j.get("companyName") or "Employer").strip()
            raw_desc = strip_html(j.get("description", ""))
            email, phone = extract_contact(raw_desc)
            desc = raw_desc[:260]
            tags = j.get("categories") or []
            group, category, special, min_exp, exp_label, scam_flag = classify_job(title, desc, " ".join(tags))
            if "Work From Home" not in special:
                special.append("Work From Home")
            loc_list = j.get("locationRestrictions") or []
            location = ", ".join(loc_list[:2]) if loc_list else "Worldwide / Remote"
            jobs.append({
                "id": f"him-{idx}-{re.sub(r'[^a-z0-9]', '', title.lower())[:12]}",
                "title": title,
                "company": company,
                "group": group,
                "category": category,
                "source": "Himalayas",
                "isDirect": False,
                "location": location,
                "mode": "Remote",
                "type": "Full-time",
                "salary": "Not disclosed",
                "minExp": min_exp,
                "expLabel": exp_label,
                "daysAgo": 1,
                "special": special,
                "applyUrl": j.get("applicationLink") or j.get("guid") or "#",
                "skills": tags[:5] if tags else [category],
                "hrEmail": email,
                "hrPhone": phone,
                "scamFlag": scam_flag,
                "desc": desc or "Apply directly on the linked career page."
            })
    except Exception as e:
        print("Himalayas error:", e)
    return jobs

def fetch_rss_queries():
    queries = [
        ("walk-in drive Bengaluru Hyderabad Chennai hiring", "Walk-In Jobs", "On-site"),
        ("BPO voice process jobs Hyderabad Bengaluru hiring", "BPO — Voice", "On-site"),
        ("non voice chat support back office jobs India hiring", "BPO — Non-Voice", "Hybrid"),
        ("fresher IT jobs SQL Python Java India 2026 apply", "Fresher Jobs", "Hybrid"),
        ("banking jobs HDFC ICICI Axis KYC officer India hiring", "Banking", "On-site"),
        ("staff nurse nursing pharmacy hospital jobs India hiring", "Nursing", "On-site"),
        ("data analyst Power BI Excel MIS jobs India hiring", "Data Analytics", "Hybrid"),
        ("internship fresher jobs India 2026 apply", "Internships", "Hybrid"),
        ("diploma ITI electrician technician jobs India", "Diploma Jobs", "On-site"),
        ("customer support telecaller work from home India", "Work From Home", "Remote"),
        ("site:naukri.com/job-listings fresher OR developer OR BPO India", "Naukri", "Hybrid"),
        ("site:linkedin.com/jobs/view hiring India fresher OR analyst OR engineer", "LinkedIn", "Hybrid"),
        ("walk-in interview Hyderabad Bengaluru HR contact email phone", "Walk-In Jobs", "On-site"),
    ]
    jobs = []
    for q, hint_tag, mode in queries:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            xml_text = fetch_url(url)
            root = ET.fromstring(xml_text)
            for idx, item in enumerate(root.findall(".//item")[:15]):
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "#").strip()
                pub = item.findtext("pubDate") or ""
                raw_desc = strip_html(item.findtext("description") or "")
                email, phone = extract_contact(f"{title} {raw_desc}")
                d_ago = days_since(pub)
                if d_ago > 30:
                    continue
                group, category, special, min_exp, exp_label, scam_flag = classify_job(title, f"{hint_tag} {raw_desc}")
                if hint_tag in ("Walk-In Jobs", "Internships", "Diploma Jobs") and hint_tag not in special:
                    special.append(hint_tag)
                city = "India"
                for c in ["Bengaluru", "Hyderabad", "Chennai", "Pune", "Mumbai", "Delhi NCR"]:
                    if c.lower() in title.lower():
                        city = c
                        break
                source_label = hint_tag if hint_tag in ("Naukri", "LinkedIn") else "Public Feed"
                jobs.append({
                    "id": f"rss-{abs(hash(link)) % 1000000}",
                    "title": title.split(" - ")[0][:110],
                    "company": title.split(" - ")[-1][:40] if " - " in title else "Hiring News",
                    "group": group,
                    "category": category,
                    "source": source_label,
                    "isDirect": False,
                    "location": city,
                    "mode": mode,
                    "type": "Internship" if hint_tag == "Internships" else "Full-time",
                    "salary": "Not disclosed",
                    "minExp": min_exp,
                    "expLabel": exp_label,
                    "daysAgo": d_ago,
                    "special": special,
                    "applyUrl": link,
                    "skills": [category],
                    "hrEmail": email,
                    "hrPhone": phone,
                    "scamFlag": scam_flag,
                    "desc": raw_desc[:240] or f"Latest update discovered via {source_label} ({hint_tag}). Verify employer details before applying."
                })
        except Exception as e:
            print("RSS error:", q, e)
    return jobs

def main():
    all_jobs = []
    all_jobs.extend(fetch_remotive())
    all_jobs.extend(fetch_arbeitnow())
    all_jobs.extend(fetch_jobicy())
    all_jobs.extend(fetch_himalayas())
    all_jobs.extend(fetch_rss_queries())

    # Deduplicate by normalized title + company
    seen = set()
    clean = []
    for j in all_jobs:
        key = re.sub(r"[^a-z0-9]", "", (j["title"] + j["company"]).lower())
        if not key or key in seen:
            continue
        seen.add(key)
        clean.append(j)

    # Sort newest first
    clean.sort(key=lambda x: x.get("daysAgo", 99))

    with open("jobs.json", "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(clean)} unique jobs to jobs.json")

if __name__ == "__main__":
    main()
