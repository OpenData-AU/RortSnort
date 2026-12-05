"""NSW Electoral Commission disclosures (efadisclosures.elections.nsw.gov.au) → cached JSON → state_donations.

The site is a Salesforce Visualforce page with no bulk export. For each reporting period (2018/19 onwards):
  1. a search postback lists every stakeholder that lodged a disclosure (~2,500 per period);
  2. for each stakeholder a `tabDetails(doId, tabName)` postback returns one tab of their consolidated disclosure.
We fetch "Reportable Political Donations Received" for recipients (parties, candidates, elected members, groups,
associated entities, third-party campaigners) and "Political Donations Made" for major political donors.

Each stakeholder's parsed rows are cached under data/raw/state/nsw/<period>/, so the crawl resumes where it
stopped and `load()` can rebuild the table without the network. Older periods are fetched once; the most
recent periods are refreshed when their cache is older than `max_age_days`, because late and amended returns
keep arriving. Postbacks are replayed with plain HTTP (one request at a time, `min_interval` apart).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import sqlite3
import time
import urllib.parse
from pathlib import Path

import httpx
from selectolax.lexbor import LexborHTMLParser

from ..db import RAW_DIR, dumps
from .http import UA

log = logging.getLogger(__name__)

BASE = "https://efadisclosures.elections.nsw.gov.au/"
POST_URL = BASE + "FDCLiteDisclosures"
CACHE = RAW_DIR / "state" / "nsw"
TAB_RECEIVED = "Reportable Political Donations Received"
TAB_MADE = "Political Donations Made"
DONOR_TYPES = {"Major Political Donor", "Major Political Donor - Entity"}
DISCLOSURE_TYPES = ["Annual Donation", "Annual Expenditure", "Half-Yearly Donation", "Pre-Election Donation"]
# Form control ids on the page (stable JSF ids; checked against the page on each start).
F_PERIOD, F_TYPES, F_SEARCH_BTN, F_SEARCH_FN, F_TAB_FN = "j_id0:frm:j_id74", "j_id0:frm:j_id81", "j_id0:frm:j_id99", "j_id0:frm:j_id98", "j_id0:frm:j_id66"


class SessionExpired(RuntimeError):
    pass


class Session:
    def __init__(self, min_interval: float = 0.5):
        self.c = httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=300)
        self.min_interval, self._last = min_interval, 0.0
        r = self._send("GET", BASE)
        page = r.text
        for fid in (F_PERIOD, F_TYPES, F_SEARCH_BTN, F_SEARCH_FN, F_TAB_FN):
            if fid not in page:
                raise RuntimeError(f"NSW disclosures page changed: form control {fid} not found")
        self.state: dict[str, str] = {}
        self._harvest(page)
        sel = re.search(rf'<select[^>]*name="{re.escape(F_PERIOD)}"[^>]*>(.*?)</select>', page, re.S)
        self.periods = {label.strip(): val for val, label in re.findall(r'<option[^>]*value="([^"]+)"[^>]*>([^<]+)', sel.group(1))}
        self.period_id: str | None = None

    retries = 14

    def _send(self, method: str, url: str, **kw) -> httpx.Response:
        for attempt in range(self.retries):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = self.c.request(method, url, **kw)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(str(r.status_code), request=r.request, response=r)
                if r.status_code in (401, 403):
                    raise SessionExpired(f"HTTP {r.status_code}")
                return r
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                if attempt == self.retries - 1:
                    raise
                log.warning("NSW %s failed (%s); retrying", url, e)
                time.sleep(min(300, 5 * 2 ** attempt))  # rides out ~45 min of network loss (e.g. the machine sleeping)
        raise RuntimeError("unreachable")

    def _harvest(self, text: str) -> None:
        for name, val in re.findall(r'<input[^>]*name="(com\.salesforce\.visualforce\.[^"]+)"[^>]*value="([^"]*)"', text):
            self.state[name] = val
        for val, name in re.findall(r'<input[^>]*value="([^"]*)"[^>]*name="(com\.salesforce\.visualforce\.[^"]+)"', text):
            self.state[name] = val

    def _post(self, action: dict) -> str:
        fields = [("AJAXREQUEST", "_viewRoot"), ("j_id0:frm", "j_id0:frm"), ("j_id0:frm:errorMessage", ""),
                  (F_PERIOD, self.period_id or ""), ("j_id0:frm:electionEventValue", "All"),
                  ("j_id0:frm:electorateValue", "All"), ("j_id0:frm:partyAffiliationValue", "")]
        fields += [(F_TYPES, t) for t in DISCLOSURE_TYPES]
        fields += [("j_id0:frm:j_id88", ""), ("j_id0:frm:j_id91", ""), ("j_id0:frm:j_id93", ""),
                   ("j_id0:frm:familyNameAriaLabel", ""), ("j_id0:frm:j_id96", "")]
        fields += list(self.state.items()) + list(action.items())
        r = self._send("POST", POST_URL, content=urllib.parse.urlencode(fields),
                       headers={"X-Requested-With": "XMLHttpRequest",
                                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        if "planned maintenance" in r.text:
            raise SessionExpired("site in maintenance")
        self._harvest(r.text)
        return r.text

    def search(self, period_label: str) -> list[dict]:
        self.period_id = self.periods[period_label]
        self._post({F_SEARCH_BTN: F_SEARCH_BTN})
        text = self._post({F_SEARCH_FN: F_SEARCH_FN})
        out = []
        for tr in LexborHTMLParser(text).css("#DOTable tbody tr"):
            m = re.search(r"viewDetail\('(\w+)'\)", tr.html or "")
            tds = [td.text(strip=True) for td in tr.css("td")]
            if m and len(tds) >= 6:
                out.append({"do_id": m.group(1), "name": tds[1], "type": tds[2], "event": tds[3], "electorate": tds[4], "party": tds[5]})
        if not out:
            raise SessionExpired(f"search for {period_label} returned no stakeholders")
        return out

    def tab(self, do_id: str, tab_name: str) -> list[dict]:
        text = self._post({"doId": do_id, "tabName": tab_name, F_TAB_FN: F_TAB_FN})
        if f'id="{_TAB_TABLE[tab_name]}"' not in text:
            if "showTabContent" in text:  # tab rendered with a message ("No details found", "Nil Disclosure Lodged")
                return []
            # The page shows "Please re-start your browser" as an info banner even on good responses; it only
            # means trouble when the tab's table is missing too.
            raise SessionExpired(f"no {tab_name!r} table in response")
        return parse_tab(text, tab_name)

    def close(self):
        self.c.close()


_TAB_TABLE = {TAB_RECEIVED: "reportingDonationsReceivedTbl", TAB_MADE: "donationTbl"}


def parse_tab(text: str, tab_name: str) -> list[dict]:
    t = LexborHTMLParser(text).css_first(f"table#{_TAB_TABLE[tab_name]}")
    if t is None:
        return []
    head = [th.text(strip=True) for th in t.css("thead th")]
    rows = []
    for tr in t.css("tbody tr"):
        cells = [td.text(strip=True) for td in tr.css("td")]
        if len(cells) == len(head) and any(cells):
            rows.append(dict(zip(head, cells)))
    return rows


def _period_dir(label: str) -> Path:
    return CACHE / label.replace("/", "-")


def _fresh(p: Path, max_age_days: float | None) -> bool:
    if not p.exists():
        return False
    return max_age_days is None or (time.time() - p.stat().st_mtime) < max_age_days * 86400


def crawl(periods: list[str] | None = None, recent: int = 2, max_age_days: float = 7, limit: int | None = None,
          min_interval: float = 0.5) -> dict:
    """Fetch disclosures into the cache. `recent` newest periods are refreshed after `max_age_days`;
    older periods are fetched once. `limit` caps stakeholder requests (for testing)."""
    s = Session(min_interval)
    labels = sorted(s.periods, reverse=True)  # '2026/2027' first
    todo = [p for p in labels if not periods or p in periods]
    stats = {"requests": 0, "stakeholders": 0, "rows": 0}
    failures = 0
    try:
        for label in todo:
            age = max_age_days if label in labels[:recent] else None
            d = _period_dir(label)
            d.mkdir(parents=True, exist_ok=True)
            listing = d / "_stakeholders.json"
            done_marker = d / "_complete"
            if _fresh(done_marker, age):
                log.info("NSW %s: cached", label)
                continue
            stakeholders = s.search(label)
            listing.write_text(json.dumps(stakeholders, indent=0))
            log.info("NSW %s: %d stakeholders", label, len(stakeholders))
            for i, st in enumerate(stakeholders):
                tab = TAB_MADE if st["type"] in DONOR_TYPES else TAB_RECEIVED
                f = d / f"{st['do_id']}.json"
                if _fresh(f, age):
                    continue
                if limit is not None and stats["requests"] >= limit:
                    return stats
                rows = None
                for attempt in range(3):
                    try:
                        rows = s.tab(st["do_id"], tab)
                        break
                    except SessionExpired as e:
                        log.warning("NSW %s %s: %s; restarting session", label, st["do_id"], e)
                        s.close()
                        s = Session(min_interval)
                        s.search(label)
                if rows is None:
                    failures += 1
                    stats["failed"] = stats.get("failed", 0) + 1
                    log.error("NSW %s: giving up on %s (%s)", label, st["do_id"], st["name"])
                    if failures >= 20:
                        raise RuntimeError("NSW: 20 stakeholders in a row failed; stopping")
                    continue
                failures = 0
                stats["requests"] += 1
                stats["rows"] += len(rows)
                f.write_text(json.dumps({"stakeholder": st, "tab": tab, "fetched": dt.datetime.now().isoformat(timespec="seconds"),
                                         "rows": rows}))
                if i % 100 == 0:
                    log.info("NSW %s: %d/%d stakeholders, %d rows so far", label, i, len(stakeholders), stats["rows"])
            stats["stakeholders"] += len(stakeholders)
            if all((d / f"{x['do_id']}.json").exists() for x in stakeholders):
                done_marker.write_text(dt.datetime.now().isoformat())
    finally:
        s.close()
    return stats


def _dmy(v: str | None) -> str | None:
    try:
        return dt.datetime.strptime((v or "").strip(), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def _num(v: str | None) -> float | None:
    try:
        return float(re.sub(r"[^\d.\-]", "", v or "")) if v and re.search(r"\d", v) else None
    except ValueError:
        return None


def _level(st: dict) -> str:
    text = f"{st.get('event', '')} {st.get('electorate', '')}"
    return "local" if re.search(r"council|local government|mayoral|\bward\b|shire|\bcity of\b", text, re.I) else "state"


def rows() -> list[dict]:
    """All cached NSW rows, as state_donations dicts."""
    out = []
    for d in sorted(CACHE.glob("*")):
        if not d.is_dir():
            continue
        period = d.name
        for f in d.glob("a*.json"):
            rec = json.loads(f.read_text())
            st = rec["stakeholder"]
            for r in rec["rows"]:
                dtype = r.get("Donation Type") or ""
                if rec["tab"] == TAB_RECEIVED:
                    out.append(dict(
                        jurisdiction="NSW", source="nsw_efa", source_ref=r.get("Disclosure Id"), level=_level(st),
                        direction="received", period=period, event=st.get("event") or r.get("Event Name") or None,
                        donor_name=r.get("Donation From"), donor_abn=re.sub(r"\D", "", r.get("Entity Business Number") or "") or None,
                        donor_address=r.get("Donor Address (if required)") or None,
                        recipient_name=st["name"], recipient_type=st["type"], recipient_party=st.get("party") or None,
                        electorate=st.get("electorate") or None, date_made=_dmy(r.get("Date")), amount=_num(r.get("Amount/Value")),
                        gift_type=r.get("Monetary/Non-Monetary") or None, disclosure_type=dtype, raw=r))
                else:
                    if "small" in dtype.lower() or not r.get("Recipient"):
                        continue  # small donations made are aggregated, not itemised
                    out.append(dict(
                        jurisdiction="NSW", source="nsw_efa", source_ref=r.get("Disclosure Id"), level=_level(st),
                        direction="made", period=period, event=r.get("Event Name") or None,
                        donor_name=st["name"], recipient_name=r.get("Recipient"),
                        date_made=_dmy(r.get("Date")), amount=_num(r.get("Amount/Value")),
                        gift_type=r.get("Monetary/Non-Monetary") or None, disclosure_type=dtype, raw=r))
    return out
