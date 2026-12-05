"""APH Parliamentary Handbook OData API → parliaments, people, member_service, party_membership, ministries.

https://handbookapi.aph.gov.au/api/  (no key required)
Record-of-service types used: 9 = Parliamentary Service (electorate/state + dates), 11 = Parties Represented.
Dates of '1900-01-01' mean "none / ongoing".
"""
from __future__ import annotations

import logging
import sqlite3

from ..db import dumps, transaction
from ..parties import party_group, ensure_party
from .http import Client

log = logging.getLogger(__name__)
BASE = "https://handbookapi.aph.gov.au/api/"
NULL_DATE = "1900-01-01"

STATE_ABBR = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD", "western australia": "WA",
    "south australia": "SA", "tasmania": "TAS", "australian capital territory": "ACT", "northern territory": "NT",
}


def _d(v):
    if not v or v.startswith(NULL_DATE):
        return None
    return v[:10]


def fetch_all(client: Client, entity: str, filter_: str | None = None, page: int = 100) -> list[dict]:
    out: list[dict] = []
    skip = 0
    while True:
        params = {"$top": str(page), "$skip": str(skip)}
        if filter_:
            params["$filter"] = filter_
        batch = client.get(BASE + entity, params=params).json().get("value", [])
        out.extend(batch)
        if len(batch) < page:
            return out
        skip += len(batch)


def sync(con: sqlite3.Connection, client: Client | None = None) -> dict:
    client = client or Client(min_interval=0.2)
    parl = fetch_all(client, "parliaments")
    people = fetch_all(client, "individuals")
    service = fetch_all(client, "recordsofservice", "ROSTypeID eq 9 or ROSTypeID eq 11")
    ministries = fetch_all(client, "ministries")
    mrecords = fetch_all(client, "ministryrecords")
    log.info("APH: %d parliaments, %d people, %d service rows, %d ministries, %d ministry records",
             len(parl), len(people), len(service), len(ministries), len(mrecords))

    with transaction(con):
        con.execute("DELETE FROM parliaments")
        for p in parl:
            con.execute(
                "INSERT INTO parliaments(pid,name,election_date,opening_date,dissolution_date,end_date) VALUES(?,?,?,?,?,?)",
                (p["PID"], p["Name"], _d(p.get("DateElection")), _d(p.get("DateOpening")),
                 _d(p.get("DateDissolution")), _d(p.get("ParliamentEnd"))))

        for p in people:
            con.execute(
                "INSERT INTO people(phid,display_name,given_names,surname,preferred_name) VALUES(?,?,?,?,?) "
                "ON CONFLICT(phid) DO UPDATE SET display_name=excluded.display_name, given_names=excluded.given_names, "
                "surname=excluded.surname, preferred_name=excluded.preferred_name",
                (p["PHID"], p["DisplayName"],
                 " ".join(x for x in [p.get("GivenName"), p.get("MiddleNames")] if x) or None,
                 p.get("FamilyName"), p.get("PreferredName")))
        known = {p["PHID"] for p in people}

        con.execute("DELETE FROM member_service")
        con.execute("DELETE FROM party_membership")
        n_ms = n_pm = 0
        for r in service:
            if r["PHID"] not in known:
                con.execute("INSERT OR IGNORE INTO people(phid,display_name) VALUES(?,?)", (r["PHID"], r.get("DisplayName") or r["PHID"]))
                known.add(r["PHID"])
            if r["ROSTypeID"] == 9:
                start = _d(r.get("DateStart1"))
                if not start:
                    continue
                is_senate = (r.get("MpOrSenator") or "").lower().startswith("senator") or not r.get("Value2")
                state = STATE_ABBR.get((r.get("Value1") or "").lower(), (r.get("ValueAbbrev1") or "").upper() or None)
                con.execute(
                    "INSERT INTO member_service(phid,chamber,electorate,state,start_date,end_date,note) VALUES(?,?,?,?,?,?,?)",
                    (r["PHID"], "Senate" if is_senate else "HoR", None if is_senate else r["Value2"], state,
                     start, _d(r.get("DateEnd1")), (r.get("Text1") or "")[:500]))
                n_ms += 1
            elif r["ROSTypeID"] == 11 and r.get("Value1"):
                pid = ensure_party(con, r["Value1"], abbrev=r.get("ValueAbbrev1"), source="aph")
                con.execute(
                    "INSERT INTO party_membership(phid,party_name,party_id,start_date,end_date) VALUES(?,?,?,?,?)",
                    (r["PHID"], r["Value1"], pid, _d(r.get("DateStart1")), _d(r.get("DateEnd1"))))
                n_pm += 1

        fill_current_parties(con, people)

        con.execute("DELETE FROM electorates")
        con.execute("INSERT OR IGNORE INTO electorates(name,state) SELECT DISTINCT electorate,state FROM member_service WHERE chamber='HoR'")

        con.execute("DELETE FROM ministries")
        for m in ministries:
            con.execute("INSERT INTO ministries(ministry_id,name,start_date,end_date,raw_json) VALUES(?,?,?,?,?)",
                        (m["MID"], m["Name"], _d(m.get("DateStart")), _d(m.get("DateEnd")), dumps(m)))
        con.execute("DELETE FROM ministry_roles")
        for m in mrecords:
            con.execute("INSERT INTO ministry_roles(ministry_id,phid,role,start_date,end_date,raw_json) VALUES(?,?,?,?,?,?)",
                        (m["MID"], m["PHID"], (m.get("Role") or "") + (f" {m['Prep']} {m['Entity']}" if m.get("Entity") else ""),
                         _d(m.get("RDateStart")), _d(m.get("RDateEnd")), dumps(m)))

        build_governments(con)
    return {"parliaments": len(parl), "people": len(people), "member_service": n_ms, "party_membership": n_pm,
            "ministries": len(ministries)}


