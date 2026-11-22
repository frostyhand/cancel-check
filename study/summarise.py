#!/usr/bin/env python3
"""Headline numbers for one Cancel Check run (reads <run>/classified.csv).

Usage: python study/summarise.py results/us > results/us/summary.md
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def b(v) -> bool:
    return str(v) == "True"


def pct(n: int, d: int) -> str:
    return f"{n} of {d} ({100 * n / d:.1f}%)" if d else "0 of 0"


def main(run: str):
    rd = Path(run)
    rows = list(csv.DictReader(open(rd / "classified.csv")))
    vant = [json.loads(p.read_text()) for p in sorted(rd.glob("vantage-*.json"))]
    m = [r for r in rows if r["class"] != "not_measured"]
    print(f"# Cancel Check: run summary\n")
    if vant:
        v = vant[0]
        print(f"Vantage point: {v.get('country')}, {v.get('region')}, {v.get('network')} (checked {v.get('checked_at')})\n")
    print(f"Services in panel: {len(rows)}. Cancellation article read: {len(m)}.\n")

    print("## How the official help article says to cancel\n")
    c = Counter(r["class"] for r in m)
    for k in ("online_selfserve", "online_some", "contact_required", "unclear"):
        print(f"- {k}: {pct(c[k], len(m))}")
    print()
    print("| Category | Services | Online self-serve | Online for some | Contact required | Unclear |\n|---|---|---|---|---|---|")
    by = defaultdict(list)
    for r in m:
        by[r["category"]].append(r)
    for cat, rs in sorted(by.items(), key=lambda x: -len(x[1])):
        cc = Counter(r["class"] for r in rs)
        print(f"| {cat} | {len(rs)} | {cc['online_selfserve']} | {cc['online_some']} | {cc['contact_required']} | {cc['unclear']} |")
    print()
    for k in ("contact_required", "online_some"):
        names = sorted(r["service"] for r in m if r["class"] == k)
        print(f"**{k}:** {', '.join(names) or 'none'}\n")
    print(f"- Notice period stated: {pct(sum(1 for r in m if r['notice_days']), len(m))}")
    print(f"- Fee mentioned on the way out (cancellation, termination, buyout or annual fee): {pct(sum(b(r['fee']) for r in m), len(m))}")
    print(f"- Save offer, discount or pause mentioned: {pct(sum(b(r['retention']) for r in m), len(m))}")
    print(f"- Third-party billing caveat (Apple, Google, Roku, carrier, partner): {pct(sum(b(r['third_party']) for r in m), len(m))}\n")

    print("## What an agent meets at the account page (no sign-in)\n")
    probed = [r for r in rows if r["account_status"] and b(r.get("account_path_ok"))]
    print(f"Account or cancellation page fetched: {len(probed)} (link taken from the help article for {sum(b(r['account_from_help']) for r in probed)}).\n")
    print(f"- Sent to a sign-in page: {pct(sum(b(r['account_to_signin']) for r in probed), len(probed))}")
    print(f"- Bot challenge or block served to an honest, declared client: {pct(sum(b(r['account_walled']) for r in probed), len(probed))}")
    bv = [r for r in probed if r["bot_vendors"]]
    print(f"- Bot management vendor detected on that page: {pct(len(bv), len(probed))}")
    vc = Counter(v for r in bv for v in r["bot_vendors"].split(";"))
    print("  - " + ", ".join(f"{k} {n}" for k, n in vc.most_common()))
    cv = [r for r in probed if r["captcha_vendors"]]
    print(f"- CAPTCHA script detected: {pct(len(cv), len(probed))}\n")

    print("## Rules for agents\n")
    acct = [r for r in rows if b(r.get("account_path_ok"))]
    print(f"Account or cancellation URL known for {len(acct)} services.\n")
    blocked = [r for r in acct if r["robots_blocks_user_agents_on_account"]]
    print(f"- robots.txt disallows at least one user-triggered agent token on the account path: {pct(len(blocked), len(acct))}")
    allfive = [r for r in blocked if len(r["robots_blocks_user_agents_on_account"].split(";")) == 5]
    print(f"  - all five tokens: {pct(len(allfive), len(acct))}")
    tc = Counter(t for r in blocked for t in r["robots_blocks_user_agents_on_account"].split(";"))
    print("  - " + ", ".join(f"{k} {n}" for k, n in tc.most_common()))
    print(f"- robots.txt names a user-triggered agent token: {pct(sum(b(r['robots_names_user_agent']) for r in rows), len(rows))}")
    t = [r for r in rows if b(r["terms_found"])]
    print(f"- Terms of use read: {len(t)}; broad 'automated means' clause: {pct(sum(b(r['terms_automation_ban']) for r in t), len(t))}; explicit AI agent rule: {pct(sum(b(r['terms_agent_rule']) for r in t), len(t))}\n")

    print("## Machine-readable affordances\n")
    print(f"- /.well-known/change-password leads to an account or password page: {pct(sum(b(r['change_password_wellknown']) for r in rows), len(rows))}")
    print(f"- schema.org CancelAction markup on the help article or home page: {pct(sum(b(r['cancel_action_markup']) for r in rows), len(rows))}")


if __name__ == "__main__":
    main(sys.argv[1])
