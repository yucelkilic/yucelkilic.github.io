#!/usr/bin/env python3
"""Fetch the publication list from NASA/ADS into content/ads.bib and content/ads.json.

    ADS_TOKEN=... python update_papers.py

GitHub Actions runs this every week. The free token comes from
https://ui.adsabs.harvard.edu/user/settings/token
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import yaml

CONTENT = Path(__file__).resolve().parent / "content"
API = "https://api.adsabs.harvard.edu/v1"


def call(path, token, payload=None):
    request = urllib.request.Request(
        API + path, data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                sys.exit("NASA/ADS rejected the token; create a new one and update ADS_TOKEN")
            if error.code < 500 or attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
        time.sleep(5 * (attempt + 1))


def known_papers():
    """DOIs and bibcodes in papers.bib: ADS finds these papers even if they are not claimed with ORCID."""
    source = (CONTENT / "papers.bib").read_text(encoding="utf-8")
    found = re.findall(r"adsabs\.harvard\.edu/abs/([^\s},\"]+)", source)
    found += re.findall(r"\bdoi\s*=\s*[{\"]+(?:https?://(?:dx\.)?doi\.org/)?(10\.[^\s}\"]+)", source, re.I)
    return sorted({urllib.parse.unquote(x).replace("\\", "") for x in found})


def main():
    token = os.environ.get("ADS_TOKEN", "").strip()
    if not token:
        print("ADS_TOKEN is not set; keeping the current publication list")
        return
    query = yaml.safe_load((CONTENT / "site.yml").read_text(encoding="utf-8"))["ads_query"]
    query += "".join(f' OR identifier:"{x}"' for x in known_papers())
    params = urllib.parse.urlencode({"q": query, "rows": 2000, "sort": "date desc",
                                     "fl": "bibcode,doctype,property,citation_count"})
    docs = call(f"/search/query?{params}", token)["response"]["docs"]
    if not docs:
        sys.exit(f"NASA/ADS found nothing for {query!r}; the current list was kept")

    export = call("/export/bibtexabs", token, {"bibcode": [d["bibcode"] for d in docs], "maxauthor": 0})["export"]
    records = {d["bibcode"]: {"doctype": d["doctype"], "refereed": "REFEREED" in d.get("property", []),
                              "citations": d.get("citation_count") or 0} for d in docs}
    (CONTENT / "ads.bib").write_text(export.strip() + "\n", encoding="utf-8")
    (CONTENT / "ads.json").write_text(
        json.dumps({"updated": date.today().isoformat(), "records": records}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(docs)} records from NASA/ADS")


if __name__ == "__main__":
    main()
