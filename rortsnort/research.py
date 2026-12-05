"""Worklists for hand research (directors aren't in any free dataset).

Writes data/research/:
  director_worklist_grants.csv  - top N grant recipients by total grant value (by ABN)
  director_worklist_contracts.csv - top N suppliers by total non-cancelled contract value (by ABN)
  director_worklist_donors.csv  - top N political donors by disclosed donations (by normalised name)
  company_officers_template.csv - worksheet for researching additions to the curated JSON Lines data
Each row says how many officers are already recorded, so finished entities are easy to skip.
"""
from __future__ import annotations

import csv
import logging
import sqlite3
from pathlib import Path

from .db import DATA_DIR

log = logging.getLogger(__name__)
OUT = DATA_DIR / "research"
SEED_COLUMNS = ["company", "abn", "acn", "person_name", "role", "body", "appointed", "ceased", "source_url", "notes",
                "former_mp", "former_mp_detail", "aec_donor", "aec_donor_detail"]


def _links(abn: str | None, acn: str | None, name: str) -> dict:
    from urllib.parse import quote
    return {
        "abn_lookup": f"https://abr.business.gov.au/ABN/View?abn={abn}" if abn else "",
        "asic_search": "https://connectonline.asic.gov.au/RegistrySearch/faces/landing/SearchRegisters.jspx" + (f"?acn={acn}" if acn else ""),
        "acnc_search": f"https://www.acnc.gov.au/charity/charities?search={quote(name)}",
    }


def top_grant_recipients(con: sqlite3.Connection, n: int = 50) -> list[dict]:
    rows = con.execute("""
        SELECT g.recipient_abn abn, max(g.recipient_name) recipient_name, count(*) grants, sum(g.total_value) total_value,
               group_concat(DISTINCT g.agency) agencies, e.name abr_name, e.entity_type, e.acn,
               (SELECT count(*) FROM company_officers o
                WHERE o.body = 'board' AND (o.abn = g.recipient_abn OR o.acn = nullif(e.acn, ''))) officers_recorded,
               (SELECT sum(r.value) FROM donor_matches dm JOIN aec_receipts r ON r.received_from = dm.aec_name
                 WHERE dm.abn = g.recipient_abn AND dm.tier IN ('high','medium') AND r.receipt_type LIKE 'Donation%') donations_matched
        FROM grant_awards g LEFT JOIN abr_entities e ON e.abn = g.recipient_abn
        WHERE length(g.recipient_abn) = 11 AND g.recipient_abn NOT GLOB '*[^0-9]*'
        GROUP BY g.recipient_abn ORDER BY total_value DESC, g.recipient_abn LIMIT ?""", (n,)).fetchall()
    out = []
    for i, r in enumerate(rows, 1):
        d = dict(r)
        d["rank"] = i
        d["agencies"] = (d["agencies"] or "")[:200]
        d.update(_links(d["abn"], d["acn"], d["abr_name"] or d["recipient_name"]))
        out.append(d)
    return out


def top_contract_recipients(con: sqlite3.Connection, n: int = 25) -> list[dict]:
    rows = con.execute("""
        WITH notices AS (
            SELECT DISTINCT cn_id, abn
            FROM contract_suppliers
            WHERE length(abn) = 11 AND abn NOT GLOB '*[^0-9]*'
        ), ranked AS (
            SELECT abn, count(*) contracts, round(sum(value), 2) total_value
            FROM notices JOIN contracts USING (cn_id)
            WHERE withdrawn = 0 AND value IS NOT NULL
            GROUP BY abn ORDER BY total_value DESC, abn LIMIT ?
        )
        SELECT r.*, coalesce(e.name, (
                   SELECT s.name FROM contract_suppliers s WHERE s.abn = r.abn
                   GROUP BY s.name ORDER BY count(*) DESC, s.name LIMIT 1
               )) recipient_name, e.entity_type, coalesce(nullif(e.acn, ''), a.acn) acn,
               (SELECT count(*) FROM company_officers o
                WHERE o.body = 'board' AND (o.abn = r.abn OR o.acn = coalesce(nullif(e.acn, ''), a.acn))) officers_recorded
        FROM ranked r
        LEFT JOIN abr_entities e ON e.abn = r.abn
        LEFT JOIN asic_companies a ON a.acn = substr(r.abn, 3) AND a.abn = r.abn
        ORDER BY r.total_value DESC, r.abn
    """, (n,)).fetchall()
    return [dict(rank=rank, **row, **_links(row["abn"], row["acn"], row["recipient_name"] or ""))
            for rank, row in enumerate(rows, 1)]


