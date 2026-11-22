#!/usr/bin/env python3
"""Build data/help-urls.csv: hand overrides first, then the finder's pick, then the seed URL.
Usage: python study/merge_help.py"""
import csv, json
from pathlib import Path
D = Path(__file__).resolve().parent.parent / "data"
panel = list(csv.DictReader(open(D / "panel.csv")))
over = {r["service"]: r for r in csv.DictReader(open(D / "help-overrides.csv"))}
found = {}
p = D / "help-urls.csv.part.jsonl"
if p.exists():
    for l in open(p):
        d = json.loads(l); found[d["service"]] = d
with open(D / "help-urls.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["service", "help_url", "how"])
    for r in panel:
        s = r["service"]
        if s in over:
            w.writerow([s, over[s]["help_url"], "hand: " + over[s]["note"]])
        elif s in found and found[s]["score"] >= 0 and found[s]["help_url"]:
            w.writerow([s, found[s]["help_url"], f"finder {found[s]['how']} score {found[s]['score']}"])
        else:
            w.writerow([s, r["help_seed"], "seed, unconfirmed"])
print("ok")