def fill_current_parties(con: sqlite3.Connection, people: list[dict]) -> int:
    """Newly elected members often have no 'Parties Represented' records yet; fall back to the party on their
    individual record (undated, i.e. assumed for their whole service)."""
    have = {r[0] for r in con.execute("SELECT DISTINCT phid FROM party_membership")}
    n = 0
    for p in people:
        if p["PHID"] in have or not p.get("Party"):
            continue
        pid = ensure_party(con, p["Party"], abbrev=p.get("PartyAbbrev"), source="aph_individual")
        con.execute("INSERT INTO party_membership(phid,party_name,party_id,start_date,end_date) VALUES(?,?,?,NULL,NULL)",
                    (p["PHID"], p["Party"], pid))
        n += 1
    log.info("APH: filled current party for %d members without party history", n)
    return n


def party_at(con: sqlite3.Connection, phid: str, date: str) -> sqlite3.Row | None:
    """Party a person represented on a date. Falls back to the only/most recent record when dates are missing."""
    rows = con.execute(
        "SELECT party_name, party_id, start_date, end_date FROM party_membership WHERE phid=? ORDER BY COALESCE(start_date,'0000')",
        (phid,)).fetchall()
    if not rows:
        return None
    for r in rows:
        if (r["start_date"] or "0000") <= date and (r["end_date"] is None or date < r["end_date"]):
            return r
    return rows[-1] if len(rows) == 1 else None


def build_governments(con: sqlite3.Connection) -> int:
    """One row per prime-ministership span, from ministry records with Role 'Prime Minister'.
    Government group = PM's party group at the start; opposition = the other major group (ALP vs COALITION)."""
    con.execute("DELETE FROM governments")
    pms = con.execute(
        "SELECT DISTINCT mr.phid, p.display_name, mr.start_date, mr.end_date FROM ministry_roles mr "
        "JOIN people p USING(phid) WHERE mr.role LIKE 'Prime Minister%' AND mr.start_date IS NOT NULL "
        "ORDER BY mr.start_date").fetchall()
    spans: list[list] = []
    for r in pms:
        if spans and spans[-1][0] == r["phid"] and (spans[-1][3] or "9999") >= r["start_date"]:
            spans[-1][3] = max(spans[-1][3] or "", r["end_date"] or "") or None
            if r["end_date"] is None:
                spans[-1][3] = None
            continue
        spans.append([r["phid"], r["display_name"], r["start_date"], r["end_date"]])
    n = 0
    for phid, name, start, end in spans:
        party = party_at(con, phid, start)
        grp = party_group(party["party_name"]) if party else "UNKNOWN"
        opp = "COALITION" if grp == "ALP" else "ALP" if grp == "COALITION" else "UNKNOWN"
        con.execute(
            "INSERT INTO governments(start_date,end_date,prime_minister,government_group,opposition_group) VALUES(?,?,?,?,?)",
            (start, end, name, grp, opp))
        n += 1
    return n
