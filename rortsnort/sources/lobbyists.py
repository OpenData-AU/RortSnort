"""Australian Government Register of Lobbyists (https://lobbyists.ag.gov.au/register).

The register's public site is an Angular app over an open JSON API (no key or token):
  POST search/organisations  {isDeregistered: false|true, count: 5000, ...}  → every lobbying firm
  GET  search/organisations/<id>/profile   → current lobbyists, clients and owners ("stakeholders")
  GET  history/organisations/<id>          → ended relationships, with the date each was removed
Raw responses are kept in data/raw/lobbyists/<date>.json so a load can be repeated offline.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import sqlite3
import time

import httpx

from ..db import RAW_DIR, set_state, transaction
from .http import UA

log = logging.getLogger(__name__)
API = "https://api.lobbyists.ag.gov.au/"
CACHE = RAW_DIR / "lobbyists"
REGISTER_URL = "https://lobbyists.ag.gov.au/register"


def _abn(v) -> str | None:
    d = re.sub(r"\D", "", v or "")
    return d if len(d) == 11 else None


def _date(v) -> str | None:
    return v[:10] if v and not v.startswith("0001") else None


def _clean(v) -> str | None:
    v = re.sub(r"\s+", " ", v or "").strip()
    return v or None


def fetch(min_interval: float = 0.3) -> dict:
    """Download every firm (current and deregistered) with its profile and history."""
    c = httpx.Client(headers={"User-Agent": UA, "Content-Type": "application/json"}, timeout=120)
    last = [0.0]

    def call(method, path, body=None):
        for attempt in range(8):
            wait = min_interval - (time.monotonic() - last[0])
            if wait > 0:
                time.sleep(wait)
            last[0] = time.monotonic()
            try:
                r = c.request(method, API + path, json=body)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 7:
                    time.sleep(min(300, 2 ** attempt * 2))
                    continue
                r.raise_for_status()
                return r.json()
            except httpx.TransportError as e:  # includes the network dropping out (sleep, DNS); wait it out
                if attempt == 7:
                    raise
                log.warning("lobbyists: %s %s failed (%s); retrying", method, path, e)
                time.sleep(min(300, 2 ** attempt * 5))

    firms = []
    for dereg in (False, True):
        d = call("POST", "search/organisations", {"entity": "organisation", "query": "", "pageNumber": 1, "pagingCookie": None,
                                                   "count": 5000, "sortCriteria": {"fieldName": "name", "sortOrder": 0},
                                                   "isDeregistered": dereg})
        if d.get("hasMoreRecords"):
            raise RuntimeError("lobbyist register search was truncated; page through it")
        firms += d["resultSet"]
    # Progress is saved as it goes, so an interrupted download resumes (same day) instead of starting over.
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{dt.date.today().isoformat()}.json"
    partial = path.with_suffix(".partial.json")
    out = json.loads(partial.read_text()) if partial.exists() else {}
    for i, f in enumerate(firms, 1):
        oid = f["id"]
        if oid in out:
            continue
        out[oid] = {"summary": f, "profile": call("GET", f"search/organisations/{oid}/profile"),
                    "history": call("GET", f"history/organisations/{oid}")}
        if i % 50 == 0:
            partial.write_text(json.dumps(out))
            log.info("lobbyists: %d/%d firms", i, len(firms))
    c.close()
    path.write_text(json.dumps(out))
    partial.unlink(missing_ok=True)
    return {"firms": len(out), "file": str(path)}


def latest() -> dict | None:
    files = sorted(p for p in CACHE.glob("*.json") if not p.name.endswith(".partial.json"))
    return json.loads(files[-1].read_text()) if files else None


def load(con: sqlite3.Connection, data: dict) -> dict:
    """Replace the lobby_* tables from one fetch()."""
    firms, people, clients, owners = [], {}, {}, {}
    for oid, d in data.items():
        s = (d.get("profile") or {}).get("summary") or d["summary"]
        firms.append((oid, _clean(s.get("displayName")), _clean(s.get("tradingName")), _abn(s.get("abn")),
                      _date(s.get("registeredOn")), _date(s.get("dateDeregistered")) if s.get("isDeregistered") else None))
        # current (profile) first, then ended (history); the first sighting of a relationship wins
        for src in (d.get("profile") or {}, d.get("history") or {}):
            for p in src.get("lobbyists") or []:
                name = _clean(p.get("displayName"))
                if name:
                    people.setdefault((oid, name.lower()), (oid, name, _clean(p.get("position")), int(bool(p.get("isFormerRepresentative"))),
                                                           _clean(p.get("previousPositionOther") or p.get("previousPosition")),
                                                           _date(p.get("cessationDate")), _date(p.get("datePublished")),
                                                           _date(p.get("dateDeregistered"))))
            for cl in src.get("clients") or []:
                name = _clean(cl.get("displayName"))
                if name:
                    clients.setdefault((oid, _abn(cl.get("abn")) or name.lower()),
                                       (oid, name, _abn(cl.get("abn")), _date(cl.get("datePublished")), _date(cl.get("dateDeregistered"))))
            for o in src.get("stakeholders") or []:
                name = _clean(o.get("displayName") or " ".join(x for x in (o.get("firstName"), o.get("lastName")) if x)
                              or o.get("businessName"))
                if name:
                    owners.setdefault((oid, name.lower()), (oid, name, int(bool(o.get("isBusiness"))), _date(o.get("datePublished")),
                                                            _date(o.get("dateDeregistered"))))
    con.commit()
    with transaction(con):
        for t in ("lobby_firms", "lobby_lobbyists", "lobby_clients", "lobby_owners"):
            con.execute(f"DELETE FROM {t}")
        con.executemany("INSERT INTO lobby_firms(org_id,name,trading_name,abn,registered_on,deregistered_on) VALUES(?,?,?,?,?,?)", firms)
        con.executemany("INSERT INTO lobby_lobbyists(org_id,name,position,former_rep,previous_position,cessation_date,published_on,ended_on) "
                        "VALUES(?,?,?,?,?,?,?,?)", people.values())
        con.executemany("INSERT INTO lobby_clients(org_id,name,abn,published_on,ended_on) VALUES(?,?,?,?,?)", clients.values())
        con.executemany("INSERT INTO lobby_owners(org_id,name,is_business,published_on,ended_on) VALUES(?,?,?,?,?)", owners.values())
    return {"firms": len(firms), "lobbyists": len(people), "clients": len(clients), "owners": len(owners)}


def sync(con: sqlite3.Connection, offline: bool = False) -> dict:
    stats = {} if offline else fetch()
    data = latest()
    if not data:
        return {"error": "no lobbyist register download"}
    stats.update(load(con, data))
    set_state(con, "lobbyists", dt.date.today().isoformat(), json.dumps(stats))
    return stats
