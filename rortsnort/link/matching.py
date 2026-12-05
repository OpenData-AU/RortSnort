"""Name-based matching. Everything produced here is a *possible* match for human review.

1. entity_names: every known name of every grant recipient / contract supplier (as given, ABR main/business
   names, ASIC current/previous names), normalised with trust parsing.
2. name_matches: entity names containing the name of a person in office on the award date
   (sitting MPs/senators, party officials).
3. donor_matches: AEC disclosure counterparties (donors, payers, associated entities) ↔ entities.
4. state_donor_matches: state/territory donation disclosure donors ↔ entities (also by published ABN).
"""
from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from collections import defaultdict

from rapidfuzz import fuzz, process

from ..db import transaction
from ..names import basic, normalise, parse_person, strip_legal, tokens

log = logging.getLogger(__name__)

# Most common Australian surnames: matches on these need stronger evidence.
COMMON_SURNAMES = set("""smith jones williams brown wilson taylor johnson white martin anderson thompson nguyen thomas
walker harris lee ryan robinson kelly king davis wright evans roberts green hall wood jackson clarke patel khan lewis
james phillips mitchell turner campbell baker young scott murphy miller allen hill moore cooper morris ward watson
clark edwards collins stewart hughes bell""".split())

INDIVIDUAL_TYPES = {"IND"}  # ABR entity type code for individual/sole trader


# ------------------------------------------------------------------ entity names

def build_entity_names(con: sqlite3.Connection) -> int:
    rows: list[tuple] = []

    def add(abn, raw, origin):
        if not raw or not raw.strip():
            return
        nn = normalise(raw)
        if nn.norm:
            rows.append((abn or "", raw.strip(), nn.norm, nn.trust_name, nn.trustee, origin))

    for r in con.execute("SELECT DISTINCT recipient_abn, recipient_name FROM grant_awards"):
        add(r[0], r[1], "grant_recipient")
    for r in con.execute("SELECT DISTINCT abn, name FROM contract_suppliers"):
        add(r[0], r[1], "contract_supplier")
    for r in con.execute("SELECT abn, name FROM abr_entities"):
        add(r[0], r[1], "abr_main")
    for r in con.execute("SELECT abn, name FROM abr_names"):
        add(r[0], r[1], "abr_business")
    for r in con.execute(
            "SELECT COALESCE(e.abn, a.abn), a.name, a.previous_names FROM asic_companies a "
            "LEFT JOIN abr_entities e ON e.acn=a.acn"):
        add(r[0], r[1], "asic")
        for p in json.loads(r[2]) if r[2] else []:
            add(r[0], p.get("name"), "asic_previous")
    log.info("entity names: %d names built", len(rows))
    with transaction(con):
        con.execute("DELETE FROM entity_names")
        con.executemany("INSERT OR IGNORE INTO entity_names(abn,raw_name,norm_name,trust_name,trustee,origin) VALUES(?,?,?,?,?,?)", rows)
    return len(rows)


# ------------------------------------------------------------------ people in office

