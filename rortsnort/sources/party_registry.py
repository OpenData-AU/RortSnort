"""Party registry: AEC Register of Political Parties (registered officer + deputies for every federal party
and state branch) and the public party-official transcriptions (presidents, treasurers, secretaries).

The AEC register is a point-in-time snapshot. Each sync records first_seen/last_seen per person+role, so
running it regularly builds date ranges over time. The transcriptions also cover historical terms.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import sqlite3
from urllib.parse import quote

from .. import curated
from ..db import RAW_DIR, SEED_DIR, transaction
from ..names import parse_person
from ..parties import ensure_party
from .http import Client

log = logging.getLogger(__name__)
PAGE = "https://www.aec.gov.au/Parties_and_Representatives/Party_Registration/Registered_parties/"


def _register_url(client: Client) -> str:
    html = client.get(PAGE).text
    m = re.search(r'getJSON\("([^"]+\.json)"', html)
    if not m:
        raise RuntimeError("Could not find register JSON link on AEC page")
    path = m.group(1)
    return "https://www.aec.gov.au" + quote(path)


def _people(v) -> list[dict]:
    if not v:
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v.replace("'", '"').replace("None", "null"))
        except ValueError:
            return []
    return v if isinstance(v, list) else [v]


def _record(con, party_name, role, first, surname, today, url):
    person = " ".join(x for x in [first, surname] if x).strip()
    if not person:
        return
    pid = ensure_party(con, party_name, source="aec_register")
    con.execute(
        "INSERT INTO party_officials(party_name,party_id,branch,role,person_name,given_names,surname,source,source_url,first_seen,last_seen) "
        "VALUES(?,?,(SELECT branch FROM parties WHERE party_id=?),?,?,?,?,'aec_register',?,?,?) "
        "ON CONFLICT(party_name,role,person_name,source) WHERE source='aec_register' DO UPDATE SET last_seen=excluded.last_seen, end_date=NULL, source_url=excluded.source_url",
        (party_name, pid, pid, role, person, first, surname, url, today, today))


def sync_aec_register(con: sqlite3.Connection, client: Client | None = None) -> int:
    client = client or Client()
    url = _register_url(client)
    data = client.get(url).json()
    today = dt.date.today().isoformat()
    (RAW_DIR / "aec").mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "aec" / f"party_register_{today}.json").write_text(json.dumps(data))

    entries = []
    for p in data.get("Details", []):
        entries.append(p)
        entries.extend(p.get("branches") or [])
    with transaction(con):
        before = {r[0] for r in con.execute("SELECT id FROM party_officials WHERE source='aec_register' AND end_date IS NULL")}
        for e in entries:
            name = e["nameOfParty"].strip()
            pid = ensure_party(con, name, abbrev=e.get("abbreviation"), source="aec_register")
            con.execute("UPDATE parties SET aec_registered=COALESCE(aec_registered,?) WHERE party_id=?", (e.get("partyRegisterDate"), pid))
            off = _people(e.get("officer"))
            if off:
                o = off[0]
                _record(con, name, "registered_officer", o.get("firstName"), o.get("surname"), today, url)
            elif e.get("officerName"):
                pn = parse_person(e["officerName"])
                if pn:
                    _record(con, name, "registered_officer", " ".join(pn.given).title(), pn.surname.title(), today, url)
            for d in _people(e.get("deputyOfficers")):
                _record(con, name, "deputy_registered_officer", d.get("firstName"), d.get("surname"), today, url)
        # anyone not seen in this snapshot has left the role: close it at the last date seen
        con.execute("UPDATE party_officials SET end_date=last_seen WHERE source='aec_register' AND end_date IS NULL AND last_seen<?", (today,))
        n = con.execute("SELECT count(*) FROM party_officials WHERE source='aec_register' AND last_seen=?", (today,)).fetchone()[0]
    log.info("AEC register %s: %d officers across %d party entries", url.rsplit('/', 1)[-1], n, len(entries))
    return n


def load_seed(con: sqlite3.Connection) -> int:
    records, _ = curated.loader_rows("party_officials", SEED_DIR)
    n = 0
    with transaction(con):
        existing = {
            (r[1], r[2], r[3], r[4]): r[0]
            for r in con.execute("SELECT id, party_name, role, person_name, start_date FROM party_officials WHERE source='seed_csv'")
        }
        for r in records:
            if not (r.get("party") and r.get("role") and r.get("person_name")):
                continue
            pn = parse_person(r["person_name"])
            party = r["party"].strip()
            role = r["role"].strip().lower().replace(" ", "_")
            name = r["person_name"].strip()
            start = r.get("start_date") or None
            branch = r.get("branch") or None
            officer_id = existing.pop((party, role, name, start), None)
            fields = (ensure_party(con, party, source="seed", branch=branch), branch,
                      " ".join(pn.given) if pn else None, pn.surname if pn else None,
                      r.get("end_date") or None, r.get("source_url") or None)
            if officer_id is None:
                con.execute(
                    """INSERT INTO party_officials(party_name,role,person_name,start_date,party_id,branch,
                                                   given_names,surname,end_date,source_url,source)
                       VALUES(?,?,?,?,?,?,?,?,?,?,'seed_csv')""",
                    (party, role, name, start, *fields))
            else:
                con.execute(
                    "UPDATE party_officials SET party_id=?, branch=?, given_names=?, surname=?, end_date=?, source_url=? WHERE id=?",
                    (*fields, officer_id))
            n += 1
        con.executemany("DELETE FROM party_officials WHERE id=?", ((oid,) for oid in existing.values()))
    return n


def sync(con: sqlite3.Connection, client: Client | None = None) -> dict:
    return {"aec_register": sync_aec_register(con, client), "seed": load_seed(con)}
