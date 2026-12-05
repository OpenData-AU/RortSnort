"""Derive per-award political context: parliament/caretaker period, government of the day, electorate of the
recipient (grants) or supplier (contracts), the local member at that date, their party and alignment."""
from __future__ import annotations

import bisect
import json
import logging
import re
import sqlite3
from dataclasses import dataclass

from ..db import transaction
from ..parties import party_group
from ..sources.boundaries import load_set, norm_place
from ..sources.grants_parse import delivery_location

log = logging.getLogger(__name__)


# ------------------------------------------------------------------ parliaments / governments

@dataclass
class Parl:
    pid: int
    election: str
    dissolution: str | None
    end: str | None


class Timeline:
    def __init__(self, con: sqlite3.Connection):
        self.parls = [Parl(r["pid"], r["election_date"], r["dissolution_date"], r["end_date"])
                      for r in con.execute("SELECT * FROM parliaments WHERE election_date IS NOT NULL ORDER BY election_date")]
        self._starts = [p.election for p in self.parls]
        self.govs = [dict(r) for r in con.execute("SELECT * FROM governments ORDER BY start_date")]
        self._gstarts = [g["start_date"] for g in self.govs]

    def parliament(self, d: str) -> tuple[int | None, str]:
        """The parliament elected at the most recent general election on/before d. A date after that
        parliament's dissolution (but before the next election) is in the caretaker period."""
        i = bisect.bisect_right(self._starts, d) - 1
        if i < 0:
            return None, "unknown"
        p = self.parls[i]
        if p.dissolution and d > p.dissolution:
            return p.pid, "caretaker"
        return p.pid, "sitting"

    def government(self, d: str) -> dict | None:
        i = bisect.bisect_right(self._gstarts, d) - 1
        if i < 0:
            return None
        return self.govs[i]


def alignment(group: str | None, gov: dict | None) -> str:
    if not group or group == "UNKNOWN" or not gov:
        return "unknown"
    if group == gov["government_group"]:
        return "government"
    if group == gov["opposition_group"]:
        return "opposition"
    return "crossbench"


# ------------------------------------------------------------------ members

class Members:
    def __init__(self, con: sqlite3.Connection):
        self.by_elec: dict[str, list[sqlite3.Row]] = {}
        for r in con.execute(
                "SELECT ms.*, p.display_name FROM member_service ms JOIN people p USING(phid) WHERE chamber='HoR' ORDER BY start_date"):
            self.by_elec.setdefault(r["electorate"].upper(), []).append(r)
        self.parties: dict[str, list[sqlite3.Row]] = {}
        for r in con.execute("SELECT * FROM party_membership ORDER BY COALESCE(start_date,'0000')"):
            self.parties.setdefault(r["phid"], []).append(r)

    def member(self, electorate: str, d: str) -> sqlite3.Row | None:
        for r in reversed(self.by_elec.get(electorate.upper(), [])):
            if r["start_date"] <= d and (r["end_date"] is None or d < r["end_date"]):
                return r
        return None

    def party(self, phid: str, d: str) -> str | None:
        rows = self.parties.get(phid, [])
        for r in rows:
            if (r["start_date"] or "0000") <= d and (r["end_date"] is None or d < r["end_date"]):
                return r["party_name"]
        return rows[-1]["party_name"] if len(rows) == 1 else None


# ------------------------------------------------------------------ electorate assignment

