"""Shared fetch helpers for Cancel Check (adapted from Agent Terms Watch, same author).

Read-only, honest user agent, one request at a time per host with a pause, robots.txt
respected for our own token. No language models anywhere in this study.
"""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
from lxml import html as lhtml

VERSION = "0.1.0"
UA = f"AgenticWebCensus/{VERSION} (+https://github.com/frostyhand/agentic-web-census; research; read-only; cancel check)"
UA_TOKEN = "AgenticWebCensus"
TIMEOUT = 20.0
MAX_PAGE = 4 * 1024 * 1024
PAUSE = 1.0

WALL_STATUSES = {401, 403, 405, 418, 429, 451, 503}
WALL_BODY_RE = re.compile(
    r"Just a moment\.\.\.|cf-chl|challenge-platform|px-captcha|_pxCaptcha|Access Denied</|"
    r"Request unsuccessful\. Incapsula|captcha-delivery|Pardon Our Interruption|"
    r"Robot or human\?|<title>Access Denied|Please verify you are a human|Are you a robot",
    re.I,
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def decode(b: bytes | None) -> str:
    return (b or b"").decode("utf-8", errors="replace")


def page_text(body: str) -> str:
    try:
        doc = lhtml.fromstring(body)
    except Exception:
        return ""
    for bad in doc.xpath("//script|//style|//noscript|//svg|//template"):
        bad.drop_tree()
    for blk in doc.xpath("//p|//li|//div|//br|//h1|//h2|//h3|//h4|//h5|//h6|//tr|//section|//article|//ol|//ul"):
        blk.tail = "\n" + (blk.tail or "")
    txt = doc.text_content()
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in txt.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def title_of(body: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", body or "", re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else ""


def reg_domain(host: str) -> str:
    parts = (host or "").lower().split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"} and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def walled(r: dict) -> bool:
    if r.get("status") in WALL_STATUSES:
        return True
    fin = urlparse(r.get("final") or "")
    if re.search(r"captcha|challenge|splashui|/blocked|px-|distil", fin.path + "?" + fin.query, re.I):
        return True
    return r.get("status") == 200 and bool(WALL_BODY_RE.search(decode(r.get("body"))[:30000]))


class Host:
    """Polite per-host fetcher."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.last: dict[str, float] = {}

    async def get(self, url: str, keep_headers: bool = False) -> dict:
        host = urlparse(url).hostname or ""
        wait = self.last.get(host, 0) + PAUSE - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        rec: dict = {"url": url}
        try:
            async with self.client.stream("GET", url, headers={"user-agent": UA, "accept": "text/html,application/xhtml+xml,text/plain,*/*;q=0.8", "accept-language": "en-US,en;q=0.9"}) as r:
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > MAX_PAGE:
                        break
                rec.update(status=r.status_code, final=str(r.url), type=r.headers.get("content-type", "").lower(), body=bytes(buf))
                if keep_headers:
                    rec["headers"] = {k.lower(): v for k, v in r.headers.multi_items()}
                    rec["set_cookie"] = r.headers.get_list("set-cookie")
                    rec["chain"] = [str(h.url) for h in r.history]
        except Exception as e:
            rec.update(status=None, error=type(e).__name__)
        self.last[host] = time.monotonic()
        return rec


class Wayback:
    def __init__(self, client: httpx.AsyncClient, concurrency: int = 4):
        self.client = client
        self.sem = asyncio.Semaphore(concurrency)

    async def closest(self, url: str, ts: str | None = None) -> dict | None:
        ts = ts or today()
        async with self.sem:
            for attempt in range(3):
                try:
                    r = await self.client.get(f"https://web.archive.org/web/{ts}id_/{url}", timeout=45)
                    if r.status_code == 429:
                        await asyncio.sleep(20 * (attempt + 1))
                        continue
                    if r.status_code != 200:
                        return None
                    m = re.search(r"/web/(\d{14})id_/(.+)$", str(r.url))
                    if not m:
                        return None
                    return {"ts": m.group(1), "url": m.group(2), "body": r.content[:MAX_PAGE]}
                except Exception:
                    await asyncio.sleep(3 * (attempt + 1))
        return None

    async def cdx(self, pattern: str, regex: str, limit: int = 300) -> list[str]:
        """Archived URLs under `pattern` (e.g. help.hulu.com/*) whose original URL matches `regex`."""
        async with self.sem:
            for attempt in range(2):
                try:
                    r = await self.client.get(
                        "https://web.archive.org/cdx/search/cdx",
                        params={"url": pattern, "filter": ["statuscode:200", f"original:{regex}"], "collapse": "urlkey",
                                "fl": "original", "limit": str(limit), "from": "2025"},
                        timeout=40,
                    )
                    if r.status_code == 429:
                        await asyncio.sleep(20 * (attempt + 1))
                        continue
                    if r.status_code != 200:
                        return []
                    return [ln.strip() for ln in r.text.splitlines() if ln.strip()]
                except Exception:
                    await asyncio.sleep(5 * (attempt + 1))
        return []
