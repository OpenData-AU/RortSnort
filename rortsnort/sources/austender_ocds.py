"""AusTender contract notices via the official OCDS API (Department of Finance, CC-BY 3.0 AU).

  https://api.tenders.gov.au/ocds/findByDates/{contractPublished|contractLastModified}/{fromISO}/{toISO}
  paged by links.next.

Each release carries the full current state of one contract (an amendment release repeats the
contract with the updated value and an `amendments` list), so we upsert by contract id and keep the
newest version: the highest amendment number, then the latest release `date`. Release dates alone don't
order versions: in April 2023 AusTender republished about 100,000 contract histories, every amendment
with the same timestamp.

Every version's value is also kept in contract_versions. Some cancellation amendments publish the two
previous values' digits run together (CN3497785-A3: 121,149 and 136,502 became 121149136502), so a held
value that is exactly two earlier values joined is replaced by the last sound value, with a note.

A cancelled release withdraws what it carries: a cancelled original notice (the agency withdrew the whole notice,
and AusTender drops it from its website) counts for nothing, and a cancelled amendment leaves the contract at the
newest earlier version that wasn't cancelled. See resolve_value.
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import logging
import re
import sqlite3
from pathlib import Path

import httpx

from ..db import RAW_DIR, dumps, get_state, set_state
from .http import Client

log = logging.getLogger(__name__)
BASE = "https://api.tenders.gov.au/ocds/findByDates"
RAW = RAW_DIR / "austender"  # every API response, gzipped, so imports can be re-run offline (replay)


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(data, f)
    tmp.replace(path)


def _stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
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


def _version(contract: dict) -> int:
    """0 for the original notice, N for a release carrying amendment AN (CN123-A7 -> 7)."""
    nums = [int(m.group(1)) for a in contract.get("amendments") or [] if (m := re.search(r"-A(\d+)$", a.get("id") or ""))]
    return max(nums, default=0)


def _held(con: sqlite3.Connection, cn_id: str) -> tuple[int, str] | None:
    """(version, release date) of the release held for a contract. Rows stored before versions were recorded
    get their version from the held release's amendments list."""
    r = con.execute("SELECT version, raw_json FROM contracts WHERE cn_id=?", (cn_id,)).fetchone()
    if not r:
        return None
    raw = json.loads(r[1] or "{}")
    version = r[0] if r[0] is not None else _version({"amendments": raw.get("amendments")})
    return version, raw.get("release_date") or ""


def _digits(v: float) -> str:
    s = f"{float(v):.2f}"
    return s[:-3] if s.endswith(".00") else s.replace(".", "")


def _label(v: int) -> str:
    return f"A{v}" if v else "the original notice"


def resolve_value(con: sqlite3.Connection, cn_id: str) -> None:
    """Set the value and status that count for a contract from its version history, explaining any difference from
    the version held (the newest published) in value_note:
    - A cancelled original notice, with no later version still active, was withdrawn by the agency (AusTender then
      drops it from its website): value is NULL, so it isn't counted anywhere.
    - A cancelled amendment withdraws only that amendment: the contract stands at the newest earlier version that
      wasn't cancelled. Until that history is fetched, value is NULL.
    - A value that is two earlier versions' values with their digits run together (a fault in some AusTender
      amendments) is replaced by the newest earlier sound value."""
    held = con.execute("""SELECT c.version, c.published_value, COALESCE(v.status, c.status) FROM contracts c
                          LEFT JOIN contract_versions v ON v.cn_id = c.cn_id AND v.version = COALESCE(c.version, 0)
                          WHERE c.cn_id=?""", (cn_id,)).fetchone()
    if not held:
        return
    version, published, status = held[0] or 0, held[1], held[2]
    versions = con.execute("SELECT version, value, status FROM contract_versions WHERE cn_id=? AND version < ? ORDER BY version",
                           (cn_id, version)).fetchall()
    sound = [v for v in versions if v[2] != "cancelled" and v[1] is not None]
    pub = f"${published:,.2f}" if published is not None else "no value"
    value, eff_status, note, withdrawn = published, status, None, 0
    if status == "cancelled":
        if sound:
            used = sound[-1]
            value, eff_status = used[1], used[2]
            note = (f"AusTender lists {_label(version)} ({pub}) as cancelled, which withdraws that amendment only. "
                    f"The contract stands at {_label(used[0])}'s ${used[1]:,.2f}.")
        elif version == 0 or any(v[0] == 0 for v in versions):
            value, withdrawn = None, 1
            note = (f"AusTender lists this contract notice as cancelled: the agency withdrew it, and cancelled notices "
                    f"aren't shown on the AusTender website. It is left out of every list and total, and its published "
                    f"value ({pub}) isn't counted.")
        else:
            value = None
            note = (f"AusTender lists {_label(version)} ({pub}) as cancelled, and the earlier versions haven't been "
                    f"fetched yet (`rortsnort repair-contracts`), so no value is counted for now.")
    elif published is not None and len(sound) >= 2:
        joined = _digits(published)
        pair = next(((x, y) for x in sound for y in sound if x is not y and _digits(x[1]) + _digits(y[1]) == joined), None)
        if pair:
            used = ([v for v in sound if v[1] < published / 1000] or sound)[-1]  # a joined value is 1,000+ times larger
            value = used[1]
            note = (f"AusTender published {pub} for {_label(version)}, which is the values of {_label(pair[0][0])} "
                    f"(${pair[0][1]:,.2f}) and {_label(pair[1][0])} (${pair[1][1]:,.2f}) with their digits run together. "
                    f"Showing {_label(used[0])}'s ${used[1]:,.2f} instead.")
    con.execute("UPDATE contracts SET value=?, status=?, value_note=?, withdrawn=? WHERE cn_id=?",
                (value, eff_status, note, withdrawn, cn_id))


