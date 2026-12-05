"""GrantConnect (grants.gov.au) fetcher using a real Chromium via Playwright.

grants.gov.au sits behind a CloudFront WAF that rejects scripted HTTP clients. This drives an ordinary
browser at a deliberately slow pace (one page every few seconds), with an honest user agent and no
anti-detection tricks. If the site serves a block/challenge page we stop rather than try to get around it.
Check the site's terms of use before running large backfills.

Flow:
  1. export: DownloadResult (optionally DateStart=DD-Mon-YYYY) → CSV saved to data/raw/grants/
  2. detail: ListResult?GaId=GA… → /Ga/Show/{uuid} → HTML saved to data/raw/grants/show/{GA}.html
  3. opportunities: /Go/ListResult?GoId=GO… → /Go/Show/{uuid} → data/raw/grants/go/{GO}.html
"""
from __future__ import annotations

import datetime as dt
import logging
import random
import time
from contextlib import contextmanager
from pathlib import Path
from secrets import token_hex

from ..db import RAW_DIR
from .grants_parse import ga_show_uuid, list_result_links, show_ga_id

log = logging.getLogger(__name__)

SITE = "https://www.grants.gov.au"
EXPORT = SITE + "/Ga/DownloadResult?Type=Ga&AgencyStatus=-1&KeywordTypeSearch=AllWord&DateType=Publish%20Date"
GA_LIST = SITE + "/Ga/ListResult?Type=Ga&AgencyStatus=-1&KeywordTypeSearch=AllWord&DateType=Publish%20Date&GaId={ga}"
GO_LIST = SITE + "/Go/ListResult?Type=Go&AgencyStatus=-1&KeywordTypeSearch=AllWord&DateType=Publish%20Date&GoIdString={go}"
UA_SUFFIX = " RortSnort/0.1 (public-interest research)"


class Blocked(RuntimeError):
    pass


def _is_blocked(html: str, status: int | None) -> bool:
    return (status is not None and status in (403, 429)) or "The request could not be satisfied" in html \
        or "Request blocked" in html


class Pacer:
    """Rate limit shared by every browser in a run (thread-safe): requests are spaced at least 1/max_rate s apart."""

    def __init__(self, max_rate: float = 0.5):
        import threading
        self.interval = 1.0 / max_rate
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self):
        with self._lock:
            now = time.monotonic()
            at = max(now, self._next)
            self._next = at + self.interval
        if at > now:
            time.sleep(at - now)


