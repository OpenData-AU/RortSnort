"""Party registry helpers: canonical parties, branch handling, and government/opposition grouping.

Source strings vary a lot:
  APH:  'Australian Labor Party', 'Liberal Party of Australia', 'National Party of Australia', 'Independent'
  AEC:  'Australian Labor Party (ACT Branch)', 'Liberal National Party of Queensland',
        'Liberal Party of Australia - NSW Division', 'The Nationals - Victoria', 'Australian Greens Federal'
"""
from __future__ import annotations

import re
import sqlite3

from .names import basic

# (regex on basic()-normalised name, canonical federal party, group)
_RULES: list[tuple[str, str, str]] = [
    (r"democratic labor|lang labor|national labour|anti-communist|non-communist", "", "OTHER"),
    (r"\blabor\b|\balp\b", "Australian Labor Party", "ALP"),
    (r"liberal national party|\blnp\b", "Liberal National Party of Queensland", "COALITION"),
    (r"country liberal|\bclp\b", "Country Liberal Party", "COALITION"),
    (r"\bliberal\b|\blib\b", "Liberal Party of Australia", "COALITION"),
    (r"\bnational(s)?\b|\bnpa\b|\bcountry party\b|\bnat\b", "National Party of Australia", "COALITION"),
    (r"\bgreens?\b|\bgrn\b", "Australian Greens", "GRN"),
    (r"one nation|\bphon\b", "Pauline Hanson's One Nation", "ON"),
    (r"katter|\bkap\b", "Katter's Australian Party", "KAP"),
    (r"united australia|palmer united|\buap\b|\bpup\b", "United Australia Party", "UAP"),
    (r"centre alliance|nick xenophon|\bnxt\b", "Centre Alliance", "CA"),
    (r"jacqui lambie|\bjln\b", "Jacqui Lambie Network", "JLN"),
    (r"^independents?$|^ind$", "Independent", "IND"),
]

_STATE_BRANCH = [
    (r"\b(nsw|new south wales)\b", "NSW"), (r"\b(vic|victoria(n)?)\b", "VIC"), (r"\b(qld|queensland)\b", "QLD"),
    (r"\b(wa|western australia(n)?)\b", "WA"), (r"\b(sa|south australia(n)?)\b", "SA"),
    (r"\b(tas|tasmania(n)?)\b", "TAS"), (r"\b(act|australian capital territory)\b", "ACT"),
    (r"\b(nt|northern territory)\b", "NT"),
]


def classify(name: str) -> tuple[str | None, str]:
    """Return (canonical federal party name or None, group code)."""
    b = basic(name)
    for pat, canon, grp in _RULES:
        if re.search(pat, b):
            return (canon or None), grp
    return None, "OTHER"


def party_group(name: str | None) -> str:
    if not name:
        return "UNKNOWN"
    return classify(name)[1]


def branch_of(name: str) -> str:
    b = basic(name)
    if "queensland" in b and "liberal national" in b:
        return "QLD"
    if re.search(r"\bfederal\b|national (secretariat|executive|office)", b):
        return "federal"
    for pat, code in _STATE_BRANCH:
        if re.search(pat, b):
            return code
    return "federal"


def ensure_party(con: sqlite3.Connection, name: str, abbrev: str | None = None, source: str = "",
                 branch: str | None = None) -> int:
    """Insert/find a party row by exact name; link to its canonical federal parent; register alias."""
    name = name.strip()
    row = con.execute("SELECT party_id FROM parties WHERE name=?", (name,)).fetchone()
    canon, grp = classify(name)
    if row:
        pid = row[0]
    else:
        parent = None
        if canon and canon != name:
            parent = ensure_party(con, canon, source="canonical")
        cur = con.execute(
            "INSERT INTO parties(name,abbrev,branch,parent_party_id,coalition_group,source) VALUES(?,?,?,?,?,?)",
            (name, abbrev, branch or branch_of(name), parent, grp, source))
        pid = cur.lastrowid
    con.execute("INSERT OR IGNORE INTO party_aliases(alias,party_id) VALUES(?,?)", (basic(name), pid))
    return pid


def resolve_party(con: sqlite3.Connection, text: str, known_party: bool = False) -> int | None:
    """Map a free-text recipient (e.g. AEC 'Australian Labor Party (ACT Branch)') to a party_id, creating
    a branch row under the canonical parent when the text is a recognisable party. With known_party=True
    (the text came from a party return) unrecognised minor parties are created too, grouped OTHER."""
    if not text:
        return None
    b = basic(text)
    r = con.execute("SELECT party_id FROM party_aliases WHERE alias=?", (b,)).fetchone()
    if r:
        return r[0]
    canon, grp = classify(text)
    if canon is None and not known_party:
        return None
    return ensure_party(con, text.strip(), source="alias")
