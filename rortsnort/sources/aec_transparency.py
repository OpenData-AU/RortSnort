"""AEC Transparency Register annual disclosure data (all years) → aec_* tables.

https://transparency.aec.gov.au/Download/AllAnnualData  (zip of CSVs; full snapshot, reloaded each sync)
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import logging
import sqlite3
import zipfile
from pathlib import Path

from ..db import RAW_DIR, dumps, get_state, set_state, transaction
from ..names import normalise
from ..parties import resolve_party
from .http import Client

log = logging.getLogger(__name__)
URL = "https://transparency.aec.gov.au/Download/AllAnnualData"

RETURN_FILES = {
    "Party Returns.csv": "party",
    "Donor Returns.csv": "donor",
    "Associated Entity Returns.csv": "associated_entity",
    "Third Party Returns.csv": "third_party",
    "Significant Third Party Returns.csv": "significant_third_party",
    "MemberOfParliamentReturns.csv": "mp",
}


def _num(v):
    try:
        return float(str(v).replace(",", "").strip()) if v not in (None, "") else None
    except ValueError:
        return None


def _dmy(v):
    try:
        return dt.datetime.strptime(v.strip(), "%d/%m/%Y").date().isoformat()
    except (ValueError, AttributeError):
        return None


def _rows(z: zipfile.ZipFile, name: str):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))


def download(client: Client | None = None) -> Path:
    client = client or Client()
    dest = RAW_DIR / "aec" / f"AllAnnualData_{dt.date.today().isoformat()}.zip"
    client.download(URL, dest)
    return dest


def load(con: sqlite3.Connection, zip_path: Path, force: bool = False) -> dict:
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if not force and get_state(con, "aec_annual") == digest:
        log.info("AEC data unchanged (%s)", digest[:12])
        return {"unchanged": True}
    z = zipfile.ZipFile(zip_path)
    party_ids: dict[str, int | None] = {}

    def party(name: str, known: bool = False) -> int | None:
        # Party returns are definitely parties; other names only resolve if recognisably a party.
        if name not in party_ids or (known and party_ids[name] is None):
            party_ids[name] = resolve_party(con, name, known_party=known)
        return party_ids[name]

    stats = {}
    with transaction(con):
        for t in ("aec_receipts", "aec_donations_made", "aec_returns", "aec_names"):
            con.execute(f"DELETE FROM {t}")

        party_return_names = {r["Name"].strip() for r in _rows(z, "Party Returns.csv")}

        batch = []
        for r in _rows(z, "Detailed Receipts.csv"):
            rec = r["Recipient Name"].strip()
            is_party = r["Return Type"].lower().startswith("political party") or rec in party_return_names
            batch.append((r["Financial Year"], r["Return Type"], rec, party(rec, known=True) if is_party else None,
                          r["Received From"].strip(), r["Receipt Type"], _num(r["Value"])))
        con.executemany("INSERT INTO aec_receipts(fy,return_type,recipient_name,recipient_party_id,received_from,receipt_type,value) "
                        "VALUES(?,?,?,?,?,?,?)", batch)
        stats["receipts"] = len(batch)

        batch = []
        for r in _rows(z, "Donations Made.csv"):
            to = r["Donation Made To"].strip()
            batch.append((r["Financial Year"], r["Donor Name"].strip(), to, party(to, known=to in party_return_names), _dmy(r["Date"]), _num(r["Value"])))
        con.executemany("INSERT INTO aec_donations_made(fy,donor_name,donation_to,recipient_party_id,date,value) VALUES(?,?,?,?,?,?)", batch)
        stats["donations_made"] = len(batch)

        n = 0
        for fname, kind in RETURN_FILES.items():
            if fname not in z.namelist():
                continue
            for r in _rows(z, fname):
                con.execute(
                    "INSERT INTO aec_returns(fy,kind,name,lodged_on_behalf_of,associated_parties,total_receipts,total_payments,"
                    "total_debts,total_donations_made,total_donations_received,raw_json) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (r.get("Financial Year"), kind, (r.get("Name") or "").strip(), r.get("Lodged on behalf of") or None,
                     r.get("AssociatedParties") or None, _num(r.get("Total Receipts")), _num(r.get("Total Payments")),
                     _num(r.get("Total Debts")), _num(r.get("Total Donations Made")),
                     _num(r.get("Total Donations Received")), dumps(r)))
                n += 1
        stats["returns"] = n

        stats["associated_entity_receipts_linked"] = link_associated_entities(con)

        stats["names"] = build_names(con)
    set_state(con, "aec_annual", digest, notes=str(stats))
    return stats


def build_names(con: sqlite3.Connection) -> int:
    """Rebuild the public donor name index after changes to disclosure rows."""
    con.execute("DELETE FROM aec_names")
    # Distinct counterparty names (donors / payers / entities lodging returns) for matching.
    con.execute("""
        CREATE TEMP TABLE _names AS
          SELECT received_from AS raw_name, SUM(value) AS v, COUNT(*) AS n FROM aec_receipts GROUP BY received_from
          UNION ALL SELECT donor_name, SUM(value), COUNT(*) FROM aec_donations_made GROUP BY donor_name
          UNION ALL SELECT name, 0, COUNT(*) FROM aec_returns WHERE kind IN ('donor','associated_entity','third_party','significant_third_party') GROUP BY name
    """)
    names = con.execute("SELECT raw_name, SUM(v), SUM(n) FROM _names WHERE raw_name<>'' GROUP BY raw_name").fetchall()
    con.execute("DROP TABLE _names")
    for raw, v, cnt in names:
        nn = normalise(raw)
        if not nn.norm:
            continue
        con.execute("INSERT OR REPLACE INTO aec_names(raw_name,norm_name,trust_name,trustee,total_value,n_rows) VALUES(?,?,?,?,?,?)",
                    (raw, nn.norm, nn.trust_name, nn.trustee, v, cnt))
    return len(names)


def link_associated_entities(con: sqlite3.Connection) -> int:
    """Associated entities (e.g. Labor Holdings, Cormack Foundation) list the party they're associated with in
    their returns. Attribute receipts they report to that party (where unambiguous) so donations made via them
    count as donations to the party."""
    assoc: dict[str, int | None] = {}
    for name, parties in con.execute(
            "SELECT name, group_concat(associated_parties, ';') FROM aec_returns WHERE kind='associated_entity' GROUP BY name"):
        pids = {resolve_party(con, p.strip()) for p in (parties or "").split(";") if p.strip()}
        pids.discard(None)
        groups = {con.execute("SELECT coalition_group FROM parties WHERE party_id=?", (p,)).fetchone()[0] for p in pids}
        if len(groups) == 1:  # all associated parties are one side (e.g. several Labor branches)
            assoc[name.strip()] = sorted(pids)[0]
    n = 0
    for name, pid in assoc.items():
        n += con.execute("UPDATE aec_receipts SET recipient_party_id=? WHERE recipient_party_id IS NULL AND recipient_name=? "
                         "AND return_type LIKE 'Associated Entity%'", (pid, name)).rowcount
    log.info("AEC: %d associated entities linked to a party; %d receipts attributed", len(assoc), n)
    return n


def sync(con: sqlite3.Connection, client: Client | None = None, force: bool = False) -> dict:
    return load(con, download(client), force=force)