def top_donors(con: sqlite3.Connection, n: int = 50) -> list[dict]:
    rows = con.execute(f"""
        SELECT an.norm_name, max(r.received_from) example_name, count(DISTINCT r.received_from) name_variants,
               sum(r.value) donated, min(r.fy) first_fy, max(r.fy) last_fy,
               group_concat(DISTINCT COALESCE(p.coalition_group, r.recipient_name)) recipients
        FROM aec_receipts r JOIN aec_names an ON an.raw_name = r.received_from
        LEFT JOIN parties p ON p.party_id = r.recipient_party_id
        WHERE r.receipt_type LIKE 'Donation%'
        GROUP BY an.norm_name ORDER BY donated DESC LIMIT {int(n)}""").fetchall()
    out = []
    for i, r in enumerate(rows, 1):
        d = dict(r)
        m = con.execute("""SELECT dm.abn, dm.entity_name, dm.tier, e.acn, e.entity_type FROM donor_matches dm
                           JOIN aec_names an ON an.raw_name = dm.aec_name LEFT JOIN abr_entities e ON e.abn = dm.abn
                           WHERE an.norm_name = ? AND dm.tier IN ('high','medium') ORDER BY dm.score DESC LIMIT 1""",
                        (d["norm_name"],)).fetchone()
        d.update({"rank": i, "matched_abn": m["abn"] if m else "", "matched_entity": m["entity_name"] if m else "",
                  "match_tier": m["tier"] if m else "", "acn": (m["acn"] if m else "") or "",
                  "entity_type": (m["entity_type"] if m else "") or ""})
        g = con.execute("SELECT count(*), sum(total_value) FROM grant_awards WHERE recipient_abn = ?", (d["matched_abn"] or "-",)).fetchone()
        c = con.execute("SELECT count(*), sum(c.value) FROM contract_suppliers s JOIN contracts c USING(cn_id) WHERE s.abn = ? AND c.withdrawn = 0",
                        (d["matched_abn"] or "-",)).fetchone()
        d.update({"grants": g[0], "grant_value": g[1], "contracts": c[0], "contract_value": c[1],
                  "officers_recorded": con.execute("SELECT count(*) FROM company_officers WHERE acn = ?", (d["acn"] or "-",)).fetchone()[0],
                  "recipients": (d["recipients"] or "")[:200]})
        d.update(_links(d["matched_abn"], d["acn"], d["example_name"]))
        out.append(d)
    return out


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        if not rows:
            return
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def write_worklists(con: sqlite3.Connection, n: int = 50) -> dict:
    grants = top_grant_recipients(con, n)
    contracts = top_contract_recipients(con, n)
    donors = top_donors(con, n)
    _write(OUT / "director_worklist_grants.csv", grants)
    _write(OUT / "director_worklist_contracts.csv", contracts)
    _write(OUT / "director_worklist_donors.csv", donors)
    # Template rows: one blank officer line per company not yet researched, in the seed's column format.
    seen, tmpl = set(), []
    for kind, recipients in (("grant", grants), ("contract", contracts)):
        for r in recipients:
            key = r["abn"]
            if key in seen or r["officers_recorded"] or (r["entity_type"] or "").lower().startswith("individual"):
                continue
            seen.add(key)
            tmpl.append({c: "" for c in SEED_COLUMNS} | {
                "company": r.get("abr_name") or r["recipient_name"], "abn": key, "acn": r["acn"] or "",
                "notes": f"{kind} recipient rank {r['rank']}",
            })
    for r in donors:
        key = r["matched_abn"] or r["norm_name"]
        if key in seen or r["officers_recorded"]:
            continue
        seen.add(key)
        tmpl.append({c: "" for c in SEED_COLUMNS} | {"company": r["matched_entity"] or r["example_name"], "abn": r["matched_abn"],
                                                     "acn": r["acn"], "notes": f"donor rank {r['rank']}"})
    _write(OUT / "company_officers_template.csv", tmpl)
    log.info("worklists: %d grant recipients, %d contract recipients, %d donors, %d companies still to research",
             len(grants), len(contracts), len(donors), len(tmpl))
    return {"grant_recipients": len(grants), "contract_recipients": len(contracts), "donors": len(donors),
            "to_research": len(tmpl), "dir": str(OUT)}
