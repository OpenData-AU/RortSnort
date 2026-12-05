"""entity_lobbying: which grant recipients / contract suppliers are registered lobbying firms, or clients of one.

Firms are matched by ABN. Clients are matched by ABN when the register gives one, otherwise by exact normalised
name against every name the entity is known by (entity_names), the same standard as a "high" donor match."""
from __future__ import annotations

import sqlite3

from ..db import transaction
from ..names import normalise


def link(con: sqlite3.Connection) -> dict:
    if not con.execute("SELECT 1 FROM lobby_firms LIMIT 1").fetchone():
        return {"entity_lobbying": 0}
    real = "abn IS NOT NULL AND length(abn) = 11"  # entity_names also holds recipients without an ABN ('')
    known = {r[0] for r in con.execute(f"SELECT DISTINCT abn FROM entity_names WHERE {real}")}
    by_norm: dict[str, set[str]] = {}
    for abn, norm in con.execute(f"SELECT abn, norm_name FROM entity_names WHERE {real} AND norm_name <> ''"):
        by_norm.setdefault(norm, set()).add(abn)
    rows = []
    for oid, name, abn, since, until in con.execute("SELECT org_id, name, abn, registered_on, deregistered_on FROM lobby_firms"):
        if abn in known:
            rows.append((abn, "lobbying_firm", oid, name, None, "abn", since, until))
    for oid, firm, cname, cabn, since, until in con.execute(
            "SELECT c.org_id, f.name, c.name, c.abn, c.published_on, c.ended_on FROM lobby_clients c JOIN lobby_firms f USING(org_id)"):
        if cabn:
            if cabn in known:
                rows.append((cabn, "client", oid, firm, cname, "abn", since, until))
            continue
        norm = normalise(cname).norm
        if len(norm) >= 4:
            for abn in by_norm.get(norm, ()):
                rows.append((abn, "client", oid, firm, cname, "name", since, until))
    con.commit()
    with transaction(con):
        con.execute("DELETE FROM entity_lobbying")
        con.executemany("INSERT OR IGNORE INTO entity_lobbying VALUES(?,?,?,?,?,?,?,?)", rows)
    n = con.execute("SELECT count(*), count(DISTINCT abn), sum(role='lobbying_firm'), sum(matched_on='name') FROM entity_lobbying").fetchone()
    return {"entity_lobbying": n[0], "entities": n[1], "firm_rows": n[2], "name_matched": n[3]}