class Locator:
    def __init__(self, con: sqlite3.Connection):
        self.sets = [dict(r) for r in con.execute("SELECT * FROM electorate_boundary_sets ORDER BY effective_from")]
        self._starts = [s["effective_from"] for s in self.sets]
        self.shares: dict[tuple, list[tuple[str, float]]] = {}
        for r in con.execute("SELECT set_id, kind, name, state, electorate, share FROM place_electorates"):
            self.shares.setdefault((r[0], r[1], r[2], r[3]), []).append((r[4], r[5]))
        self.suburb_states: dict[str, set[str]] = {}
        for (n, st) in con.execute("SELECT name, state FROM places WHERE kind='suburb'"):
            self.suburb_states.setdefault(n, set()).add(st)
        self.sub_pc: dict[tuple[str, str], str] = {}

    def boundary_set(self, d: str) -> tuple[str | None, bool]:
        """Set in force on date d; second value False when d predates all sets (earliest used as approximation)."""
        if not self.sets:
            return None, False
        i = bisect.bisect_right(self._starts, d) - 1
        if i < 0:
            return self.sets[0]["set_id"], False
        return self.sets[i]["set_id"], True

    def locate(self, d: str, suburb: str | None, postcode: str | None, state: str | None) -> dict | None:
        set_id, exact = self.boundary_set(d)
        if not set_id:
            return None
        sub = norm_place(suburb) if suburb else None
        st = (state or "").upper() or None
        cand: list[tuple[str, float]] | None = None
        method = None
        if sub:
            states = self.suburb_states.get(sub, set())
            if st and st in states:
                cand, method = self.shares.get((set_id, "suburb", sub, st)), "suburb_state"
            elif len(states) == 1:
                cand, method = self.shares.get((set_id, "suburb", sub, next(iter(states)))), "suburb"
            if cand and postcode:
                # Suburb names repeat across states; if the postcode disagrees entirely, prefer the postcode.
                pc = self.shares.get((set_id, "postcode", postcode, ""))
                if pc and not ({e for e, _ in cand} & {e for e, _ in pc}):
                    cand, method = pc, "postcode_conflict"
                elif pc:
                    method = "suburb_postcode"
        if not cand and postcode:
            cand, method = self.shares.get((set_id, "postcode", postcode, "")), "postcode"
        if not cand:
            return None
        cand = sorted(cand, key=lambda x: -x[1])
        best, share = cand[0]
        conf = share * (1.0 if exact else 0.6)
        return {"boundary_set_id": set_id, "electorate": best, "method": method, "confidence": round(conf, 3),
                "alternatives_json": json.dumps(cand[1:6]) if len(cand) > 1 else None}


def locate_grant(loc: Locator, d: str, g: dict) -> dict | None:
    """Place a grant where it is delivered ("Grant Delivery Location"), falling back to the recipient's address
    when no delivery postcode is published. Delivery locations are postcode + state only, so when the delivery
    postcode is the recipient's own, the recipient's suburb is used too for a more precise match."""
    dl = delivery_location(g.get("delivery_postcode"), g.get("delivery_state"), g.get("activity_location"))
    dpc, dst = dl["delivery_postcode"], dl["delivery_state"]
    rsub, rpc, rst = g.get("recipient_suburb"), g.get("recipient_postcode"), (g.get("recipient_state") or "").upper() or None
    recipient = ", ".join(x for x in [rsub, rst, rpc] if x)
    if dpc and dpc != rpc:
        hit = loc.locate(d, None, dpc, dst)
        if hit:
            return {**hit, "method": "delivery_postcode", "state": dst or rst,
                    "address_used": "Delivery: " + " ".join(x for x in [dst, dpc] if x)}
    elif dpc:
        hit = loc.locate(d, rsub, rpc, rst)
        if hit:
            return {**hit, "state": rst, "address_used": f"Delivery and recipient: {recipient}"}
    # No usable delivery postcode. If the grant is delivered in another state, the recipient's address says
    # nothing about which electorate benefits, so leave it unplaced.
    if dst and rst and dst != rst:
        return None
    hit = loc.locate(d, rsub, rpc, rst)
    if hit:
        return {**hit, "method": "recipient_" + hit["method"], "state": rst, "address_used": f"Recipient: {recipient}"}
    return None


# ------------------------------------------------------------------ driver

def _basis(row: dict, fields: list[str]) -> tuple[str | None, str | None]:
    for f in fields:
        if row.get(f):
            return row[f], f
    return None, None


