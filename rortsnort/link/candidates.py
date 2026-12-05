"""Match company officers, endorsers, lobbyists and lobbying-firm owners to federal election candidates.

A match means the first name (or a common nickname of it) and the surname are the same. Candidates are
listed by the AEC as 'SURNAME, Given names', usually with the name they campaign under, so 'Tony' and
'Anthony' are treated as the same first name. A match is a lead for identity review, not an identity.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict

from ..db import transaction
from ..officer_flags import ALT_FIRST, person_tokens
from .matching import COMMON_SURNAMES

# Each name source: (label, SQL returning one person name per row).
PEOPLE = (
    ("officer", "SELECT DISTINCT person_name FROM company_officers"),
    ("endorser", "SELECT DISTINCT person_name FROM endorsements"),
    ("lobbyist", "SELECT DISTINCT name FROM lobby_lobbyists"),
    ("lobby owner", "SELECT DISTINCT name FROM lobby_owners WHERE coalesce(is_business, 0) = 0"),
)
MAX_LISTED = 6


def _first_names(first: str) -> set[str]:
    names = {first, *ALT_FIRST.get(first, ())}
    names.update(nick for nick, formal in ALT_FIRST.items() if first in formal)
    return names


def _key(name: str) -> tuple[str, str] | None:
    if "," in name:  # 'SURNAME, Given'
        surname, given = name.split(",", 1)
        name = f"{given} {surname}"
    tokens = [t for t in person_tokens(name) if t not in {"jr", "sr", "ii", "iii"}]
    return (tokens[0], tokens[-1]) if len(tokens) >= 2 else None


def candidacy_text(c) -> str:
    where = c["division"] + " " + c["state"] if c["division"] else c["state"]
    outcome = {1: ", elected", 0: ""}.get(c["elected"], "")
    party = c["party_name"] or "no party listed"
    return (f"{c['given_names'] or ''} {c['surname']}".strip() +
            f": {party}, {c['chamber']} {where}, {c['poll_date']} {c['event_kind']}{outcome}")


def link(con: sqlite3.Connection) -> int:
    by_key = defaultdict(list)
    for c in con.execute("SELECT * FROM election_candidates ORDER BY poll_date, chamber"):
        key = _key(f"{c['surname']}, {c['given_names'] or ''}")
        if key:
            by_key[key].append(c)

    names = {r[0] for _, sql in PEOPLE for r in con.execute(sql) if r[0]}
    rows = []
    for name in sorted(names):
        key = _key(name)
        if not key:
            continue
        first, surname = key
        hits = [c for f in _first_names(first) for c in by_key.get((f, surname), ())]
        if not hits:
            continue
        hits.sort(key=lambda c: (c["poll_date"], c["chamber"], c["state"]))
        listed = [candidacy_text(c) for c in hits[:MAX_LISTED]]
        if len(hits) > MAX_LISTED:
            listed.append(f"and {len(hits) - MAX_LISTED} more")
        parties = "; ".join(dict.fromkeys(c["party_name"] or "no party listed" for c in hits))
        rows.append((name, "possible_weak" if surname in COMMON_SURNAMES else "possible", len(hits),
                     hits[0]["poll_date"], hits[-1]["poll_date"], parties, " | ".join(listed)))
    with transaction(con):
        con.execute("DELETE FROM candidate_name_matches")
        con.executemany("INSERT INTO candidate_name_matches VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)
