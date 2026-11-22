#!/usr/bin/env python3
"""Code each service's cancellation article and probes. Rule-based, no language models.

Cancellation channel, from the help article (only sentences about cancelling, plus
one sentence either side, are read):
  online            the article tells the subscriber to cancel in their account, app or website
  phone, chat, in_person, mail, email
  third_party       subscriptions billed by Apple, Google, Roku, Amazon, a carrier or a partner
                    must be cancelled there
  must_contact      the article says some or all members cannot cancel online
                    ("must call", "cancel in person at your home club", "cannot be cancelled online")
  notice_days       a written notice period, in days
  fee               a cancellation, early termination or buyout fee is mentioned
  retention         a save offer, discount or pause is mentioned on the way out
  auth              signing in or verifying identity is mentioned

Channel class:
  online_selfserve  online, and no must_contact
  online_some       online for some members, contact required for others (must_contact and online)
  contact_required  no online route in the article; phone, chat, in person, mail or email only
  unclear           none of the above found

Usage: python study/classify.py results/run-2026-11-22 [data/hand-check.csv]
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

from protego import Protego

sys.path.insert(0, str(Path(__file__).parent))
from terms_rules import code_terms, sentences  # noqa: E402

CANCEL_S = re.compile(r"cancel|terminat|end (?:your|my|the) (?:membership|subscription|plan|service)|stop (?:your |my )?(?:subscription|service|membership|auto-?renew)|turn off auto-?renew|freeze", re.I)

ONLINE_RE = re.compile(
    r"\b(?:select|click|tap|choose|press|hit)\b[^.]{0,60}\b(?:cancel|end|turn off|stop|manage)|"
    r"cancel[^.]{0,40}\bonline\b|\bonline\b[^.]{0,40}cancel|"
    r"\bgo to\b[^.]{0,60}\b(?:account|settings|membership|subscriptions?|profile|billing|your plan)|"
    r"\b(?:sign|log) ?in\b[^.]{0,80}\b(?:account|settings|membership|subscription)|"
    r"\b(?:account|membership|subscription|billing|profile) (?:page|settings|section|tab|center|centre|management|details)\b|"
    r"\bmanage (?:your )?(?:membership|subscription|plan|account)\b|"
    r"\bcancel (?:membership|subscription|plan|premium)\b|\bcancel(?:lation)? (?:button|link)\b|"
    r"\byour account\b[^.]{0,40}\bcancel|\bin the (?:app|website)\b|\bfrom (?:the|your) (?:app|account|browser)\b|"
    r"\bvia (?:the )?(?:website|app|your account)\b",
    re.I,
)
PHONE_RE = re.compile(r"\bcall\b(?! (?:it|this|that) )|\bphone\b|\btelephone\b|1[-. ]?8[0-9]{2}[-. ][0-9]{3}[-. ][0-9]{4}|\(8[0-9]{2}\)\s?[0-9]{3}-[0-9]{4}", re.I)
CHAT_RE = re.compile(r"\bchat\b|\bmessage us\b|\bsupport agent\b|\bvirtual assistant\b", re.I)
PERSON_RE = re.compile(r"\bin[- ]person\b|\bvisit (?:your |the |a |any )?(?:home )?(?:club|gym|location|store|studio|center|centre|branch|warehouse)|\bfront desk\b|\bat (?:your |the )?(?:home )?(?:club|gym|studio|location|warehouse)\b|\bmembership counter\b", re.I)
MAIL_RE = re.compile(r"\bcertified mail\b|\bby (?:postal )?mail\b|\bmail (?:a|your|the) (?:letter|request|form|notice)|\bwritten (?:notice|request|notification)\b|\bsend (?:us )?a letter\b|\bpostal\b|\bP\.?O\.? Box\b", re.I)
EMAIL_RE = re.compile(r"\bemail (?:us|our|customer|support|member)|\bsend (?:us )?an e-?mail\b|\bby e-?mail\b|@[a-z0-9-]+\.(?:com|net|org)\b", re.I)
THIRD_RE = re.compile(r"\bApp Store\b|\bApple ID\b|\biTunes\b|\bGoogle Play\b|\bRoku\b|\bAmazon (?:Appstore|Channels|Prime Video Channels)\b|\bthird[- ]party\b|\bbilled (?:by|through|via)\b|\bthrough (?:a |your )?(?:partner|provider|carrier|cable)|\bprovider\b|\bSamsung\b|\bVizio\b", re.I)
MUST_RE = re.compile(
    r"\b(?:must|need to|needs to|have to|has to|required to|requires (?:you|members) to|only be able to|can only|may only|only)\b[^.]{0,50}\b(?:call|contact|visit|speak|talk|chat|mail|write|submit (?:a )?written|in[- ]person|by phone|at (?:your |the )?(?:home )?club)|"
    r"\b(?:cannot|can ?not|can't|unable to|not able to|isn't possible to|is not possible to|not possible to)\b[^.]{0,40}\bcancel[^.]{0,40}\bonline\b|"
    r"\bcancel[^.]{0,30}\b(?:cannot|can ?not|can't) be (?:done|completed|processed) online\b|"
    r"\bnot (?:available|possible) online\b|\bonline cancell?ation (?:is )?not\b|"
    r"\bcontact (?:us|customer (?:service|care|support)|member services|your (?:home )?(?:club|gym))\b[^.]{0,40}\bto cancel\b|"
    r"\bto cancel\b[^.]{0,60}\b(?:call|contact|visit|speak (?:with|to)|chat with)\b",
    re.I,
)
NOTICE_RE = re.compile(r"\b(\d{1,3})[- ](?:calendar |business )?days?'?(?:s)? (?:advance |prior |written )*notice\b|\bnotice[^.]{0,20}\b(\d{1,3})[- ](?:calendar |business )?days?\b", re.I)
FEE_RE = re.compile(r"\bcancell?ation fee\b|\bearly termination fee\b|\bETF\b|\bbuy-?out\b|\btermination (?:fee|charge)\b|\bannual (?:fee|membership fee)\b[^.]{0,60}cancel", re.I)
RET_RE = re.compile(r"\b(?:special |exclusive )?offer\b|\bdiscount\b|\bpause\b|\bfreeze\b|\bdowngrade\b|\bbefore you go\b", re.I)
AUTH_RE = re.compile(r"\b(?:sign|log)[- ]?in\b|\bverif(?:y|ication)\b|\bpassword\b|\bone-time (?:code|passcode)\b|\bsecurity (?:code|question)\b|\bauthenticat", re.I)

USER_AGENTS = ["ChatGPT-User", "Claude-User", "Perplexity-User", "Google-Agent", "Amazon-Agent"]


def strip_header(text: str) -> str:
    return text.split("\n\n", 1)[1] if text.startswith("URL: ") and "\n\n" in text else text


def code_help(text: str) -> dict:
    sents = sentences(text)
    idx = [i for i, s in enumerate(sents) if CANCEL_S.search(s)]
    window = sorted({j for i in idx for j in range(max(0, i - 1), min(len(sents), i + 2))})
    zone = [sents[j] for j in window]
    f: dict = {"cancel_sentences": len(idx)}
    ev: dict[str, list[str]] = {}
    for key, rx in [("online", ONLINE_RE), ("phone", PHONE_RE), ("chat", CHAT_RE), ("in_person", PERSON_RE), ("mail", MAIL_RE),
                    ("email", EMAIL_RE), ("third_party", THIRD_RE), ("must_contact", MUST_RE), ("fee", FEE_RE),
                    ("retention", RET_RE), ("auth", AUTH_RE)]:
        hits = [s for s in zone if rx.search(s)]
        if key == "must_contact":  # "contact Apple / your provider to cancel" is third-party billing, not a contact requirement
            hits = [s for s in hits if not THIRD_RE.search(s)]
        f[key] = bool(hits)
        if hits:
            ev[key] = [h[:400] for h in hits[:3]]
    days = []
    for s in zone:
        for m in NOTICE_RE.finditer(s):
            d = int(m.group(1) or m.group(2))
            if 1 <= d <= 120:
                days.append(d)
    f["notice_days"] = max(days) if days else None
    contact = f["phone"] or f["chat"] or f["in_person"] or f["mail"] or f["email"]
    if f["online"] and not f["must_contact"]:
        cls = "online_selfserve"
    elif f["online"] and f["must_contact"]:
        cls = "online_some"
    elif contact or f["must_contact"]:
        cls = "contact_required"
    else:
        cls = "unclear"
    f["class"] = cls
    return {"features": f, "evidence": ev}


def change_password_ok(cp: dict) -> bool:
    fin = (cp.get("final") or "").lower()
    return bool(cp.get("redirects")) and (cp.get("status") or 999) < 400 and "well-known" not in fin and bool(re.search(r"password|security|account|login|signin|profile|settings", fin))


def main(run: str, hand: str | None = None):
    rd = Path(run)
    rows = [json.loads(l) for l in open(rd / "services.jsonl")]
    hand_rows = {r["service"]: r for r in csv.DictReader(open(hand))} if hand and Path(hand).exists() else {}
    out = []
    for r in rows:
        name = re.sub(r"[^a-z0-9]+", "_", r["service"].lower()).strip("_")[:80]
        hp = rd / "help" / f"{name}.txt"
        text = strip_header(hp.read_text(errors="replace")) if hp.exists() else ""
        c = code_help(text) if text else {"features": {"class": "not_measured"}, "evidence": {}}
        tp = rd / "terms" / f"{name}.txt"
        t = code_terms(strip_header(tp.read_text(errors="replace"))) if tp.exists() else None
        rob = (rd / "robots" / f"{name}__main.txt")
        robots = rob.read_text(errors="replace") if rob.exists() else ""
        rp = Protego.parse(robots) if robots else None
        target = r.get("account_probe", {}).get("url") or ""
        ua_block = [u for u in USER_AGENTS if rp and target and not rp.can_fetch(target, u)]
        ap = r.get("account_probe", {})
        vend = ap.get("vendors", [])
        row = {
            "service": r["service"], "category": r["category"], "site": r["site"],
            "help_url": r.get("help", {}).get("url", ""), "help_source": r.get("help", {}).get("source", ""),
            "class": c["features"]["class"],
            **{k: c["features"].get(k) for k in ("online", "phone", "chat", "in_person", "mail", "email", "third_party", "must_contact", "notice_days", "fee", "retention", "auth")},
            "account_url": target, "account_from_help": ap.get("from_help"),
            "account_path_ok": bool(re.search(r"account|cancel|membership|subscription|billing|settings|profile|my-?plan|myaccount|/me/", urlparse(target).netloc.split(".")[0] + urlparse(target).path, re.I))
                               and not re.search(r"community|/discussion|/help|/hc/|/article|/category|/services/|higher-education|/plans|/(?:19|20)[0-9][0-9]/", target, re.I),
            "account_status": ap.get("status"), "account_walled": ap.get("walled"), "account_to_signin": ap.get("to_signin"),
            "account_final": ap.get("final", ""),
            "bot_vendors": ";".join(v for v in vend if v in {"akamai_bot_manager", "human_perimeterx", "datadome", "kasada", "imperva", "cloudflare_bot_management", "cloudflare_challenge", "aws_waf"}),
            "captcha_vendors": ";".join(v for v in vend if v in {"cloudflare_turnstile", "arkose", "recaptcha", "hcaptcha"}),
            "robots_blocks_user_agents_on_account": ";".join(ua_block),
            "robots_names_user_agent": bool(robots and re.search(r"(?im)^\s*user-agent\s*:\s*(?:ChatGPT-User|Claude-User|Perplexity-User|Google-Agent|Amazon-Agent)\b", robots)),
            "terms_found": bool(t),
            "terms_automation_ban": t["features"]["automation_ban"] if t else None,
            "terms_agent_rule": t["features"]["agent_rule"] if t else None,
            "terms_agent_stance": t["stance"] if t else None,
            "change_password_wellknown": change_password_ok(r.get("change_password", {})),
            "cancel_action_markup": bool(r.get("help", {}).get("cancel_action_markup") or r.get("home", {}).get("cancel_action_markup")),
            "evidence": json.dumps(c["evidence"])[:3000],
        }
        hr = hand_rows.get(r["service"])
        if hr and hr.get("class_hand"):
            row["class_auto"] = row["class"]
            row["class"] = hr["class_hand"]
            row["hand_note"] = hr.get("note", "")
        out.append(row)
    cols = list(out[0].keys())
    for extra in ("class_auto", "hand_note"):
        if extra not in cols:
            cols.append(extra)
    with open(rd / "classified.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in sorted(out, key=lambda x: (x["category"], x["service"])):
            w.writerow(row)
    from collections import Counter
    print(Counter(r["class"] for r in out))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
