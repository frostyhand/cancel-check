#!/usr/bin/env python3
"""Find cancel articles through the public Zendesk Help Center search API (GET /api/v2/help_center/articles/search.json).
Usage: python study/zendesk_find.py data/panel.csv Service1,Service2 ..."""
import csv, json, sys, time, re
import httpx
UA = "AgenticWebCensus/0.1.0 (+https://github.com/frostyhand/agentic-web-census; research; read-only; cancel check)"
panel = {r["service"]: r for r in csv.DictReader(open(sys.argv[1]))}
names = sys.argv[2].split(",")
with httpx.Client(timeout=20, follow_redirects=True, headers={"user-agent": UA}) as c:
    for n in names:
        host = panel[n]["help_host"]
        try:
            r = c.get(f"https://{host}/api/v2/help_center/articles/search.json", params={"query": "cancel", "locale": "en-us", "per_page": 8})
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                print(json.dumps({"service": n, "status": r.status_code})); continue
            res = [(a["title"], a["html_url"]) for a in r.json().get("results", [])]
            print(json.dumps({"service": n, "results": res[:6]}))
        except Exception as e:
            print(json.dumps({"service": n, "error": type(e).__name__}))
        time.sleep(0.5)
