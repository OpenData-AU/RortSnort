"""Source records for the people directory. Names are search keys, never identity keys."""
from __future__ import annotations

import sqlite3

from .names import basic, normalise, parse_person
from .sources.lobbyists import REGISTER_URL

AEC_URL = "https://transparency.aec.gov.au/"
ROLE_LABELS = {
    "mp": "Parliamentary service",
    "candidate": "Election candidate",
    "lobbyist": "Registered lobbyist",
    "former_rep": "Lobbyist with former government role",
    "donor": "Donation disclosure",
    "board": "Board or director",
    "executive": "Executive",
    "committee": "Committee",
    "political": "Political affiliation or office",
}

# Keep the original name, role, dates and source for every relationship. In particular,
# a register publication date is a sighting and a ministerial employment date is separate.
SOURCES = {
    "mp": """
        SELECT p.display_name, CASE s.chamber WHEN 'HoR' THEN 'MP' WHEN 'Senate' THEN 'Senator' ELSE s.chamber END,
               coalesce(s.electorate,s.state), s.start_date, s.end_date, s.note,
               'https://handbook.aph.gov.au/Parliamentarian/' || p.phid
        FROM people p JOIN member_service s USING (phid)
    """,
    "candidate": """
        SELECT surname || ', ' || coalesce(given_names,''), chamber || ' candidate', coalesce(party_name,'No party listed'),
               poll_date, NULL,
               trim(coalesce(division || ' ','') || state || ', ' || event_kind ||
                    CASE elected WHEN 1 THEN ', elected' WHEN 0 THEN ', not elected' ELSE '' END),
               source_url
        FROM election_candidates
    """,
    "lobbyist": """
        SELECT l.name, coalesce(l.position,'Lobbyist'), coalesce(f.trading_name,f.name),
               NULL, coalesce(l.ended_on,f.deregistered_on),
               trim(coalesce('Listed ' || l.published_on || '. ','') ||
                    CASE WHEN l.former_rep = 1 THEN 'Former government representative' ||
                         coalesce(' (' || l.previous_position || ')','') ||
                         coalesce(', left that position ' || l.cessation_date,'') || '.' ELSE '' END),
               ?
        FROM lobby_lobbyists l JOIN lobby_firms f USING (org_id)
    """,
    "political": """
        SELECT person_name, replace(role,'_',' '), party_name, start_date, end_date,
               trim(coalesce(branch || '. ','') ||
                    coalesce('Register sighting ' || first_seen || coalesce(' to ' || last_seen,'') || '.', '')),
               coalesce(nullif(source_url,''),'https://www.aec.gov.au/Parties_and_Representatives/Party_Registration/Registered_parties/')
        FROM party_officials
        UNION ALL
        SELECT p.display_name, 'Parliamentary party affiliation', m.party_name, m.start_date, m.end_date,
               NULL, 'https://handbook.aph.gov.au/Parliamentarian/' || p.phid
        FROM people p JOIN party_membership m USING (phid)
    """,
}

_NAME_SUFFIXES = {"jr", "sr", "ii", "iii"}
_ENTITY_MARKERS = {
    "and", "trust", "trustee", "foundation", "group", "holdings", "services", "party", "union",
    "council", "bank", "company", "university", "club", "fund", "business", "church", "association",
    "proprietary", "pty", "ltd", "limited", "inc", "incorporated", "llp", "plc", "corp",
}
DONOR_NAMES = """
    SELECT donor_name, ? FROM aec_donations_made GROUP BY donor_name
    UNION
    SELECT received_from, ? FROM aec_receipts WHERE receipt_type LIKE 'Donation%' GROUP BY received_from
    UNION
    SELECT donor_name, min(source_url) FROM state_donations
    WHERE coalesce(donor_abn,'') = '' GROUP BY donor_name, source
"""


def name_terms(name: str) -> tuple[str, ...]:
    person = parse_person(name)
    return (*person.given, *person.surname.split()) if person else tuple(basic(name).split())


