"""Automated flags for grants that look unusual. Each flag is a lead for review, not a finding.

Thresholds live in FLAGS so the website can explain every flag in plain words.
"""
from __future__ import annotations

import logging
import sqlite3
from itertools import groupby
from statistics import median

from ..db import transaction
from .election_margins import MARGINAL_MARGIN, result_history

log = logging.getLogger(__name__)

MIN_VALUE = 100_000           # ignore small grants for most flags
SHORT_WINDOW_DAYS = 14        # application window shorter than this
OUTSIZED_MULTIPLE = 10        # value vs program median
NEW_ENTITY_DAYS = 180         # ABN/company registered this soon before approval
PRE_ELECTION_DAYS = 90        # approved this close before a general election

FLAGS: dict[str, tuple[str, str]] = {
    "single_recipient": ("Only recipient", f"The only grant awarded under its grant opportunity (≥ ${MIN_VALUE:,})."),
    "short_window": ("Short application window", f"Its grant opportunity was open for applications for fewer than {SHORT_WINDOW_DAYS} days."),
    "before_close": ("Approved before applications closed", "A competitive grant approved before its grant opportunity's closing date for applications (≥ $100k)."),
    "non_competitive_large": ("Large non-competitive", "One-off/ad hoc grant worth ≥ $1m, or closed non-competitive grant worth ≥ $5m."),
    "caretaker": ("Caretaker period", f"Approved after parliament was dissolved for an election, before polling day (≥ ${MIN_VALUE:,})."),
    "pre_election": ("Pre-election", f"Approved within {PRE_ELECTION_DAYS} days before a general election, outside caretaker (≥ ${MIN_VALUE:,})."),
    "marginal_seat": ("Marginal seat", f"The latest AEC result before approval in this division had a two-candidate-preferred margin below {MARGINAL_MARGIN} percentage points."),
    "near_election": ("Near election", f"Approved in the {PRE_ELECTION_DAYS} days before this division's next recorded general election or by-election."),
    "outsized": ("Outsized for program", f"Worth more than {OUTSIZED_MULTIPLE}× the median grant in the same program (≥ 20 grants, ≥ $250k)."),
    "big_variation": ("Large variation", "Later variations more than doubled the original value (≥ $100k added)."),
    "new_entity": ("New recipient", f"The recipient's ABN or company was registered fewer than {NEW_ENTITY_DAYS} days before approval."),
    "after_end": ("Approved after it ended", "Approval date is after the grant's own end date."),
    "donor": ("Political donor", "The recipient (high-confidence name match) disclosed ≥ $1,000 of political donations in AEC returns."),
    "name_match": ("Name matches office-holder", "The recipient's name contains the name of an MP or party official in office at the time."),
    "candidate_officer": ("Officer shares a candidate's name", f"A listed director or executive of the recipient has the same first name and surname as someone who stood as a federal election candidate before the grant was approved (uncommon surnames only, ≥ ${MIN_VALUE:,}). The officer's own appointment dates are often unknown."),
}


def election_flags(con: sqlite3.Connection):
    """Use the preceding result and next poll for the grant recipient's division."""
    polls = con.cursor()
    polls.row_factory = sqlite3.Row
    polls.execute("SELECT * FROM electorate_results ORDER BY electorate, state, poll_date")

    def division(row):
        return row["electorate"].lower(), row["state"].lower()

    details = {(key, poll["poll_date"]): poll["marginal_detail"]
               for key, group in groupby(polls, key=division)
               for poll in result_history(group) if poll["marginal_detail"]}

    for ga, seat, state, date, before, after, kind, days in con.execute("""
        WITH timing AS MATERIALIZED (
            SELECT g.ga_id, al.electorate, g.approval_date,
                   coalesce(eb.state, al.state) AS state,
                   (SELECT r.poll_date FROM electorate_results r
                    WHERE r.electorate=al.electorate AND r.state=coalesce(eb.state, al.state)
                      AND r.poll_date < g.approval_date ORDER BY r.poll_date DESC LIMIT 1) AS previous,
                   (SELECT r.poll_date FROM electorate_results r
                    WHERE r.electorate=al.electorate AND r.state=coalesce(eb.state, al.state)
                      AND r.poll_date >= g.approval_date ORDER BY r.poll_date LIMIT 1) AS upcoming
            FROM award_location al JOIN grant_awards g ON g.ga_id=al.award_id
            LEFT JOIN electorate_boundaries eb ON eb.set_id=al.boundary_set_id AND eb.electorate=al.electorate
            WHERE al.kind='grant' AND g.approval_date IS NOT NULL
        )
        SELECT t.ga_id, t.electorate, t.state, t.approval_date, t.previous,
               t.upcoming, n.event_kind, julianday(t.upcoming) - julianday(t.approval_date) AS days
        FROM timing t
        LEFT JOIN electorate_results p ON p.electorate=t.electorate AND p.state=t.state AND p.poll_date=t.previous
        LEFT JOIN electorate_results n ON n.electorate=t.electorate AND n.state=t.state AND n.poll_date=t.upcoming
        WHERE 100 * p.winner_votes < ? * (p.winner_votes + p.runner_up_votes)
           OR days BETWEEN 1 AND ?
    """, (50 + MARGINAL_MARGIN, PRE_ELECTION_DAYS)):
        margin_detail = details.get(((seat.lower(), state.lower()), before)) if state else None
        if margin_detail:
            yield ga, "marginal_seat", f"{seat}. {margin_detail} Grant approved {date}."
        if days is not None and 1 <= days <= PRE_ELECTION_DAYS:
            yield ga, "near_election", f"{seat}: approved {int(days)} days before the {after} {kind} poll"


