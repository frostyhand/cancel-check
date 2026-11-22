#!/usr/bin/env python3
"""Find each service's official "how to cancel" help article.

Order: the hand-entered seed URL, then archived URLs on the service's own help host
whose path mentions cancelling (Internet Archive CDX index). Each candidate is read
live with the honest user agent, or from the latest archive copy if the live page is
walled or rendered by script. The best-scoring page on the service's own domain wins.
Output: data/help-urls.csv, which is then checked by hand (column `checked`).

Usage: python study/find_help.py data/panel.csv data/help-urls.csv [--only Netflix,Hulu]
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from common import Host, Wayback, decode, page_text, reg_domain, title_of, walled  # noqa: E402

BIG_HOSTS = {"support.google.com", "support.apple.com", "www.amazon.com", "support.microsoft.com", "www.linkedin.com"}
CANCEL_RE = re.compile(r"cancel|terminat|end (?:your|my) (?:membership|subscription)|stop (?:your|my)? ?(?:subscription|service|membership)|turn off auto-?renew|freeze", re.I)
SUBJ_RE = re.compile(r"subscription|membership|plan|service|account|premium|auto-?renew|billing|trial", re.I)
BAD_PATH_RE = re.compile(r"\.(?:png|jpe?g|gif|svg|css|js|pdf|woff2?)(?:$|\?)|/(?:es|fr|de|it|pt|ja|ko|zh|nl|sv|pl|tr)(?:[-_][a-z]{2})?/|[?&](?:lang|locale)=(?!en)|/en-(?:gb|ca|au|in)/|/(?:uk|ca|au|gb)/", re.I)


def score(text: str, title: str, url: str) -> int:
    if len(text) < 250 or not CANCEL_RE.search(text):
        return -1
    s = 0
    if CANCEL_RE.search(title):
        s += 5
    if SUBJ_RE.search(title):
        s += 2
    if CANCEL_RE.search(urlparse(url).path):
        s += 3
    s += min(len(CANCEL_RE.findall(text)), 8)
    if re.search(r"refund|pause|gift|trial|business|enterprise|team", title, re.I):
        s -= 2
    return s


async def read(url: str, h: Host, wb: Wayback) -> tuple[str, str, str, str]:
    """(text, title, source, final_url)."""
    r = await h.get(url)
    text = title = ""
    final = r.get("final") or url
    if r.get("status") == 200 and not walled(r):
        body = decode(r.get("body"))
        text, title = page_text(body), title_of(body)
        if len(text) >= 400:
            return text, title, "live", final
    snap = await wb.closest(url)
    if snap:
        body = decode(snap["body"])
        t2 = page_text(body)
        if len(t2) > len(text):
            return t2, title_of(body), f"wayback:{snap['ts']}", snap["url"]
    return text, title, ("live" if text else "none"), final


async def one(row: dict, client, wb: Wayback, sem) -> dict:
    async with sem:
        h = Host(client)
        dom = reg_domain(row["site"])
        best = {"service": row["service"], "help_url": "", "source": "", "title": "", "score": -1, "how": ""}
        seed = row["help_seed"]
        text, title, src, final = await read(seed, h, wb)
        s = score(text, title, final)
        if s >= 0:
            best.update(help_url=final if reg_domain(urlparse(final).hostname or "") in {dom, reg_domain(row["help_host"])} else seed,
                        source=src, title=title, score=s, how="seed")
        if best["score"] < 8 and row["help_host"] not in BIG_HOSTS:
            urls = await wb.cdx(f"{row['help_host']}/*", r".*[Cc]ancel.*")
            cands = []
            for u in urls:
                if BAD_PATH_RE.search(u) or u.rstrip("/") == seed.rstrip("/"):
                    continue
                path = urlparse(u).path.lower()
                k = (2 if re.search(r"subscription|membership|plan|account|premium", path) else 0) + (1 if "how" in path else 0)
                cands.append((-k, len(u), u))
            for _, _, u in sorted(set(cands))[:4]:
                text, title, src, final = await read(u, h, wb)
                s = score(text, title, final)
                if s > best["score"]:
                    best.update(help_url=u, source=src, title=title, score=s, how="cdx")
        print(f"{row['service']:<24} {best['score']:>3} {best['how']:<5} {best['help_url'][:90]}", file=sys.stderr)
        return best


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("panel")
    ap.add_argument("out")
    ap.add_argument("--only")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.panel)))
    if a.only:
        keep = set(a.only.split(","))
        rows = [r for r in rows if r["service"] in keep]
    async with httpx.AsyncClient(follow_redirects=True, timeout=20, http2=False) as client:
        wb = Wayback(httpx.AsyncClient(follow_redirects=True, timeout=60, headers={"user-agent": "AgenticWebCensus/0.1.0 (research)"}), 4)
        sem = asyncio.Semaphore(16)
        part = Path(a.out + ".part.jsonl")
        have = {json.loads(l)["service"]: json.loads(l) for l in open(part)} if part.exists() else {}
        todo = [r for r in rows if r["service"] not in have]
        res = list(have.values())
        with open(part, "a") as pf:
            for coro in asyncio.as_completed([one(r, client, wb, sem) for r in todo]):
                x = await coro
                pf.write(json.dumps(x) + "\n")
                pf.flush()
                res.append(x)
    order = {r["service"]: i for i, r in enumerate(rows)}
    res.sort(key=lambda r: order[r["service"]])
    out = Path(a.out)
    old = {r["service"]: r for r in csv.DictReader(open(out))} if out.exists() else {}
    for r in res:  # keep hand-checked rows
        if old.get(r["service"], {}).get("checked"):
            r.update({k: old[r["service"]][k] for k in ("help_url", "source", "title", "score", "how", "checked")})
        else:
            r["checked"] = ""
    merged = {**old, **{r["service"]: r for r in res}}
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["service", "help_url", "source", "title", "score", "how", "checked"])
        w.writeheader()
        for r in sorted(merged.values(), key=lambda r: order.get(r["service"], 999)):
            w.writerow({k: r.get(k, "") for k in w.fieldnames})


if __name__ == "__main__":
    asyncio.run(main())