def link_all(con: sqlite3.Connection) -> dict:
    tl, mem, loc = Timeline(con), Members(con), Locator(con)
    log.info("context: %d boundary sets, %d place→electorate shares loaded", len(loc.sets), sum(map(len, loc.shares.values())))
    if not loc.sets:
        log.warning("no electoral boundaries loaded: run `rortsnort sync-boundaries` or no grant can be placed")
    stats = {"grant": 0, "contract": 0, "located": 0, "member": 0}

    def ctx_rows(kind, rid, d, field):
        pid, period = tl.parliament(d) if d else (None, "unknown")
        gov = tl.government(d) if d else None
        return (kind, rid, d, field, pid, period, gov["id"] if gov else None), gov

    def member_row(kind, rid, d, gov, located):
        if not located or not d:
            return None
        m = mem.member(located["electorate"], d)
        if not m:
            return (kind, rid, located["electorate"], None, None, None, None, "vacant")
        party = mem.party(m["phid"], d)
        grp = party_group(party)
        return (kind, rid, located["electorate"], m["phid"], m["display_name"], party, grp, alignment(grp, gov))

    with transaction(con):
        for t in ("award_context", "award_location", "award_member"):
            con.execute(f"DELETE FROM {t}")

        grants = con.execute("SELECT ga_id, approval_date, start_date, publish_date, recipient_suburb, recipient_postcode, "
                             "recipient_state, activity_location, delivery_postcode, delivery_state FROM grant_awards").fetchall()
        for g in grants:
            g = dict(g)
            d, field = _basis(g, ["approval_date", "start_date", "publish_date"])
            ctx, gov = ctx_rows("grant", g["ga_id"], d, field)
            con.execute("INSERT INTO award_context VALUES(?,?,?,?,?,?,?)", ctx)
            stats["grant"] += 1
            if stats["grant"] % 50000 == 0:
                log.info("context: %d/%d grants linked (%d placed in an electorate)", stats["grant"], len(grants), stats["located"])
            located = locate_grant(loc, d, g) if d else None
            if located:
                con.execute("INSERT INTO award_location(kind,award_id,boundary_set_id,electorate,state,method,confidence,alternatives_json,address_used) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", ("grant", g["ga_id"], located["boundary_set_id"], located["electorate"],
                                                          located["state"], located["method"], located["confidence"],
                                                          located["alternatives_json"], located["address_used"]))
                stats["located"] += 1
            mr = member_row("grant", g["ga_id"], d, gov, located)
            if mr:
                con.execute("INSERT INTO award_member VALUES(?,?,?,?,?,?,?,?)", mr)
                stats["member"] += mr[3] is not None

        contracts = con.execute(
            "SELECT c.cn_id, c.date_signed, c.start_date, c.publish_date, s.locality, s.postcode, s.region "
            "FROM contracts c LEFT JOIN contract_suppliers s ON s.cn_id=c.cn_id AND s.rowid=(SELECT min(rowid) FROM contract_suppliers WHERE cn_id=c.cn_id)").fetchall()
        for c in contracts:
            c = dict(c)
            d, field = _basis(c, ["date_signed", "start_date", "publish_date"])
            ctx, gov = ctx_rows("contract", c["cn_id"], d, field)
            con.execute("INSERT INTO award_context VALUES(?,?,?,?,?,?,?)", ctx)
            stats["contract"] += 1
            if stats["contract"] % 50000 == 0:
                log.info("context: %d/%d contracts linked", stats["contract"], len(contracts))
            located = loc.locate(d, c["locality"], c["postcode"], c["region"]) if d else None
            if located:
                con.execute("INSERT INTO award_location(kind,award_id,boundary_set_id,electorate,state,method,confidence,alternatives_json,address_used) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", ("contract", c["cn_id"], located["boundary_set_id"], located["electorate"], c["region"],
                                                          located["method"], located["confidence"], located["alternatives_json"],
                                                          ", ".join(x for x in [c["locality"], c["region"], c["postcode"]] if x)))
            mr = member_row("contract", c["cn_id"], d, gov, located)
            if mr:
                con.execute("INSERT INTO award_member VALUES(?,?,?,?,?,?,?,?)", mr)
    log.info("context: %s", stats)
    return stats