def compute(con: sqlite3.Connection) -> dict:
    out: list[tuple[str, str, str]] = []
    add = lambda ga, flag, detail: out.append((ga, flag, detail))
    out.extend(election_flags(con))

    # single recipient under a GO
    for ga, go, title, v in con.execute(f"""
        WITH r AS (SELECT go_id, count(DISTINCT COALESCE(recipient_abn, recipient_name)) n FROM grant_awards
                   WHERE go_id IS NOT NULL AND go_id <> '' GROUP BY go_id)
        SELECT g.ga_id, g.go_id, go.title, g.total_value FROM grant_awards g JOIN r ON r.go_id=g.go_id
        LEFT JOIN grant_opportunities go ON go.go_id=g.go_id
        WHERE r.n = 1 AND g.total_value >= {MIN_VALUE}"""):
        add(ga, "single_recipient", f"only recipient under {go}{': ' + title if title else ''}")

    # short application window (needs GO publish/close dates from a GO export)
    for ga, go, days in con.execute(f"""
        SELECT g.ga_id, g.go_id, julianday(go.close_date) - julianday(go.publish_date) d
        FROM grant_awards g JOIN grant_opportunities go ON go.go_id=g.go_id
        WHERE go.publish_date IS NOT NULL AND go.close_date IS NOT NULL
          AND julianday(go.close_date) - julianday(go.publish_date) BETWEEN 0 AND {SHORT_WINDOW_DAYS - 1}"""):
        add(ga, "short_window", f"{go} open for {int(days)} day{'s' if int(days) != 1 else ''}")

    for ga, go, appr, close in con.execute(f"""
        SELECT g.ga_id, g.go_id, g.approval_date, go.close_date FROM grant_awards g JOIN grant_opportunities go ON go.go_id=g.go_id
        WHERE go.close_date IS NOT NULL AND g.approval_date IS NOT NULL AND g.approval_date < go.close_date
          AND g.total_value >= {MIN_VALUE}
          AND (g.selection_process LIKE 'Open Competitive%' OR g.selection_process LIKE 'Targeted or Restricted Competitive%')"""):
        add(ga, "before_close", f"approved {appr}; {go} closed {close}")

    for ga, sp, v in con.execute("""SELECT ga_id, selection_process, total_value FROM grant_awards
                                    WHERE (total_value >= 5000000 AND selection_process LIKE 'Closed Non%')
                                       OR (total_value >= 1000000 AND selection_process LIKE 'One-off%')"""):
        add(ga, "non_competitive_large", sp)

    for ga, d in con.execute(f"""SELECT ac.award_id, ac.basis_date FROM award_context ac JOIN grant_awards g ON g.ga_id=ac.award_id
                                 WHERE ac.kind='grant' AND ac.period='caretaker' AND g.total_value >= {MIN_VALUE}"""):
        add(ga, "caretaker", f"approved {d}")

    for ga, d, e in con.execute(f"""
        SELECT ac.award_id, ac.basis_date, min(p.election_date) FROM award_context ac
        JOIN parliaments p ON p.election_date > ac.basis_date
        JOIN grant_awards g ON g.ga_id=ac.award_id
        WHERE ac.kind='grant' AND ac.period='sitting' AND ac.basis_date IS NOT NULL AND g.total_value >= {MIN_VALUE}
        GROUP BY ac.award_id HAVING julianday(min(p.election_date)) - julianday(ac.basis_date) <= {PRE_ELECTION_DAYS}"""):
        add(ga, "pre_election", f"approved {d}, election {e}")

    by_prog: dict[str, list] = {}
    for ga, prog, v in con.execute("SELECT ga_id, program, total_value FROM grant_awards WHERE program IS NOT NULL AND total_value > 0"):
        by_prog.setdefault(prog, []).append((ga, v))
    for prog, items in by_prog.items():
        if len(items) < 20:
            continue
        med = median(v for _, v in items)
        for ga, v in items:
            if v >= 250_000 and med > 0 and v > OUTSIZED_MULTIPLE * med:
                add(ga, "outsized", f"{v / med:,.0f}× the program median (${med:,.0f})")

    for ga, v, var in con.execute("""SELECT ga_id, value, variation_value FROM grant_awards
                                     WHERE value > 0 AND variation_value >= 100000 AND variation_value > value"""):
        add(ga, "big_variation", f"original ${v:,.0f}, varied by +${var:,.0f}")

    for ga, appr, reg, src in con.execute(f"""
        SELECT g.ga_id, g.approval_date, COALESCE(a.registered, e.status_from), CASE WHEN a.registered IS NOT NULL THEN 'company registered' ELSE 'ABN active from' END
        FROM grant_awards g JOIN abr_entities e ON e.abn=g.recipient_abn LEFT JOIN asic_companies a ON a.acn=e.acn
        WHERE g.approval_date IS NOT NULL AND g.total_value >= {MIN_VALUE}
          AND julianday(g.approval_date) - julianday(COALESCE(a.registered, e.status_from)) BETWEEN 0 AND {NEW_ENTITY_DAYS}"""):
        add(ga, "new_entity", f"{src} {reg}, approved {appr}")

    for ga, a, e in con.execute("""SELECT ga_id, approval_date, end_date FROM grant_awards
                                   WHERE approval_date > end_date AND end_date >= '2000-01-01' AND total_value >= 100000"""):
        add(ga, "after_end", f"approved {a}, ended {e}")

    for ga, donated in con.execute("""
        WITH d AS (SELECT dm.abn, sum(r.value) donated FROM (SELECT DISTINCT abn, aec_name FROM donor_matches
                     WHERE tier='high' AND review_status <> 'false_positive' AND abn <> '') dm
                   JOIN aec_receipts r ON r.received_from=dm.aec_name AND r.receipt_type LIKE 'Donation%'
                   GROUP BY dm.abn HAVING sum(r.value) >= 1000)
        SELECT g.ga_id, d.donated FROM grant_awards g JOIN d ON d.abn=g.recipient_abn"""):
        add(ga, "donor", f"${donated:,.0f} of disclosed donations under matching names")

    for ga, who, role in con.execute("""SELECT award_id, person_name, person_role FROM name_matches
                                        WHERE kind='grant' AND score >= 0.5 AND review_status <> 'false_positive'"""):
        add(ga, "name_match", f"{who} ({role})")

    # Officers already reviewed as namesakes of an MP are not counted: the candidate is usually that MP.
    officers = {}
    for abn, who, role, party, first, last in con.execute("""
        WITH o AS (SELECT abn, person_name, role, former_mp FROM company_officers WHERE abn <> ''
                   UNION SELECT e.abn, o.person_name, o.role, o.former_mp FROM company_officers o
                   JOIN abr_entities e ON e.acn=o.acn WHERE o.acn <> '')
        SELECT o.abn, o.person_name, o.role, m.parties, m.first_poll, m.last_poll FROM o
        JOIN candidate_name_matches m ON m.name=o.person_name AND m.confidence='possible'
        WHERE coalesce(o.former_mp,'') <> 'name_match_only'
        ORDER BY o.abn, o.person_name"""):
        span = first[:4] + ("" if first[:4] == last[:4] else f"–{last[:4]}")
        officers.setdefault(abn, []).append((first, f"{who} ({role}): {party} candidate {span}"))
    if officers:
        for ga, abn, approved in con.execute(
                f"SELECT ga_id, recipient_abn, approval_date FROM grant_awards WHERE total_value >= {MIN_VALUE} "
                f"AND approval_date IS NOT NULL AND recipient_abn IN ({','.join('?' * len(officers))})", list(officers)):
            people = [text for first, text in officers[abn] if first <= approved]  # stood before the approval
            if people:
                add(ga, "candidate_officer", "; ".join(people))

    with transaction(con):
        con.execute("DELETE FROM grant_flags")
        con.executemany("INSERT OR IGNORE INTO grant_flags(ga_id, flag, detail) VALUES(?,?,?)", out)
    counts = {f: c for f, c in con.execute("SELECT flag, count(*) FROM grant_flags GROUP BY flag")}
    log.info("flags: %s", counts)
    if not con.execute("SELECT 1 FROM grant_opportunities WHERE publish_date IS NOT NULL AND close_date IS NOT NULL LIMIT 1").fetchone():
        log.warning("flags: no grant opportunity open (publish) dates loaded, so 'short_window' can't be computed. "
                    "The GrantConnect GO list export only has close dates; open dates are on GO detail pages.")
    return counts