class PersonIdx:
    """surname -> list of (person_kind, ref, display, role, given_variants, surname, start, end)."""

    def __init__(self, con: sqlite3.Connection):
        self.by_surname: dict[str, list[dict]] = defaultdict(list)
        for r in con.execute(
                "SELECT p.phid, p.display_name, p.given_names, p.surname, p.preferred_name, ms.chamber, ms.electorate, ms.state, "
                "ms.start_date, ms.end_date FROM member_service ms JOIN people p USING(phid)"):
            pn = self._person(r["given_names"], r["surname"], r["display_name"])
            if not pn:
                continue
            given = set(pn.given[:1])
            if r["preferred_name"]:
                given |= {basic(x) for x in r["preferred_name"].split()[:1]}
            role = f"MP for {r['electorate']}" if r["chamber"] == "HoR" else f"Senator for {r['state']}"
            self._add(pn.surname, dict(kind="mp", ref=r["phid"], name=r["display_name"], role=role, given=given,
                                       start=r["start_date"], end=r["end_date"]))
        for r in con.execute("SELECT * FROM party_officials"):
            pn = self._person(r["given_names"], r["surname"], r["person_name"])
            if not pn:
                continue
            start = r["start_date"] or r["first_seen"]
            end = r["end_date"] or (r["last_seen"] if r["source"] == "aec_register" and r["end_date"] else None)
            self._add(pn.surname, dict(kind="party_official", ref=str(r["id"]), name=r["person_name"],
                                       role=f"{r['role'].replace('_', ' ')}, {r['party_name']}", given=set(pn.given[:1]),
                                       start=start, end=end, undated=not (r["start_date"] or r["first_seen"])))

    @staticmethod
    def _person(given, surname, display):
        if given and surname:
            g = [t for t in tokens(basic(given)) if t]
            s = basic(surname)
            return parse_person(f"{s}, {' '.join(g)}") if g and s else None
        return parse_person(display)

    def _add(self, surname, rec):
        # index by last surname token ('van der berg' -> 'berg') for lookup; keep full surname for checking
        rec["surname"] = surname
        self.by_surname[surname.split()[-1]].append(rec)

    def candidates(self, toks: set[str], d: str | None):
        for t in toks:
            for p in self.by_surname.get(t, ()):
                if d and p["start"] and d < p["start"]:
                    continue
                if d and p["end"] and d >= p["end"]:
                    continue
                yield p


def _score_person(p: dict, ent_norm: str, ent_toks: list[str], is_individual: bool) -> tuple[str, float] | None:
    sur = p["surname"]
    sur_toks = sur.split()
    if not all(s in ent_toks for s in sur_toks):
        return None
    joined = " ".join(ent_toks)
    best = None
    for g in p["given"]:
        if not g:
            continue
        if is_individual and joined in (f"{g} {sur}", f"{sur} {g}") or (is_individual and joined.startswith(g + " ") and joined.endswith(" " + sur)):
            best = max(best or ("", 0), ("sole_trader_exact", 0.95), key=lambda x: x[1])
        elif re.search(rf"\b{re.escape(g)} (\w+ )?{re.escape(sur)}\b", joined):
            best = max(best or ("", 0), ("exact_full", 0.8), key=lambda x: x[1])
        elif g in ent_toks:
            best = max(best or ("", 0), ("given+surname", 0.55), key=lambda x: x[1])
        elif re.search(rf"\b{re.escape(g[0])} {re.escape(sur)}\b", joined):
            best = max(best or ("", 0), ("initial+surname", 0.35), key=lambda x: x[1])
    if not best:
        return None
    kind, score = best
    if sur in COMMON_SURNAMES:
        score *= 0.6
    if p.get("undated"):
        score *= 0.7
    # long company names containing a name somewhere are weaker evidence than short ones
    score *= 1 / (1 + max(0, len(ent_toks) - 4) * 0.08)
    return kind, round(score, 3)


