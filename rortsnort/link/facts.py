"""grant_facts / contract_facts: one flat row per award with everything the overview, parliaments and list pages
filter, group or sort on. Rebuilt by `rortsnort link` so those pages scan one narrow table instead of joining four."""
from __future__ import annotations

import sqlite3

from ..db import transaction

# Local member's party, folded to the groups the charts colour (anything else is "OTHER").
PARTY_EXPR = ("CASE WHEN am.award_id IS NULL THEN 'UNKNOWN' WHEN am.phid IS NULL THEN 'VACANT' "
              "WHEN am.party_group IN ('ALP','COALITION','GRN','IND','ON','KAP') THEN am.party_group "
              "WHEN am.party_group IS NULL OR am.party_group='UNKNOWN' THEN 'UNKNOWN' ELSE 'OTHER' END")

# Government of the day for a contract: from award_context, or (for contracts `link context` hasn't reached yet)
# straight from the basis date (signed -> start -> publish), since that needs nothing but the governments table.
CONTRACT_GOVERNMENT = """COALESCE(ac.government_id, (SELECT gv.id FROM governments gv
    WHERE gv.start_date <= COALESCE(c.date_signed, c.start_date, c.publish_date) ORDER BY gv.start_date DESC LIMIT 1))"""

# Also used by the web app as an inline view while contract_facts hasn't been built yet.
CONTRACT_FACTS_SELECT = f"""
    SELECT c.cn_id, c.value, c.date_signed, c.agency,
           (SELECT min(s.name) FROM contract_suppliers s WHERE s.cn_id=c.cn_id) supplier,
           (SELECT s.abn FROM contract_suppliers s WHERE s.cn_id=c.cn_id AND s.abn<>'' ORDER BY s.name LIMIT 1) abn,
           ac.parliament_pid, {CONTRACT_GOVERNMENT} government_id, ac.period, am.electorate, am.alignment, c.withdrawn
    FROM contracts c
    LEFT JOIN award_context ac ON ac.kind='contract' AND ac.award_id=c.cn_id
    LEFT JOIN award_member am ON am.kind='contract' AND am.award_id=c.cn_id"""


def build(con: sqlite3.Connection) -> int:
    con.commit()
    with transaction(con):
        con.execute("DELETE FROM grant_facts")
        con.execute(f"""
            INSERT INTO grant_facts(ga_id, total_value, agency, category, selection_process, basis_date, month, parliament_pid,
                                    period, government_id, electorate, alignment, party_group, party, located, confidence,
                                    recipient_name, member_name)
            SELECT g.ga_id, g.total_value, g.agency, g.category, g.selection_process, ac.basis_date, substr(ac.basis_date,1,7),
                   ac.parliament_pid, ac.period, ac.government_id, am.electorate, COALESCE(am.alignment,'unknown'), am.party_group,
                   {PARTY_EXPR}, am.award_id IS NOT NULL, al.confidence, g.recipient_name, am.member_name
            FROM grant_awards g
            LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id
            LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=g.ga_id
            LEFT JOIN award_location al ON al.kind='grant' AND al.award_id=g.ga_id""")
    con.execute("ANALYZE grant_facts")
    con.commit()
    return con.execute("SELECT count(*) FROM grant_facts").fetchone()[0]


def build_contracts(con: sqlite3.Connection) -> int:
    con.commit()
    with transaction(con):
        con.execute("DELETE FROM contract_facts")
        con.execute(f"""INSERT INTO contract_facts(cn_id, value, date_signed, agency, supplier, abn, parliament_pid, government_id,
                                                   period, electorate, alignment, withdrawn) {CONTRACT_FACTS_SELECT}""")
    con.execute("ANALYZE contract_facts")
    con.commit()
    return con.execute("SELECT count(*) FROM contract_facts").fetchone()[0]
