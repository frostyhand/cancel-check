#!/usr/bin/env python3
"""Record where a crawl runs from (country, region, network) and refuse to go on outside the US.

Usage: python study/vantage.py results/us/vantage-named.json
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

SOURCES = [
    ("https://ipinfo.io/json", lambda d: (d.get("country"), d.get("region"), d.get("city"), d.get("org"))),
    ("https://ipapi.co/json/", lambda d: (d.get("country_code"), d.get("region"), d.get("city"), d.get("org"))),
]


def main():
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    rec = {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for url, pick in SOURCES:
        try:
            d = httpx.get(url, timeout=15, headers={"accept": "application/json"}).json()
            country, region, city, org = pick(d)
            if country:
                rec.update(source=url, country=country, region=region, city=city, network=org)
                break
        except Exception as e:  # try the next source
            rec.setdefault("errors", []).append(f"{url}: {type(e).__name__}")
    out.write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps(rec))
    if rec.get("country") != "US":
        sys.exit(f"vantage point is {rec.get('country')!r}, not US; stopping")


if __name__ == "__main__":
    main()
