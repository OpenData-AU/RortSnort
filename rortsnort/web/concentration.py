"""Concentration of award counts and disclosed values by recipient ABN."""
from __future__ import annotations

from collections import defaultdict
import sqlite3

CUTS = (25, 100, 500)
TARGET = 0.8

CONTRACTS = """
    SELECT DISTINCT s.cn_id, s.abn, c.value
    FROM contract_suppliers s
    JOIN contracts c ON c.cn_id = s.cn_id
    WHERE c.withdrawn = 0 AND length(s.abn) = 11 AND s.abn NOT GLOB '*[^0-9]*'
"""

GRANTS = """
    SELECT ga_id, recipient_abn, total_value
    FROM grant_awards
    WHERE length(recipient_abn) = 11 AND recipient_abn NOT GLOB '*[^0-9]*'
"""

# Rank ABNs independently on each measure. A notice contributes to each supplier's
# rank, but counts once in the concentration at the first rank that covers it.
DISTRIBUTION = """
    WITH awards(award, abn, value) AS MATERIALIZED ({source}),
    totals AS (
        SELECT abn, count(*) AS n, round(sum(value), 2) AS value
        FROM awards GROUP BY abn
    ),
    ranked AS (
        SELECT abn,
               row_number() OVER (ORDER BY n DESC, abn) AS count_rank,
               row_number() OVER (ORDER BY value DESC NULLS LAST, abn) AS value_rank
        FROM totals
    ),
    first_covered AS (
        SELECT award, min(count_rank) AS count_rank, min(value_rank) AS value_rank, max(a.value) AS value
        FROM awards a JOIN ranked r USING (abn)
        GROUP BY award
    )
    SELECT 'count', count_rank, count(*) FROM first_covered GROUP BY count_rank
    UNION ALL
    SELECT 'value', value_rank, sum(value) FROM first_covered WHERE value IS NOT NULL GROUP BY value_rank
"""


def _measure(buckets: list[tuple[int, float]]) -> dict:
    total = sum(amount for _, amount in buckets)
    cumulative = 0
    cut_totals = dict.fromkeys(CUTS, 0)
    reach_80 = None
    for rank, amount in sorted(buckets):
        cumulative += amount
        for cut in CUTS:
            if rank <= cut:
                cut_totals[cut] = cumulative
        # Some historical records can contain negative adjustments. Report the
        # first rank at which the cumulative attributed value reaches the target.
        if reach_80 is None and total > 0 and cumulative >= TARGET * total:
            reach_80 = rank
    return {
        "total": total,
        "shares": {cut: 100 * amount / total if total > 0 else None for cut, amount in cut_totals.items()},
        "reach_80": reach_80,
    }


def award_concentration(con: sqlite3.Connection) -> dict:
    result = {}
    for kind, source in (("Contracts", CONTRACTS), ("Grants", GRANTS)):
        by_measure = defaultdict(list)
        for measure, rank, amount in con.execute(DISTRIBUTION.format(source=source)):
            by_measure[measure].append((rank, amount))
        result[kind] = {measure: _measure(by_measure[measure]) for measure in ("count", "value")}
    return result
