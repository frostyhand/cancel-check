#!/usr/bin/env python3
"""Cancel Check: fetch what a personal AI agent would meet when asked to cancel a subscription.

Per service (data/panel.csv, help article from data/help-urls.csv):
  1. The official cancellation help article: live with the honest user agent, else the
     latest Internet Archive copy. Saved as plain text for rule-based coding.
  2. Links from that article into the service's own account or cancellation pages.
  3. The first such account page, fetched once without signing in: where it redirects
     (a sign-in page, normally), whether a bot challenge is served, and which bot
     management or CAPTCHA vendors the page loads (from headers, cookies and markup).
  4. robots.txt of the main site and of the help host.
  5. /.well-known/change-password on the main site (the W3C convention that lets
     password managers jump to the change-password page), as the nearest existing
     machine-readable account affordance; and any schema.org CancelAction markup.
  6. The site's terms of use (found from the home page), coded with the same rules as
     Agent Terms Watch.

Read-only. Never signs in, never submits a form. No language models.

Usage: python study/fetch.py --out results/run-2026-11-22 [--only Netflix,Hulu] [--shard 0/4]
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from lxml import html as lhtml
from protego import Protego

sys.path.insert(0, str(Path(__file__).parent))
from common import UA_TOKEN, VERSION, Host, Wayback, decode, now, page_text, reg_domain, title_of, walled  # noqa: E402
from terms_fetch import FALLBACK_PATHS, terms_links  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

ACCOUNT_PATH_RE = re.compile(r"cancel|account|membership|manage|settings|subscription|billing|profile|my-?plan|yourplan|login|sign-?in|myaccount", re.I)
ACCOUNT_SKIP_RE = re.compile(r"/(?:help|hc|support|faq|article|articles|answers|s/article|customer-?care|contact)(?:/|$)|\.(?:pdf|png|jpe?g)$|privacy|cookie|terms", re.I)

# Bot management and CAPTCHA vendors: (name, where, pattern)
VENDORS = [
    ("akamai_bot_manager", "cookie", re.compile(r"^(?:_abck|bm_sz|ak_bmsc|bm_sv)=", re.I)),
    ("human_perimeterx", "cookie", re.compile(r"^_px(?:3|vid|hd|de)?=", re.I)),
    ("human_perimeterx", "body", re.compile(r"px-cloud\.net|px-cdn\.net|window\._pxAppId|/px/client/", re.I)),
    ("datadome", "cookie", re.compile(r"^datadome=", re.I)),
    ("datadome", "header", re.compile(r"^x-datadome", re.I)),
    ("datadome", "body", re.compile(r"js\.datadome\.co|captcha-delivery\.com", re.I)),
    ("kasada", "header", re.compile(r"^x-kpsdk", re.I)),
    ("kasada", "body", re.compile(r"/149e9513-01fa-4fb0-aad4-566afd725d1b/|kpsdk", re.I)),
    ("imperva", "cookie", re.compile(r"^(?:incap_ses_|visid_incap_|reese84)", re.I)),
    ("imperva", "body", re.compile(r"_Incapsula_Resource|/_Incapsula", re.I)),
    ("cloudflare_bot_management", "cookie", re.compile(r"^(?:__cf_bm|cf_clearance)=", re.I)),
    ("cloudflare_challenge", "header", re.compile(r"^cf-mitigated", re.I)),
    ("cloudflare_turnstile", "body", re.compile(r"challenges\.cloudflare\.com/turnstile|cf-turnstile", re.I)),
    ("aws_waf", "cookie", re.compile(r"^aws-waf-token=", re.I)),
    ("aws_waf", "body", re.compile(r"awswaf\.com|AwsWafIntegration", re.I)),
    ("arkose", "body", re.compile(r"arkoselabs\.com|funcaptcha", re.I)),
    ("recaptcha", "body", re.compile(r"google\.com/recaptcha|recaptcha/(?:api|enterprise)\.js|grecaptcha", re.I)),
    ("hcaptcha", "body", re.compile(r"hcaptcha\.com", re.I)),
]
CHALLENGE_VENDORS = {"akamai_bot_manager", "human_perimeterx", "datadome", "kasada", "imperva", "cloudflare_bot_management", "cloudflare_challenge", "aws_waf"}
CAPTCHA_VENDORS = {"cloudflare_turnstile", "arkose", "recaptcha", "hcaptcha"}


def vendors(rec: dict) -> list[str]:
    found = set()
    cookies = rec.get("set_cookie") or []
    headers = rec.get("headers") or {}
    body = decode(rec.get("body"))[:400000]
    for name, where, rx in VENDORS:
        if where == "cookie" and any(rx.search(c.strip()) for c in cookies):
            found.add(name)
        elif where == "header" and any(rx.search(k) for k in headers):
            found.add(name)
        elif where == "body" and rx.search(body):
            found.add(name)
    if headers.get("cf-mitigated", "").lower() == "challenge":
        found.add("cloudflare_challenge")
    return sorted(found)


def account_links(body: str, base: str, dom: str, help_host: str) -> list[str]:
    try:
        doc = lhtml.fromstring(body)
    except Exception:
        return []
    out: list[tuple[int, str]] = []
    for a in doc.xpath("//a[@href]"):
        href = urljoin(base, a.get("href", "")).split("#")[0]
        u = urlparse(href)
        if u.scheme not in ("http", "https") or reg_domain(u.hostname or "") != dom:
            continue
        if (u.hostname or "") == help_host and not re.search(r"account|cancel|manage", u.path, re.I):
            continue
        label = re.sub(r"\s+", " ", a.text_content() or "").strip()
        target = u.path + "?" + u.query + " " + label
        if not ACCOUNT_PATH_RE.search(target) or ACCOUNT_SKIP_RE.search(u.path):
            continue
        rank = 0 if re.search(r"cancel", target, re.I) else 1 if re.search(r"membership|subscription|plan|billing", target, re.I) else 2
        out.append((rank, href))
    seen, res = set(), []
    for _, h in sorted(out):
        if h not in seen:
            seen.add(h)
            res.append(h)
    return res[:5]


CANCEL_WORD = re.compile(r"cancel|terminat|end (?:your|my) (?:membership|subscription)|turn off auto-?renew", re.I)


def thin_article(text: str) -> bool:
    """True when the page has no real cancellation article body (a script-only help centre, a
    collapsed FAQ, a shell): fewer than two lines of eight or more words that mention cancelling."""
    lines = [ln for ln in text.split("\n") if CANCEL_WORD.search(ln) and len(ln.split()) >= 8]
    return len(text) < 400 or len(lines) < 2


RENDER = False
_browser = None
_render_sem = asyncio.Semaphore(3)


async def render(url: str) -> tuple[str, int | None]:
    """Last resort for help centres that only render with JavaScript: headless Chrome, same honest user agent."""
    global _browser
    from common import UA
    async with _render_sem:
        try:
            if _browser is None:
                from playwright.async_api import async_playwright
                pw = await async_playwright().start()
                _browser = await pw.chromium.launch()
            ctx = await _browser.new_context(user_agent=UA, locale="en-US", viewport={"width": 1280, "height": 900})
            page = await ctx.new_page()
            resp = await page.goto(url, wait_until="load", timeout=35000)
            await page.wait_for_timeout(4000)
            html = await page.content()
            await ctx.close()
            return html, (resp.status if resp else None)
        except Exception:
            return "", None


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:80]


async def get_robots(h: Host, wb: Wayback, origin: str) -> tuple[str, str]:
    r = await h.get(origin + "/robots.txt")
    if r.get("status") == 200 and "html" not in r.get("type", "") and not walled(r):
        return decode(r["body"]), "live"
    snap = await wb.closest(f"{urlparse(origin).hostname}/robots.txt")
    if snap and b"<html" not in snap["body"][:500].lower():
        return decode(snap["body"]), f"wayback:{snap['ts']}"
    return "", "none"


def probe_summary(r: dict) -> dict:
    final = r.get("final") or ""
    body = decode(r.get("body"))
    return {
        "url": r["url"], "status": r.get("status"), "error": r.get("error"), "final": final,
        "redirects": len(r.get("chain") or []), "walled": walled(r), "title": title_of(body),
        "to_signin": bool(re.search(r"log-?in|sign-?in|signon|auth|sso|account/(?:login|signin)|identity|oauth|/u/login", final, re.I))
                     or bool(re.search(r"<input[^>]+type=[\"']?password", body, re.I)),
        "vendors": vendors(r),
        "server": (r.get("headers") or {}).get("server", ""),
    }


async def one(row: dict, help_url: str, client, wb: Wayback, out: Path, sem) -> dict:
    async with sem:
        h = Host(client)
        dom = reg_domain(row["site"])
        origin = "https://www." + row["site"] if row["site"].count(".") == 1 else "https://" + row["site"]
        name = slug(row["service"])
        res: dict = {"service": row["service"], "category": row["category"], "site": row["site"], "help_host": row["help_host"],
                     "ts": now(), "v": VERSION}

        # robots.txt, main site and help host
        robots_main, src = await get_robots(h, wb, origin)
        res["robots_main"] = {"source": src, "bytes": len(robots_main)}
        (out / "robots" / f"{name}__main.txt").write_text(robots_main)
        help_origin = "https://" + row["help_host"]
        if row["help_host"] != urlparse(origin).hostname:
            robots_help, src = await get_robots(h, wb, help_origin)
        else:
            robots_help = robots_main
        res["robots_help"] = {"source": src, "bytes": len(robots_help)}
        (out / "robots" / f"{name}__help.txt").write_text(robots_help)
        ours = Protego.parse(robots_main) if robots_main else None

        # 1. help article
        hp: dict = {"url": help_url}
        body = ""
        if help_url:
            r = await h.get(help_url, keep_headers=True)
            hp.update(status=r.get("status"), final=r.get("final"), walled=walled(r), vendors=vendors(r))
            if r.get("status") == 200 and not hp["walled"]:
                body = decode(r["body"])
                hp["source"] = "live"
            text = page_text(body) if body else ""
            if len(text) < 400:
                snap = await wb.closest(help_url)
                if snap and len(page_text(decode(snap["body"]))) > len(text):
                    body = decode(snap["body"])
                    hp["source"] = f"wayback:{snap['ts']}"
                    text = page_text(body)
            if RENDER and thin_article(text):
                rbody, rstatus = await render(help_url)
                if rbody and len(page_text(rbody)) > len(text) and not walled({"status": rstatus, "body": rbody.encode()}):
                    body = rbody
                    hp["source"] = "rendered"
                    text = page_text(body)
            hp["chars"] = len(text)
            hp["title"] = title_of(body)
            hp["cancel_action_markup"] = bool(re.search(r"\"@type\"\s*:\s*\"CancelAction\"|schema\.org/CancelAction", body))
            if text:
                (out / "help" / f"{name}.txt").write_text(f"URL: {help_url}\nSOURCE: {hp.get('source')}\nTITLE: {hp['title']}\n\n{text}")
                hp["sha256"] = hashlib.sha256(text.encode()).hexdigest()
        res["help"] = hp

        # 2. account links from the article
        links = account_links(body, hp.get("final") or help_url, dom, row["help_host"]) if body else []
        res["account_links"] = links

        # 3. account page probe (no sign-in)
        target = links[0] if links else origin + "/account"
        path = urlparse(target).path or "/"
        res["robots_account"] = {}
        for t in ["ChatGPT-User", "Claude-User", "Perplexity-User", "Google-Agent", "Amazon-Agent"]:
            rp = Protego.parse(robots_main) if robots_main else None
            res["robots_account"][t] = rp.can_fetch(target, t) if rp else None
        if ours is None or ours.can_fetch(target, UA_TOKEN):
            r = await h.get(target, keep_headers=True)
            res["account_probe"] = probe_summary(r)
        else:
            res["account_probe"] = {"url": target, "robots_disallow_us": True}
        res["account_probe"]["from_help"] = bool(links)
        res["account_probe"]["path"] = path

        # 5. /.well-known/change-password and CancelAction on the home page
        r = await h.get(origin + "/.well-known/change-password", keep_headers=True)
        res["change_password"] = {"status": r.get("status"), "final": r.get("final"), "redirects": len(r.get("chain") or []),
                                  "supported": r.get("status") in (200, 401, 403) and len(r.get("chain") or []) > 0}

        # 6. terms of use, from the home page (same discovery as Agent Terms Watch)
        home = await h.get(origin + "/", keep_headers=True)
        res["home"] = {"status": home.get("status"), "final": home.get("final"), "walled": walled(home), "vendors": vendors(home)}
        home_body = decode(home.get("body")) if home.get("status") == 200 and not walled(home) else ""
        res["home"]["cancel_action_markup"] = bool(re.search(r"\"@type\"\s*:\s*\"CancelAction\"", home_body))
        if not home_body:
            snap = await wb.closest(urlparse(origin).hostname + "/")
            if snap:
                home_body = decode(snap["body"])
                res["home"]["wayback_ts"] = snap["ts"]
        cands = [c for c in terms_links(home_body, home.get("final") or origin + "/", origin) if c[1] == "use"] if home_body else []
        if not cands:
            cands = [(5, "use", origin + p) for p in FALLBACK_PATHS[:6]]
        res["terms"] = {}
        for score, _, url in cands[:5]:
            r = await h.get(url)
            text, src = "", None
            if r.get("status") == 200 and not walled(r):
                text, src = page_text(decode(r["body"])), "live"
            if len(text) < 1500 and score < 5:
                snap = await wb.closest(url)
                if snap:
                    t2 = page_text(decode(snap["body"]))
                    if len(t2) > len(text):
                        text, src = t2, f"wayback:{snap['ts']}"
            if len(text) >= 1500:
                (out / "terms" / f"{name}.txt").write_text(f"URL: {url}\nSOURCE: {src}\n\n{text}")
                res["terms"] = {"url": url, "source": src, "chars": len(text)}
                break
        return res


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=str(ROOT / "data" / "panel.csv"))
    ap.add_argument("--help-urls", default=str(ROOT / "data" / "help-urls.csv"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--only")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--render", action="store_true", help="render thin help articles in headless Chrome (needs playwright)")
    a = ap.parse_args()
    global RENDER
    RENDER = a.render
    rows = list(csv.DictReader(open(a.panel)))
    help_urls = {r["service"]: r["help_url"] for r in csv.DictReader(open(a.help_urls))}
    if a.only:
        keep = set(a.only.split(","))
        rows = [r for r in rows if r["service"] in keep]
    i, n = map(int, a.shard.split("/"))
    rows = rows[i::n]
    out = Path(a.out)
    for d in ("help", "robots", "terms"):
        (out / d).mkdir(parents=True, exist_ok=True)
    done = set()
    if (out / "services.jsonl").exists():
        done = {json.loads(l)["service"] for l in open(out / "services.jsonl")}
        rows = [r for r in rows if r["service"] not in done]
    async with httpx.AsyncClient(follow_redirects=True, timeout=20, http2=False,
                                 limits=httpx.Limits(max_connections=40, max_keepalive_connections=10)) as client:
        wb = Wayback(httpx.AsyncClient(follow_redirects=True, timeout=60, headers={"user-agent": "AgenticWebCensus/0.1.0 (research)"}), 5)
        sem = asyncio.Semaphore(12)
        with open(out / "services.jsonl", "a") as f:
            for k, coro in enumerate(asyncio.as_completed([one(r, help_urls.get(r["service"], ""), client, wb, out, sem) for r in rows]), 1):
                try:
                    res = await coro
                except Exception as e:
                    print("error", type(e).__name__, e, file=sys.stderr)
                    continue
                f.write(json.dumps(res) + "\n")
                f.flush()
                print(f"{k}/{len(rows)} {res['service']}", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