def _person_donor(name: str) -> bool:
    """An untyped disclosure may name a person. Exclude explicit entity and joint-name markers."""
    parsed = parse_person(name)
    norm = normalise(name)
    terms = basic(name).replace(".", " ").split()
    return bool(parsed and 2 <= len(terms) <= 8 and not norm.trust_name and
                not _ENTITY_MARKERS.intersection(terms) and all(t.replace("-", "").isalpha() for t in terms))


def _donations(con, matches):
    for table, column, sql, args in (
        ("aec_donations_made", "donor_name", """
            SELECT donor_name,'Donor return',donation_to,date,NULL,
                   fy || (CASE WHEN value IS NULL THEN '' ELSE ' · $' || printf('%.2f',value) END), ?
            FROM aec_donations_made
        """, (AEC_URL,)),
        ("aec_receipts", "received_from", """
            SELECT received_from,'Donation received',recipient_name,NULL,NULL,
                   fy || (CASE WHEN value IS NULL THEN '' ELSE ' · $' || printf('%.2f',value) END), ?
            FROM aec_receipts
        """, (AEC_URL,)),
        ("state_donations", "donor_name", """
            SELECT donor_name,jurisdiction || ' donation (' || direction || ')',recipient_name,
                   coalesce(date_made,date_received),NULL,
                   trim(coalesce(period,'') || CASE WHEN amount IS NULL THEN '' ELSE ' · $' || printf('%.2f',amount) END ||
                        coalesce(' · ' || source_ref,'')), source_url
            FROM state_donations
        """, ()),
    ):
        criteria = {
            "aec_donations_made": "1",
            "aec_receipts": "receipt_type LIKE 'Donation%'",
            "state_donations": "coalesce(donor_abn,'') = ''",
        }[table]
        names = [r[0] for r in con.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {criteria}")
                 if r[0] and matches(r[0]) and _person_donor(r[0])]
        for name in names:
            yield from con.execute(f"{sql} WHERE {criteria} AND {column}=?", (*args, name))


def relationships(con: sqlite3.Connection, query: str = "", kind: str = "", offset: int = 0, limit: int = 100):
    """Return a page of records. Multiple results under a name require identity review."""
    query_terms = tuple(t for t in name_terms(query.strip()) if t not in _NAME_SUFFIXES)
    if query.strip() and not query_terms:
        return [], False
    if not query_terms and kind not in ROLE_LABELS:
        return [], False

    def matches(name):
        terms = set(name_terms(name)) - _NAME_SUFFIXES
        return all(q in terms or (len(query_terms) == 1 and any(t.startswith(q) for t in terms))
                   for q in query_terms)

    items = []
    labels = (kind,) if kind in ROLE_LABELS else (label for label in ROLE_LABELS if label != "former_rep")
    for label in labels:
        if label == "former_rep":
            records = con.execute(SOURCES["lobbyist"] + " WHERE l.former_rep = 1", (REGISTER_URL,))
        elif label in SOURCES:
            args = (REGISTER_URL,) if label == "lobbyist" else ()
            records = con.execute(SOURCES[label], args)
        elif label == "donor":
            if query_terms:
                records = _donations(con, matches)
            else:
                records = ((name, "Disclosed name", None, None, None, None, url)
                           for name, url in con.execute(DONOR_NAMES, (AEC_URL, AEC_URL))
                           if name and _person_donor(name))
        else:
            records = con.execute("""
                SELECT person_name,role,company,nullif(appointed,''),nullif(ceased,''),
                       trim(coalesce(notes || ' ', '') ||
                            CASE WHEN former_mp='yes' THEN coalesce(former_mp_detail,'') ELSE '' END),
                       source_url
                FROM company_officers WHERE body=?
            """, (label,))
        for name, role, organisation, start, end, evidence, url in records:
            if not matches(name):
                continue
            items.append(dict(kind=label, name=name, role=role, organisation=organisation,
                              start=start, end=end, evidence=evidence, source_url=url))
    items.sort(key=lambda r: (name_terms(r["name"]), r["kind"], basic(r["organisation"]), r["start"] or "", r["role"] or ""))
    return items[offset:offset + limit], len(items) > offset + limit
