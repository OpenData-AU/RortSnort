"""Read public entity lists (grids) from Microsoft Power Pages portals.

VIC, TAS and WA publish disclosures through Power Pages. Each public list page embeds its view configuration
(base64 JSON in `data-view-layouts`) and the grid endpoint (`data-get-url`). The browser POSTs the view's
secure configuration plus paging to `/_services/entity-grid-data.json/<id>` with an anti-forgery token taken
from `/_layout/tokenhtml`. Doing the same over plain HTTP returns the records as JSON.
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import json
import logging
import re
import time
from typing import Iterator

import httpx

from .http import UA

log = logging.getLogger(__name__)

_DATE = re.compile(r"/Date\((-?\d+)\)/")


class Grid:
    def __init__(self, page_url: str, view_index: int = 0, entity: str | None = None, timeout: float = 300,
                 date_format: str = "%d/%m/%Y"):
        self.page_url = page_url
        self.date_format = date_format  # how the portal displays dates (WA uses US order)
        self.base = "https://" + page_url.split("/")[2]
        self.c = httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=timeout)
        page = self.c.get(page_url)
        page.raise_for_status()
        grids = []
        for tag in re.findall(r"<div[^>]*data-view-layouts=[^>]*>", page.text):
            lay = re.search(r"data-view-layouts=[\"']([^\"']+)", tag)
            url = re.search(r"data-get-url=[\"']([^\"']+)", tag)
            if lay and url:
                for v in json.loads(base64.b64decode(html.unescape(lay.group(1)))):
                    grids.append((v, html.unescape(url.group(1))))
        if entity:
            grids = [g for g in grids if g[0]["Configuration"]["EntityName"] == entity]
        if not grids:
            raise RuntimeError(f"no entity grid found on {page_url}")
        self.view, self.get_url = grids[view_index]
        self.view_name = self.view.get("ViewName")
        self.columns = [(c.get("LogicalName"), c.get("Name")) for c in self.view.get("Columns", [])]
        self._token()

    def _token(self):
        t = self.c.get(self.base + "/_layout/tokenhtml").text
        self.token = re.search(r'value="([^"]+)"', t).group(1)

    def page(self, n: int, size: int) -> dict:
        body = {"base64SecureConfiguration": self.view["Base64SecureConfiguration"],
                "sortExpression": self.view.get("SortExpression") or "", "search": "", "page": n, "pageSize": size,
                "pagingCookie": "", "filter": None, "metaFilter": None, "nlSearchFilter": "", "timezoneOffset": -600,
                "customParameters": []}
        for attempt in range(5):
            try:
                r = self.c.post(self.base + self.get_url, json=body,
                                headers={"__RequestVerificationToken": self.token, "X-Requested-With": "XMLHttpRequest"})
                if r.status_code in (403, 419, 440):  # expired token/session
                    self._token()
                    continue
                r.raise_for_status()
                return r.json()
            except (httpx.TransportError, httpx.HTTPStatusError, ValueError) as e:
                if attempt == 4:
                    raise
                log.warning("%s page %d failed (%s); retrying", self.page_url, n, e)
                time.sleep(5 * 2 ** attempt)
        raise RuntimeError("unreachable")

    def records(self, size: int = 5000) -> Iterator[dict]:
        """Yield every record as {attribute: value}. Lookups give their display name, option sets their label,
        money its number and dates an ISO date. Linked-entity attributes ('a_<hash>.field') are keyed by field."""
        n, seen = 1, set()
        while True:
            t = time.monotonic()
            d = self.page(n, size)
            recs = d.get("Records") or []
            log.info("%s: page %d, %d records (%.0fs)", self.view_name, n, len(recs), time.monotonic() - t)
            new = 0
            for rec in recs:
                if rec["Id"] in seen:
                    continue
                seen.add(rec["Id"])
                new += 1
                yield {"_id": rec["Id"], **{a["Name"].split(".")[-1]: value(a, self.date_format) for a in rec["Attributes"]}}
            if not d.get("MoreRecords") or not recs or not new:
                break
            n += 1

    def close(self):
        self.c.close()


def value(a: dict, date_format: str = "%d/%m/%Y"):
    v, typ = a.get("Value"), a.get("Type") or ""
    if typ == "System.DateTime":
        # The raw value's time zone depends on how each field was configured (UTC date-only vs user-local), so
        # use the date exactly as the portal displays it.
        shown = (a.get("DisplayValue") or a.get("FormattedValue") or "").strip().split(" ")[0]
        try:
            return dt.datetime.strptime(shown, date_format).date().isoformat()
        except ValueError:
            m = _DATE.search(v or "") if isinstance(v, str) else None
            return (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=int(m.group(1)))).date().isoformat() if m else None
    if isinstance(v, dict):
        if "Value" in v and len(v) <= 2:  # Money / OptionSetValue
            return v["Value"] if typ.endswith("Money") else (a.get("DisplayValue") or v["Value"])
        return v.get("Name") or a.get("DisplayValue")
    if typ.endswith("Boolean"):
        return a.get("DisplayValue")
    if isinstance(v, str):
        return v.strip()
    return v
