#!/usr/bin/env python3
"""Print each service's cancel sentences next to its rule class, for the hand check.

Usage: python study/handcheck_view.py results/local [--only Netflix,Hulu] [--class contact_required]
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from classify import CANCEL_S, strip_header  # noqa: E402
from terms_rules import sentences  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--only")
ap.add_argument("--cls")
ap.add_argument("--max", type=int, default=14)
a = ap.parse_args()
rd = Path(a.run)
for r in csv.DictReader(open(rd / "classified.csv")):
    if a.only and r["service"] not in a.only.split(","):
        continue
    if a.cls and r["class"] not in a.cls.split(","):
        continue
    name = re.sub(r"[^a-z0-9]+", "_", r["service"].lower()).strip("_")[:80]
    p = rd / "help" / f"{name}.txt"
    head = p.read_text(errors="replace").split("\n\n", 1)[0].replace("\n", " | ") if p.exists() else "NO TEXT"
    print(f"=== {r['service']} [{r['class']}] {head[:220]}")
    if p.exists():
        ss = sentences(strip_header(p.read_text(errors="replace")))
        hits = [s for s in ss if CANCEL_S.search(s) or re.search(r"\bcall\b|in person|visit|mail|chat|online", s, re.I)]
        for s in hits[: a.max]:
            print("   -", s[:260])
