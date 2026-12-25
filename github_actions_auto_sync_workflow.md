name: Update Jobs Automatically

on:
  schedule:
    - cron: "0 */6 * * *"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  fetch-and-commit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: python scripts/fetch_jobs.py
      - run: |
          git config user.name "NoUnemployment Bot"
          git config user.email "actions@github.com"
          git add jobs.json
          git diff --staged --quiet || (git commit -m "auto-update jobs.json" && git push)