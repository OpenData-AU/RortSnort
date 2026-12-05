"""Queries shared by the electorate views and static export."""
from __future__ import annotations

import re

from shapely import from_wkb, orient_polygons, transform
from shapely.geometry import mapping

from ..link.election_margins import result_history

PAGE_SIZE = 50


def static_awards_path(name, state, category):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"/data/electorates/{slug}-{state.lower()}-{category}.json"


LOCATION = """
    FROM award_location al
    LEFT JOIN electorate_boundaries eb ON eb.set_id=al.boundary_set_id AND eb.electorate=al.electorate
    LEFT JOIN electorate_boundary_sets bs ON bs.set_id=al.boundary_set_id
"""
# Early ABS boundary sets lack a state field. Use the matching AEC poll before falling back to the address.
LOCATION_STATE = """coalesce(nullif(eb.state,''), (SELECT r.state FROM electorate_results r
    WHERE r.electorate=al.electorate AND r.poll_date=bs.effective_from LIMIT 1), nullif(al.state,''))"""
IN_DIVISION = f"al.electorate = ? COLLATE NOCASE AND {LOCATION_STATE} = ? COLLATE NOCASE"
AWARDS = {
    "grants": ("grant", "JOIN grant_awards a ON a.ga_id=al.award_id", "a.total_value",
               "a.recipient_name", "a.program", "a.approval_date"),
    "contracts": ("contract", "JOIN contracts a ON a.cn_id=al.award_id AND a.withdrawn = 0", "a.value",
                  "(SELECT group_concat(s.name, ' | ') FROM contract_suppliers s WHERE s.cn_id=a.cn_id)",
                  "coalesce(nullif(a.title,''), a.description)", "a.date_signed"),
}


def division_directory(con):
    return [dict(r) for r in con.execute("""
        WITH names AS (
            SELECT electorate AS name, state FROM electorate_results
            UNION ALL
            SELECT electorate, state FROM member_service WHERE chamber='HoR'
            UNION ALL
            SELECT electorate, state FROM electorate_boundaries WHERE state IS NOT NULL
        ), latest AS (
            SELECT set_id FROM electorate_boundary_sets ORDER BY effective_from DESC LIMIT 1
        )
        SELECT name, state, EXISTS (
            SELECT 1 FROM electorate_boundaries b JOIN latest USING(set_id)
            WHERE b.electorate=names.name COLLATE NOCASE AND (b.state=names.state OR b.state IS NULL)
        ) AS current
        FROM names WHERE name IS NOT NULL AND name <> '' AND state IS NOT NULL AND state <> ''
        GROUP BY name COLLATE NOCASE, state ORDER BY current DESC, name COLLATE NOCASE, state
    """)]


AWARD_SORTS = {"organisation": ("organisation COLLATE NOCASE", "asc"), "agency": ("a.agency", "asc"), "date": ("date", "desc"),
               "value": ("value", "desc")}


def award_order(sort=None, direction=None):
    """(key, dir, ORDER BY body) for an electorate award grid; whitelisted like the app's other grids."""
    key = sort if sort in AWARD_SORTS else "value"
    expr, first = AWARD_SORTS[key]
    d = direction if direction in ("asc", "desc") else first
    return key, d, f"{expr} {d.upper()} NULLS LAST"


def awards(con, name, state, category, page=None, sort=None, direction=None):
    kind, join, value, organisation, description, date = AWARDS[category]
    order = award_order(sort, direction)[2]
    args = (name, state, kind)
    pagination = ""
    if page is not None:
        pagination = " LIMIT ? OFFSET ?"
        args += (PAGE_SIZE, (page - 1) * PAGE_SIZE)
    grant_flags = ("(SELECT group_concat(flag) FROM grant_flags WHERE ga_id=a.ga_id "
                   "AND flag IN ('marginal_seat', 'near_election'))" if kind == "grant" else "NULL")
    marginal_detail = ("(SELECT detail FROM grant_flags WHERE ga_id=a.ga_id AND flag='marginal_seat')"
                       if kind == "grant" else "NULL")
    return [dict(r) for r in con.execute(f"""
        SELECT al.award_id AS id, {organisation} AS organisation, substr({description},1,200) AS description,
               a.agency, {value} AS value, {date} AS date, {grant_flags} AS flags, {marginal_detail} AS marginal_detail
        {LOCATION} {join}
        WHERE {IN_DIVISION} AND al.kind=?
        ORDER BY {order}, value DESC, al.award_id {pagination}
    """, args)]


def funding_summary(con, name, state):
    return dict(con.execute(f"""
        SELECT count(CASE WHEN g.ga_id IS NOT NULL THEN 1 END) AS grants, sum(g.total_value) AS grant_value,
               count(CASE WHEN c.cn_id IS NOT NULL THEN 1 END) AS contracts, sum(c.value) AS contract_value,
               count(CASE WHEN g.ga_id IS NOT NULL AND 2=(
                   SELECT count(*) FROM grant_flags f WHERE f.ga_id=g.ga_id AND f.flag IN ('marginal_seat', 'near_election')
               ) THEN 1 END) AS marginal_near
        {LOCATION}
        LEFT JOIN grant_awards g ON al.kind='grant' AND g.ga_id=al.award_id
        LEFT JOIN contracts c ON al.kind='contract' AND c.cn_id=al.award_id AND c.withdrawn = 0
        WHERE {IN_DIVISION}
    """, (name, state)).fetchone())


def election_history(con, name, state):
    polls = con.execute("""
        SELECT * FROM electorate_results WHERE electorate=? AND state=? ORDER BY poll_date
    """, (name, state))
    return list(reversed(list(result_history(polls))))


def boundary_sets(con):
    return [dict(r) for r in con.execute("""
        SELECT set_id, effective_from, effective_to, source_url FROM electorate_boundary_sets b
        WHERE EXISTS (SELECT 1 FROM electorate_boundaries e WHERE e.set_id=b.set_id)
        ORDER BY effective_from DESC
    """)]


def map_totals(con, set_id):
    return [dict(r) for r in con.execute("""
        WITH totals AS (
            SELECT al.electorate, count(*) AS grants, sum(g.total_value) AS value
            FROM award_location al JOIN grant_awards g ON g.ga_id=al.award_id
            WHERE al.boundary_set_id=? AND al.kind='grant' GROUP BY al.electorate COLLATE NOCASE
        )
        SELECT b.electorate, coalesce(nullif(b.state,''), (SELECT r.state FROM electorate_results r
                   WHERE r.electorate=b.electorate AND r.poll_date <= bs.effective_from
                   ORDER BY r.poll_date DESC LIMIT 1)) AS state,
               coalesce(t.grants,0) AS grants, coalesce(t.value,0) AS value
        FROM electorate_boundaries b JOIN electorate_boundary_sets bs USING(set_id)
        LEFT JOIN totals t ON t.electorate=b.electorate COLLATE NOCASE
        WHERE b.set_id=? ORDER BY b.electorate
    """, (set_id, set_id))]


def map_data(con, set_id):
    totals = {r["electorate"]: r for r in map_totals(con, set_id)}
    features = []
    for name, geometry in con.execute("SELECT electorate, geom_wkb FROM electorate_boundaries WHERE set_id=?", (set_id,)):
        # D3's spherical projection expects clockwise exteriors, with opposite winding for holes.
        shape = orient_polygons(from_wkb(geometry).simplify(0.001, preserve_topology=True), exterior_cw=True)
        features.append(dict(type="Feature", geometry=mapping(transform(shape, lambda points: points.round(5))),
                             properties=totals[name]))
    return dict(type="FeatureCollection", features=features)