def _store(con: sqlite3.Connection, rel: dict) -> int:
    n = 0
    for row, suppliers in release_to_rows(rel):
        cn = row["cn_id"]
        version = _version(json.loads(row["raw_json"])["contract"])
        new_date = json.loads(row["raw_json"])["release_date"] or ""
        con.execute("""INSERT INTO contract_versions(cn_id, version, release_id, release_date, value, status) VALUES(?,?,?,?,?,?)
                       ON CONFLICT(cn_id, version) DO UPDATE SET release_id=excluded.release_id, release_date=excluded.release_date,
                         value=excluded.value, status=excluded.status
                       WHERE excluded.release_date >= COALESCE(contract_versions.release_date, '')""",
                    (cn, version, rel.get("id"), new_date, row["value"], row["status"]))
        prev = _held(con, cn)
        if prev and prev > (version, new_date):
            resolve_value(con, cn)  # an older version can still reveal that the held value is two values joined
            continue  # we already hold a newer version
        if prev:
            # keep first publish date; amendments update everything else
            first_pub = con.execute("SELECT publish_date FROM contracts WHERE cn_id=?", (cn,)).fetchone()[0]
            row["publish_date"] = min(filter(None, [first_pub, row["publish_date"]]), default=None)
        row.update(version=version, published_value=row["value"], value_note=None)
        cols = list(row)
        con.execute(
            f"INSERT INTO contracts({','.join(cols)}) VALUES({','.join('?'*len(cols))}) ON CONFLICT(cn_id) DO UPDATE SET "
            + ",".join(f"{c}=excluded.{c}" for c in cols if c != "cn_id"), [row[c] for c in cols])
        resolve_value(con, cn)
        con.execute("DELETE FROM contract_suppliers WHERE cn_id=?", (cn,))
        seen = set()
        for s in suppliers:
            if s["name"] in seen:
                continue
            seen.add(s["name"])
            con.execute("INSERT INTO contract_suppliers(cn_id,name,abn,locality,region,postcode,country) VALUES(?,?,?,?,?,?,?)",
                        (s["cn_id"], s["name"], s["abn"], s["locality"], s["region"], s["postcode"], s["country"]))
        n += 1
    return n


def fetch_window(client: Client, con: sqlite3.Connection, kind: str, start: dt.date, end: dt.date) -> int:
    """Fetch and store one date window. Every page is saved under
    data/raw/austender/<kind>/<start>_<end>/<fetched at>/, so a re-fetch never overwrites an earlier one."""
    url = f"{BASE}/{kind}/{start.isoformat()}T00:00:00Z/{end.isoformat()}T00:00:00Z"
    n = page = 0
    rawdir = RAW / kind / f"{start.isoformat()}_{end.isoformat()}" / _stamp()
    while url:
        try:
            data = client.get(url).json()
        except httpx.HTTPStatusError as e:
            # The API answers 400 {"errorCode": 100, "message": "No Records found…"} for empty windows.
            if e.response.status_code == 400 and "No Records found" in e.response.text:
                return n
            raise
        _save(rawdir / f"page{page:04d}.json.gz", data)
        for rel in data.get("releases", []):
            n += _store(con, rel)
        con.commit()
        nxt = (data.get("links") or {}).get("next")
        url = nxt if nxt and data.get("releases") else None
        page += 1
    return n


def sync(con: sqlite3.Connection, since: dt.date | None = None, until: dt.date | None = None,
         window_days: int = 7, client: Client | None = None) -> int:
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
        n = fetch_window(client, con, kind, d, e)
        total += n
        log.info("AusTender %s %s→%s: %d contracts", kind, d, e, n)
        set_state(con, state_key, e.isoformat())
        d = e
    return total


def fetch_history(client: Client, con: sqlite3.Connection, cn_id: str) -> int:
    """Every published version of one contract (findById), saved to data/raw/austender/findById/<cn>/<fetched at>.json.gz
    and stored oldest first."""
    try:
        data = client.get(f"https://api.tenders.gov.au/ocds/findById/{cn_id}").json()
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 400:
            return 0
        raise
    _save(RAW / "findById" / cn_id / f"{_stamp()}.json.gz", data)
    n = _store_all(con, data.get("releases", []))
    con.commit()
    return n