class GrantsBrowser:
    MIN_DELAY = 1.0  # never more than one page a second

    def __init__(self, headless: bool = True, delay: tuple[float, float] = (3.0, 5.0), channel: str | None = None,
                 pacer: Pacer | None = None, vary_user_agent: bool = False):
        self.headless = headless
        self.channel = channel  # "chrome" = the installed Google Chrome instead of Playwright's Chromium
        lo, hi = max(self.MIN_DELAY, delay[0]), max(self.MIN_DELAY, delay[1])
        self.delay = (lo, max(lo, hi))
        self._last = 0.0
        self.pacer = pacer
        self.vary_user_agent = vary_user_agent

    def _route(self, route, user_agent: str) -> None:
        request = route.request
        if request.resource_type in ("image", "font", "stylesheet", "media"):
            route.abort()
        elif self.vary_user_agent and request.url.startswith(SITE + "/"):
            headers = request.all_headers()
            headers["user-agent"] = f"{user_agent} (request-id={token_hex(8)})"
            route.continue_(headers=headers)
        else:
            route.continue_()

    @contextmanager
    def session(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless, channel=self.channel)
            ua = browser.new_page().evaluate("navigator.userAgent") + UA_SUFFIX  # honest UA, identifies us
            ctx = browser.new_context(user_agent=ua, accept_downloads=True, locale="en-AU")
            # Only the HTML is used: skip images, fonts, stylesheets and media (faster, and lighter on the site).
            ctx.route("**/*", lambda route: self._route(route, ua))
            self.page = ctx.new_page()
            try:
                self._goto(SITE + "/")
                yield self
            finally:
                ctx.close()
                browser.close()

    def _pace(self):
        wait = random.uniform(*self.delay) - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        if self.pacer:
            self.pacer.wait()
        self._last = time.monotonic()

    def _goto(self, url: str) -> str:
        self._pace()
        try:
            resp = self.page.goto(url, wait_until="domcontentloaded", timeout=90_000)
        except Exception as e:  # Chrome reports a refused request with an empty body as a navigation error
            if "ERR_HTTP_RESPONSE_CODE_FAILURE" in str(e) or "ERR_BLOCKED" in str(e):
                raise Blocked(f"grants.gov.au refused {url} ({str(e).splitlines()[0]}); stopping.") from None
            raise
        html = self.page.content()
        if _is_blocked(html, resp.status if resp else None):
            raise Blocked(f"grants.gov.au refused {url} (HTTP {resp.status if resp else '?'}); stopping.")
        return html

    # -------------------------------------------------------------- export
    def download_export(self, date_start: dt.date | None = None, date_end: dt.date | None = None) -> Path:
        url = EXPORT + (f"&DateStart={date_start.strftime('%d-%b-%Y')}" if date_start else "") \
            + (f"&DateEnd={date_end.strftime('%d-%b-%Y')}" if date_end else "")
        out_dir = RAW_DIR / "grants" / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        self._pace()
        with self.page.expect_download(timeout=15 * 60_000) as dl_info:
            # Navigating directly to a file response raises in Playwright; trigger it from the page instead.
            self.page.evaluate("u => { const a = document.createElement('a'); a.href = u; document.body.appendChild(a); a.click(); }", url)
        dl = dl_info.value
        suffix = Path(dl.suggested_filename).suffix or ".csv"
        dest = out_dir / f"ga_export_{(date_start or dt.date(1900,1,1)).isoformat()}_{(date_end or dt.date.today()).isoformat()}{suffix}"
        dl.save_as(dest)
        log.info("saved export %s (%d bytes)", dest, dest.stat().st_size)
        return dest

    # -------------------------------------------------------------- detail pages
    def fetch_ga(self, ga_id: str) -> tuple[str | None, str | None]:
        """Return (uuid, show_html) for a GA ID, caching HTML on disk."""
        cache = RAW_DIR / "grants" / "show" / f"{ga_id}.html"
        if cache.exists():
            html = cache.read_text()
            uuid = (cache.with_suffix(".uuid").read_text().strip() if cache.with_suffix(".uuid").exists() else None)
            return uuid, html
        uuid = None
        for attempt in range(2):
            lst = self._goto(GA_LIST.format(ga=ga_id))
            uuid = ga_show_uuid(lst, ga_id)
            if uuid:
                break
            self.page.wait_for_timeout(3000)  # results sometimes render late
        if not uuid:
            log.warning("no Show link for %s", ga_id)
            return None, None
        html = self._goto(f"{SITE}/Ga/Show/{uuid}")
        shown = show_ga_id(html)
        if shown and shown.split("-")[0] != ga_id.upper():
            log.warning("Show page %s is %s, not %s; skipping", uuid, shown, ga_id)
            return None, None
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(html)
        cache.with_suffix(".uuid").write_text(uuid)
        return uuid, html

    def fetch_go(self, go_id: str) -> tuple[str | None, str | None]:
        cache = RAW_DIR / "grants" / "go" / f"{go_id}.html"
        if cache.exists():
            uuid = cache.with_suffix(".uuid").read_text().strip() if cache.with_suffix(".uuid").exists() else None
            return uuid, cache.read_text()
        lst = self._goto(GO_LIST.format(go=go_id))
        links = [u for k, u in list_result_links(lst) if k == "Go"]
        if not links:
            log.warning("no Show link for %s", go_id)
            return None, None
        uuid = links[0]
        html = self._goto(f"{SITE}/Go/Show/{uuid}")
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(html)
        cache.with_suffix(".uuid").write_text(uuid)
        return uuid, html