def link_people(con: sqlite3.Connection, min_score: float = 0.2) -> int:
    idx = PersonIdx(con)
    ind = {r[0] for r in con.execute("SELECT abn FROM abr_entities WHERE entity_type_code IN ('IND')")}
    names_by_abn: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for r in con.execute("SELECT abn, raw_name, norm_name, origin FROM entity_names"):
        names_by_abn[r[0]].append((r[1], r[2], r[3]))

    awards = con.execute(
        "SELECT 'grant' kind, ga_id id, recipient_abn abn, recipient_name name, ac.basis_date d FROM grant_awards g "
        "LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id "
        "UNION ALL SELECT 'contract', s.cn_id, s.abn, s.name, ac.basis_date FROM contract_suppliers s "
        "LEFT JOIN award_context ac ON ac.kind='contract' AND ac.award_id=s.cn_id").fetchall()
    out = []
    log.info("name matching: %d awards against %d indexed surnames", len(awards), len(idx.by_surname))
    for i, (kind, aid, abn, name, d) in enumerate(awards, 1):
        if i % 100000 == 0:
            log.info("name matching: %d/%d awards, %d candidate matches so far", i, len(awards), len(out))
        names = names_by_abn.get(abn or "", []) if abn else []
        if name and not any(n[0] == name for n in names):
            nn = normalise(name)
            names = names + [(name, nn.norm, "as_given")]
        for raw, norm, origin in names:
            toks = tokens(norm)
            if len(toks) < 2:
                continue
            tset = set(toks)
            for p in idx.candidates(tset, d):
                s = _score_person(p, norm, toks, abn in ind)
                if s and s[1] >= min_score:
                    out.append((kind, aid, abn, raw, p["kind"], p["ref"], p["name"], p["role"], s[0], s[1], origin))
    with transaction(con):
        con.execute("DELETE FROM name_matches")
        con.executemany(
            "INSERT OR IGNORE INTO name_matches(kind,award_id,abn,entity_name,person_kind,person_ref,person_name,person_role,match_type,score,matched_on) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)", out)
        _apply_reviews(con, "name_matches", "kind||'|'||award_id||'|'||person_kind||'|'||person_ref||'|'||entity_name")
    return len(out)


# ------------------------------------------------------------------ donors

def _entity_index(con: sqlite3.Connection):
    ents = con.execute("SELECT DISTINCT abn, raw_name, norm_name, trust_name, trustee FROM entity_names").fetchall()
    by_norm: dict[str, list] = defaultdict(list)
    by_trust: dict[str, list] = defaultdict(list)
    for e in ents:
        by_norm[e["norm_name"]].append(e)
        if e["trust_name"]:
            by_trust[e["trust_name"]].append(e)
    return ents, by_norm, by_trust


def match_names(names: list, by_norm: dict, by_trust: dict, fuzzy_threshold: int = 92) -> list[tuple]:
    """Match donor names (rows with raw_name, norm_name, trust_name, trustee) to entity names.
    Returns (raw_name, abn, entity_name, tier, score, matched_on) tuples."""
    out = []
    for a in names:
        hits = []
        for e in by_norm.get(a["norm_name"], []):
            hits.append((e, "high", 1.0, "exact_name"))
        if a["trust_name"]:
            for e in by_trust.get(a["trust_name"], []):
                hits.append((e, "high", 0.95, "trust_name"))
        if a["trustee"] and len(tokens(a["trustee"])) >= 1:
            for e in by_norm.get(a["trustee"], []):
                hits.append((e, "medium", 0.75, "trustee"))
        seen = set()
        for e, tier, score, how in hits:
            k = (e["abn"], e["raw_name"])
            if k in seen:
                continue
            seen.add(k)
            out.append((a["raw_name"], e["abn"], e["raw_name"], tier, score, how))

    # Fuzzy pass, blocked on the first distinctive token, only for names not matched above.
    matched = {o[0] for o in out}
    block: dict[str, list[str]] = defaultdict(list)
    for n in by_norm:
        toks = [t for t in tokens(n) if len(t) > 2]
        if len(toks) >= 2:
            block[toks[0]].append(n)
    for a in names:
        if a["raw_name"] in matched:
            continue
        toks = [t for t in tokens(a["norm_name"]) if len(t) > 2]
        if len(toks) < 2 or len(a["norm_name"]) < 8:
            continue
        choices = block.get(toks[0], [])
        if not choices:
            continue
        for cand, sc, _ in process.extract(a["norm_name"], choices, scorer=fuzz.token_sort_ratio, limit=3, score_cutoff=fuzzy_threshold):
            for e in by_norm[cand]:
                out.append((a["raw_name"], e["abn"], e["raw_name"], "low", round(sc / 100 * 0.6, 3), "fuzzy"))
    return out