def _store_all(con: sqlite3.Connection, releases: list[dict]) -> int:
    rels = sorted(releases, key=lambda r: (max((_version(c) for c in r.get("contracts", [])), default=0), r.get("date") or ""))
    return sum(_store(con, r) for r in rels)


def saved_responses(root: Path = RAW) -> list[Path]:
    """Every saved API response, oldest fetch first (gzipped, and the plain .json pages saved before gzipping)."""
    files = [p for p in root.rglob("*") if p.is_file() and p.name.endswith((".json", ".json.gz"))]
    return sorted(files, key=lambda p: (p.stat().st_mtime, str(p)))


def replay(con: sqlite3.Connection, root: Path = RAW) -> dict:
    """Re-import every saved AusTender response without touching the API, e.g. after an importer fix. Releases are
    stored by version and date, so the order files are read in doesn't change the result."""
    files = saved_responses(root)
    n = 0
    for i, p in enumerate(files, 1):
        opener = gzip.open if p.suffix == ".gz" else open
        with opener(p, "rt", encoding="utf-8") as f:
            data = json.load(f)
        n += _store_all(con, data.get("releases", []))
        if i % 200 == 0:
            con.commit()
            log.info("AusTender replay: %d/%d files", i, len(files))
    con.commit()
    backfill(con)
    return {"files": len(files), "releases": n}


def backfill(con: sqlite3.Connection) -> int:
    """Fill version and published_value on rows stored before they existed, and record the held release as a
    version, then resolve every cancelled contract. Returns the number of contracts resolved."""
    rows = con.execute("SELECT cn_id, raw_json, value, status FROM contracts WHERE version IS NULL OR published_value IS NULL").fetchall()
    for cn, raw, value, status in rows:
        raw = json.loads(raw or "{}")
        version = _version({"amendments": raw.get("amendments")})
        published = (raw.get("contract") or {}).get("value", {}).get("amount")
        published = float(published) if published not in (None, "") else value
        con.execute("UPDATE contracts SET version=?, published_value=? WHERE cn_id=?", (version, published, cn))
        con.execute("INSERT OR IGNORE INTO contract_versions(cn_id, version, release_id, release_date, value, status) VALUES(?,?,?,?,?,?)",
                    (cn, version, raw.get("release_id"), raw.get("release_date"), published, (raw.get("contract") or {}).get("status") or status))
    cancelled = [r[0] for r in con.execute(
        "SELECT c.cn_id FROM contracts c JOIN contract_versions v ON v.cn_id=c.cn_id AND v.version=c.version WHERE v.status='cancelled'")]
    for cn in cancelled:
        resolve_value(con, cn)
    con.commit()
    return len(cancelled)


def tied_release_days(con: sqlite3.Connection, min_contracts: int = 1000) -> list[dt.date]:
    """Days on which at least `min_contracts` held releases share a release date: bulk republishes, where the
    old date-only ordering may have kept an older amendment."""
    return [dt.date.fromisoformat(r[0]) for r in con.execute(
        """SELECT substr(json_extract(raw_json,'$.release_date'),1,10) d FROM contracts
           WHERE json_array_length(json_extract(raw_json,'$.amendments')) > 0
           GROUP BY d HAVING count(*) >= ? ORDER BY d""", (min_contracts,)) if r[0]]


def repair(con: sqlite3.Connection, days: list[dt.date] | None = None, min_value: float = 1e9,
           client: Client | None = None) -> dict:
    """Re-check held contracts against their full history:
    - re-fetch every release modified on bulk-republish days, so ties are now settled by amendment number;
    - fetch the whole history of every contract worth `min_value` or more. Two values of at least $10,000 (the
      reporting threshold) with their digits joined always make $1 billion or more, so this finds every one."""
    client = client or Client(min_interval=0.5)
    stats = {"backfilled": backfill(con)}
    days = tied_release_days(con) if days is None else days
    stats.update(days=[d.isoformat() for d in days], window_releases=0, histories=0)
    for d in days:
        n = fetch_window(client, con, "contractLastModified", d, d + dt.timedelta(days=1))
        stats["window_releases"] += n
        log.info("AusTender repair: %s re-fetched (%d releases)", d, n)
    # big contracts, plus cancelled amendments whose earlier versions aren't held (their value depends on them)
    big = [r[0] for r in con.execute(
        """SELECT cn_id FROM contracts WHERE published_value >= ? OR value >= ?
           UNION SELECT c.cn_id FROM contracts c JOIN contract_versions v ON v.cn_id=c.cn_id AND v.version=c.version
           WHERE v.status='cancelled' AND c.version > 0
             AND NOT EXISTS (SELECT 1 FROM contract_versions e WHERE e.cn_id=c.cn_id AND e.version=0)""",
        (min_value, min_value))]
    for i, cn in enumerate(big, 1):
        fetch_history(client, con, cn)
        stats["histories"] += 1
        if i % 25 == 0:
            log.info("AusTender repair: %d/%d histories", i, len(big))
    stats["corrected"] = con.execute("SELECT count(*) FROM contracts WHERE value_note IS NOT NULL").fetchone()[0]
    return stats
