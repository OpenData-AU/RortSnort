"""AusTender contract notices via the official OCDS API (Department of Finance, CC-BY 3.0 AU).

  https://api.tenders.gov.au/ocds/findByDates/{contractPublished|contractLastModified}/{fromISO}/{toISO}
  paged by links.next.

Each release carries the full current state of one contract (an amendment release repeats the
contract with the updated value and an `amendments` list), so we upsert by contract id and keep the
release with the latest `date`.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import sqlite3
from pathlib import Path

import httpx

from ..db import RAW_DIR, dumps, get_state, set_state
from .http import Client

log = logging.getLogger(__name__)
BASE = "https://api.tenders.gov.au/ocds/findByDates"
NULL = "1900-01-01"


def _date(s: str | None) -> str | None:
    if not s or s.startswith(NULL):
        return None
    return s[:10]


def _abn(party: dict) -> str | None:
    for ident in party.get("additionalIdentifiers") or []:
        if ident.get("scheme") == "AU-ABN" and ident.get("id"):
            digits = "".join(ch for ch in ident["id"] if ch.isdigit())
            return digits or None
    return None


def release_to_rows(rel: dict) -> list[tuple[dict, list[dict]]]:
    parties = {p["id"]: p for p in rel.get("parties", [])}
    agency = next((p for p in rel.get("parties", []) if "procuringEntity" in (p.get("roles") or [])), {})
    awards = {a["id"]: a for a in rel.get("awards", [])}
    tender = rel.get("tender") or {}
    out = []
    for c in rel.get("contracts", []):
        award = awards.get(c.get("awardID"), {})
        suppliers = []
        for s in award.get("suppliers", []):
            p = parties.get(s.get("id"), {"name": s.get("name")})
            addr = p.get("address") or {}
            suppliers.append({
                "cn_id": c["id"], "name": (p.get("name") or s.get("name") or "").strip(), "abn": _abn(p),
                "locality": addr.get("locality") or None, "region": addr.get("region") or None,
                "postcode": addr.get("postalCode") or None, "country": addr.get("countryName") or None,
            })
        unspsc = next((i["classification"]["id"] for i in c.get("items", []) if i.get("classification")), None)
        period = c.get("period") or {}
        amount = (c.get("value") or {}).get("amount")
        row = {
            "cn_id": c["id"], "parent_cn": None, "ocid": rel.get("ocid"),
            "agency": agency.get("name"), "agency_abn": _abn(agency),
            "title": c.get("title"), "description": c.get("description"), "unspsc": unspsc,
            "procurement_method": tender.get("procurementMethodDetails") or tender.get("procurementMethod"),
            "value": float(amount) if amount not in (None, "") else None,
            "amendment_value": None,
            "date_signed": _date(c.get("dateSigned")), "publish_date": _date(rel.get("date")),
            "start_date": _date(period.get("startDate")), "end_date": _date(period.get("endDate")),
            "status": c.get("status"),
            "raw_json": dumps({"release_id": rel.get("id"), "release_date": rel.get("date"), "tag": rel.get("tag"),
                               "contract": c, "tender": tender, "amendments": c.get("amendments")}),
        }
        out.append((row, suppliers))
    return out


def _store(con: sqlite3.Connection, rel: dict) -> int:
    n = 0
    for row, suppliers in release_to_rows(rel):
        prev = con.execute("SELECT json_extract(raw_json,'$.release_date') FROM contracts WHERE cn_id=?", (row["cn_id"],)).fetchone()
        new_date = json.loads(row["raw_json"])["release_date"] or ""
        if prev and prev[0] and prev[0] > new_date:
            continue  # we already hold a newer release
        if prev:
            # keep first publish date; amendments update everything else
            first_pub = con.execute("SELECT publish_date FROM contracts WHERE cn_id=?", (row["cn_id"],)).fetchone()[0]
            row["publish_date"] = min(filter(None, [first_pub, row["publish_date"]]), default=None)
        cols = list(row)
        con.execute(
            f"INSERT INTO contracts({','.join(cols)}) VALUES({','.join('?'*len(cols))}) ON CONFLICT(cn_id) DO UPDATE SET "
            + ",".join(f"{c}=excluded.{c}" for c in cols if c != "cn_id"), [row[c] for c in cols])
        con.execute("DELETE FROM contract_suppliers WHERE cn_id=?", (row["cn_id"],))
        seen = set()
        for s in suppliers:
            if s["name"] in seen:
                continue
            seen.add(s["name"])
            con.execute("INSERT INTO contract_suppliers(cn_id,name,abn,locality,region,postcode,country) VALUES(?,?,?,?,?,?,?)",
                        (s["cn_id"], s["name"], s["abn"], s["locality"], s["region"], s["postcode"], s["country"]))
        n += 1
    return n


def fetch_window(client: Client, con: sqlite3.Connection, kind: str, start: dt.date, end: dt.date,
                 save_raw: bool = True) -> int:
    url = f"{BASE}/{kind}/{start.isoformat()}T00:00:00Z/{end.isoformat()}T00:00:00Z"
    n = page = 0
    rawdir = RAW_DIR / "austender" / kind / start.isoformat()
    while url:
        try:
            data = client.get(url).json()
        except httpx.HTTPStatusError as e:
            # The API answers 400 {"errorCode": 100, "message": "No Records found…"} for empty windows.
            if e.response.status_code == 400 and "No Records found" in e.response.text:
                return n
            raise
        if save_raw:
            rawdir.mkdir(parents=True, exist_ok=True)
            (rawdir / f"page{page:04d}.json").write_text(json.dumps(data))
        for rel in data.get("releases", []):
            n += _store(con, rel)
        con.commit()
        nxt = (data.get("links") or {}).get("next")
        url = nxt if nxt and data.get("releases") else None
        page += 1
    return n


def sync(con: sqlite3.Connection, since: dt.date | None = None, until: dt.date | None = None,
         window_days: int = 7, client: Client | None = None, save_raw: bool = True) -> int:
    """Backfill (from `since`) or delta (from stored cursor − 7 days) using contractLastModified,
    which covers both new notices and amendments."""
    client = client or Client(min_interval=0.5)
    state_key = "austender_ocds"
    cur = get_state(con, state_key)
    # Backfill by publish date (stable); deltas by last-modified (catches amendments to older notices).
    kind = "contractLastModified" if (cur and since is None) else "contractPublished"
    if since is None:
        since = (dt.date.fromisoformat(cur) - dt.timedelta(days=7)) if cur else dt.date(2005, 1, 1)
    until = until or (dt.date.today() + dt.timedelta(days=1))
    total = 0
    d = since
    while d < until:
        e = min(d + dt.timedelta(days=window_days), until)
        n = fetch_window(client, con, kind, d, e, save_raw=save_raw)
        total += n
        log.info("AusTender %s %s→%s: %d contracts", kind, d, e, n)
        set_state(con, state_key, e.isoformat())
        d = e
    return total