def link_donors(con: sqlite3.Connection, fuzzy_threshold: int = 92) -> int:
    ents, by_norm, by_trust = _entity_index(con)
    aec = con.execute("SELECT raw_name, norm_name, trust_name, trustee FROM aec_names").fetchall()
    log.info("donor matching: %d AEC names against %d entity names", len(aec), len(ents))
    out = match_names(aec, by_norm, by_trust, fuzzy_threshold)
    log.info("donor matching: %d matches (exact/trust/trustee/fuzzy)", len(out))
    with transaction(con):
        con.execute("DELETE FROM donor_matches")
        con.executemany("INSERT OR IGNORE INTO donor_matches(aec_name,abn,entity_name,tier,score,matched_on) VALUES(?,?,?,?,?,?)", out)
        _apply_reviews(con, "donor_matches", "aec_name||'|'||COALESCE(abn,'')||'|'||entity_name")
    return len(out)


def link_state_donors(con: sqlite3.Connection, fuzzy_threshold: int = 92) -> int:
    """State/territory donor names ↔ entities: by published donor ABN (NSW, TAS) and by name, as for AEC."""
    ents, by_norm, by_trust = _entity_index(con)
    names = con.execute("SELECT raw_name, norm_name, trust_name, trustee FROM state_donor_names").fetchall()
    log.info("state donor matching: %d names against %d entity names", len(names), len(ents))
    out = match_names(names, by_norm, by_trust, fuzzy_threshold)
    # A published ABN that is one of our entities is the strongest evidence; keep the entity's own name.
    abn_rows = con.execute("""SELECT DISTINCT d.donor_name, en.abn, en.raw_name FROM state_donations d
                              JOIN entity_names en ON en.abn = d.donor_abn
                              WHERE d.donor_abn IS NOT NULL AND length(d.donor_abn) = 11""").fetchall()
    out += [(r[0], r[1], r[2], "high", 1.0, "abn") for r in abn_rows]
    log.info("state donor matching: %d matches (%d by ABN)", len(out), len(abn_rows))
    with transaction(con):
        con.execute("DELETE FROM state_donor_matches")
        con.executemany("INSERT OR IGNORE INTO state_donor_matches(donor_name,abn,entity_name,tier,score,matched_on) VALUES(?,?,?,?,?,?)", out)
        _apply_reviews(con, "state_donor_matches", "donor_name||'|'||COALESCE(abn,'')||'|'||entity_name")
    return con.execute("SELECT count(*) FROM state_donor_matches").fetchone()[0]


def _apply_reviews(con: sqlite3.Connection, table: str, key_expr: str) -> None:
    con.execute(
        f"UPDATE {table} SET review_status=(SELECT status FROM reviews r WHERE r.table_name=? AND r.natural_key={key_expr}), "
        f"notes=(SELECT notes FROM reviews r WHERE r.table_name=? AND r.natural_key={key_expr}) "
        f"WHERE EXISTS (SELECT 1 FROM reviews r WHERE r.table_name=? AND r.natural_key={key_expr})", (table, table, table))


def record_review(con: sqlite3.Connection, table: str, row_id: int, status: str, notes: str | None = None) -> None:
    assert table in ("name_matches", "donor_matches", "state_donor_matches") and status in ("unreviewed", "confirmed", "false_positive")
    key_expr = {"name_matches": "kind||'|'||award_id||'|'||person_kind||'|'||person_ref||'|'||entity_name",
                "donor_matches": "aec_name||'|'||COALESCE(abn,'')||'|'||entity_name",
                "state_donor_matches": "donor_name||'|'||COALESCE(abn,'')||'|'||entity_name"}[table]
    nk = con.execute(f"SELECT {key_expr} FROM {table} WHERE id=?", (row_id,)).fetchone()[0]
    con.execute("INSERT INTO reviews(table_name,natural_key,status,notes) VALUES(?,?,?,?) ON CONFLICT(table_name,natural_key) "
                "DO UPDATE SET status=excluded.status, notes=excluded.notes, reviewed_at=datetime('now')", (table, nk, status, notes))
    con.execute(f"UPDATE {table} SET review_status=?, notes=? WHERE id=?", (status, notes, row_id))
    con.commit()
