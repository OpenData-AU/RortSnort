"""Build a static version of the site into site/ (or --out).

- Summary pages are rendered by the FastAPI app itself (via TestClient) and written as index.html files.
- Detail pages for grants/contracts/entities are tiny client-side pages that load sharded JSON:
    data/g/<shard>.json  grants        (shard = last 3 digits of the GA number)
    data/c/<shard>.json  contracts     (shard = last 3 digits of the CN number)
    data/e/<shard>.json  entities      (shard = last 3 digits of the ABN)
    data/search.json     name → ABN index for the search page
- Links are rewritten so the output works on any static host (no server, no rewrite rules).
- Views that can't be pre-rendered (arbitrary filters, search, paging) are fetched client-side from the JSON API
  (`/api/*` on `rortsnort serve`) when the build is given --api-base; without it those filter forms are hidden.
- The output is checked against Cloudflare Pages' limits (20,000 files, 25 MiB per file).
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, unquote

from . import db

log = logging.getLogger(__name__)
HERE = Path(__file__).parent / "web"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", unquote(name).lower()).strip("-")


# 10,000 grant files, 1,000 contract and entity files: keeps the whole site under Cloudflare Pages' 20,000-file
# limit with room to grow. Keep in sync with DIGITS in static/detail.js.
SHARD_DIGITS = {"g": 4, "c": 3, "e": 3}
MAX_FILES = 20_000
MAX_FILE_BYTES = 25 * 1024 * 1024


def shard(ident: str, n: int = 3) -> str:
    digits = re.sub(r"\D", "", ident.split("-")[0])
    return (digits[-n:] if digits else "0").zfill(n)


# ------------------------------------------------------------------ link rewriting

LIST_PAGES = {"/grants", "/tenders", "/roi", "/donors", "/matches"}  # pages api.js can re-query


def rewrite_links(html: str, api: bool = False) -> str:
    def href(m):
        url = m.group(2)
        if url.startswith(("http", "#", "mailto:", "/static/", "/data/", "?", "//")) or not url:
            return m.group(0)
        url, hash_, frag = url.partition("#")
        path, _, query = url.partition("?")
        new = None
        if mm := re.fullmatch(r"/grants/(GA[\w-]+)", path):
            new = f"/g/#{mm.group(1)}"
        elif mm := re.fullmatch(r"/tenders/(CN[\w-]+)", path):
            new = f"/c/#{mm.group(1)}"
        elif mm := re.fullmatch(r"/entities/(\d+)", path):
            new = f"/e/#{mm.group(1)}"
        elif mm := re.fullmatch(r"/electorates/([^/]+)(?:/([A-Z]+))?", path):
            state = f"{mm.group(2).lower()}/" if mm.group(2) else ""
            new = f"/electorates/{slug(mm.group(1))}/{state}"
        elif path == "/" and (mm := re.fullmatch(r"parliament=(\d+)", query)):
            new = f"/p/{mm.group(1)}/"
        elif path == "/grants" and (mm := re.fullmatch(r"flag=(\w+)", query)):
            new = f"/unusual/{mm.group(1)}/"
        elif api and query and path in LIST_PAGES | {"/"}:
            new = ("/" if path == "/" else path + "/") + "?" + query
        elif path == "/" and (mm := re.search(r"parliament=(\d+)", query)):
            new = f"/p/{mm.group(1)}/"
        elif path == "/grants" and (mm := re.search(r"flag=(\w+)", query)):
            new = f"/unusual/{mm.group(1)}/"
        elif path in ("/grants.csv", "/roi.csv"):
            new = "/roi.csv" if path == "/roi.csv" else "/grants/"
        elif path == "/":
            new = "/"
        else:
            new = path.rstrip("/") + "/"
        if frag and "#" not in new:
            new += "#" + frag
        return f'{m.group(1)}="{new}"'
    return re.sub(r'(href)="([^"]*)"', href, html)


# ------------------------------------------------------------------ rendering pages through the app

def render_pages(out: Path, con: sqlite3.Connection, api_base: str = "") -> int:
    from fastapi.testclient import TestClient
    from .web import app as webapp
    from .web.electorates import division_directory
    webapp.tpl.env.globals["static"] = True
    webapp.tpl.env.globals["api_base"] = api_base
    api = bool(api_base)
    webapp.tpl.env.globals["admin"] = lambda: False
    client = TestClient(webapp.app)

    pages: dict[str, str] = {
        "/": "/", "/grants": "/grants/", "/tenders": "/tenders/", "/parliaments": "/parliaments/",
        "/matches?status=&min_score=0.3": "/matches/", "/donors?tier=&status=": "/donors/",
        "/roi": "/roi/", "/about": "/about/", "/unusual": "/unusual/",
        "/people": "/people/", "/people/parties": "/people/parties/", "/people/supporters": "/people/supporters/",
        "/people/candidates": "/people/candidates/",
        "/people/relationships": "/people/relationships/",
        "/electorates": "/electorates/", "/electorate-map": "/electorate-map/",
        "/leaderboard": "/leaderboard/", "/leaderboard/count": "/leaderboard/count/",
        "/leaderboard/largest": "/leaderboard/largest/",
    }
    from .link.flags import FLAGS
    for code in FLAGS:
        pages[f"/grants?flag={code}"] = f"/unusual/{code}/"
    for (pid,) in con.execute("SELECT pid FROM parliaments WHERE pid >= 38"):  # every parliament the Parliaments page lists
        pages[f"/?parliament={pid}"] = f"/p/{pid}/"
    for r in division_directory(con):
        name, state = r["name"], r["state"]
        pages[f"/electorates/{quote(name)}/{state}"] = f"/electorates/{slug(name)}/{state.lower()}/"
        pages.setdefault(f"/electorates/{quote(name)}", f"/electorates/{slug(name)}/")

    n = 0
    for src, dest in pages.items():
        r = client.get(src)
        if r.status_code != 200:
            log.warning("static: %s -> HTTP %s", src, r.status_code)
            continue
        path = out / dest.strip("/") / "index.html" if dest != "/" else out / "index.html"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rewrite_links(r.text, api))
        n += 1
        if n % 50 == 0:
            log.info("static: %d/%d pages rendered", n, len(pages))
    # Downloads
    r = client.get("/roi.csv")
    (out / "roi.csv").write_bytes(r.content)
    # Client-side detail + search pages share one shell template.
    for kind in ("g", "c", "e", "search"):
        r = client.get(f"/_static_shell/{kind}")
        (out / kind).mkdir(parents=True, exist_ok=True)
        (out / kind / "index.html").write_text(rewrite_links(r.text, api))
        n += 1
    r = client.get("/_static_shell/notfound")
    (out / "404.html").write_text(rewrite_links(r.text, api))
    webapp.tpl.env.globals["static"] = False
    webapp.tpl.env.globals["api_base"] = ""
    return n


def build_electorate_data(out: Path, con: sqlite3.Connection) -> None:
    from .web import electorates

    for boundary in electorates.boundary_sets(con):
        set_id = boundary["set_id"]
        path = out / "data" / "maps" / f"{set_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(electorates.map_data(con, set_id), separators=(",", ":")))
    for seat in electorates.division_directory(con):
        name, state = seat["name"], seat["state"]
        summary = electorates.funding_summary(con, name, state)
        for category in electorates.AWARDS:
            if summary[category] <= electorates.PAGE_SIZE:
                continue
            path = out / electorates.static_awards_path(name, state, category).lstrip("/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(electorates.awards(con, name, state, category), separators=(",", ":")))


# ------------------------------------------------------------------ JSON shards

def _write_shards(out: Path, kind: str, records: dict[str, dict]) -> int:
    by: dict[str, dict] = defaultdict(dict)
    for k, v in records.items():
        by[shard(k, SHARD_DIGITS[kind])][k] = v
    d = out / "data" / kind
    d.mkdir(parents=True, exist_ok=True)
    for s, recs in by.items():
        (d / f"{s}.json").write_text(json.dumps(recs, separators=(",", ":"), default=str))
    return len(records)


def _rows(con, sql, *a):
    return [dict(r) for r in con.execute(sql, a)]


def build_grants(out: Path, con: sqlite3.Connection) -> int:
    recs = {}
    for r in con.execute("""
        SELECT g.ga_id, g.agency, g.program, g.sub_program, g.category, g.go_id, g.selection_process, substr(g.purpose,1,600) purpose,
               g.approval_date, g.publish_date, g.start_date, g.end_date, g.value, g.variation_value, g.total_value,
               g.recipient_name, g.recipient_abn, g.recipient_suburb, g.recipient_postcode, g.recipient_state, g.activity_location,
               ac.basis_date, ac.basis_field, ac.period, p.name parliament, gv.prime_minister, gv.government_group,
               al.electorate, al.confidence, al.method, al.alternatives_json, am.member_name, am.party_name, am.alignment,
               go.title go_title
        FROM grant_awards g
        LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id
        LEFT JOIN parliaments p ON p.pid=ac.parliament_pid LEFT JOIN governments gv ON gv.id=ac.government_id
        LEFT JOIN award_location al ON al.kind='grant' AND al.award_id=g.ga_id
        LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=g.ga_id
        LEFT JOIN grant_opportunities go ON go.go_id=g.go_id"""):
        d = {k: v for k, v in dict(r).items() if v not in (None, "")}
        recs[d.pop("ga_id")] = d
    versions = defaultdict(list)
    for r in con.execute("SELECT ga_id, ga_version_id, publish_date, value, reason FROM grant_award_versions ORDER BY publish_date"):
        versions[r[0]].append([r[1], r[2], r[3], r[4]])
    for k, v in versions.items():
        if k in recs:
            recs[k]["versions"] = v
    from .link.flags import FLAGS
    for ga, flag, detail in con.execute("SELECT ga_id, flag, detail FROM grant_flags"):
        if ga in recs:
            recs[ga].setdefault("flags", []).append([FLAGS.get(flag, (flag,))[0], detail])
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='entity_lobbying'").fetchone():
        roles = defaultdict(set)
        for abn, role in con.execute("SELECT DISTINCT abn, role FROM entity_lobbying"):
            roles[abn].add(role)
        for rec in recs.values():
            if rec.get("recipient_abn") in roles:
                rec["lobbying"] = ",".join(sorted(roles[rec["recipient_abn"]]))
    for r in con.execute("SELECT award_id, person_name, person_role, match_type, score, review_status FROM name_matches WHERE kind='grant'"):
        if r[0] in recs:
            recs[r[0]].setdefault("matches", []).append(list(r)[1:])
    return _write_shards(out, "g", recs)


def build_contracts(out: Path, con: sqlite3.Connection) -> int:
    recs = {}
    for r in con.execute("""
        SELECT c.cn_id, c.agency, c.title, c.description, c.unspsc, c.procurement_method, c.value, c.date_signed, c.publish_date,
               c.start_date, c.end_date, c.status, c.value_note, c.withdrawn, ac.period, p.name parliament, gv.prime_minister,
               am.electorate, am.member_name, am.alignment
        FROM contracts c LEFT JOIN award_context ac ON ac.kind='contract' AND ac.award_id=c.cn_id
        LEFT JOIN parliaments p ON p.pid=ac.parliament_pid LEFT JOIN governments gv ON gv.id=ac.government_id
        LEFT JOIN award_member am ON am.kind='contract' AND am.award_id=c.cn_id"""):
        d = {k: v for k, v in dict(r).items() if v not in (None, "")}
        recs[d.pop("cn_id")] = d
    for r in con.execute("SELECT cn_id, name, abn, locality, region, postcode FROM contract_suppliers"):
        if r[0] in recs:
            recs[r[0]].setdefault("suppliers", []).append([r[1], r[2], ", ".join(x for x in r[3:] if x)])
    return _write_shards(out, "c", recs)


def build_entities(out: Path, con: sqlite3.Connection) -> tuple[int, list]:
    ents: dict[str, dict] = defaultdict(dict)
    for r in con.execute("""SELECT g.recipient_abn, g.ga_id, max(g.recipient_name), g.total_value, ac.basis_date, g.agency, am.electorate, am.alignment
                            FROM grant_awards g LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id
                            LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=g.ga_id
                            WHERE g.recipient_abn IS NOT NULL GROUP BY g.ga_id"""):
        e = ents[r[0]]
        e.setdefault("names", set()).add(r[2])
        e.setdefault("grants", []).append([r[1], r[3], r[4], r[5], r[6], r[7]])
    for r in con.execute("""SELECT s.abn, s.cn_id, s.name, c.value, c.date_signed, c.agency FROM contract_suppliers s
                            JOIN contracts c USING(cn_id) WHERE s.abn IS NOT NULL AND c.withdrawn = 0"""):
        e = ents[r[0]]
        e.setdefault("names", set()).add(r[2])
        e.setdefault("contracts", []).append([r[1], r[3], r[4], r[5]])
    # Organisations with hand-collected officers get a page even without grants or contracts.
    officer_cols = ("person_name", "role", "body", "appointed", "former_mp", "former_mp_detail", "aec_donor", "aec_donor_detail",
                    "source_url", "notes", "candidate", "candidate_detail")
    by_acn = {}
    for r in con.execute("SELECT o.*, CASE WHEN m.name IS NOT NULL AND o.former_mp='name_match_only' THEN 'namesake' "
                         "ELSE m.confidence END candidate, m.detail candidate_detail FROM company_officers o "
                         "LEFT JOIN candidate_name_matches m ON m.name=o.person_name ORDER BY CASE body WHEN 'board' THEN 0 ELSE 1 END, person_name"):
        if r["abn"]:
            ents[r["abn"]].setdefault("names", set()).add(r["company"])
            ents[r["abn"]].setdefault("officers", []).append([r[c] or "" for c in officer_cols])
        elif r["acn"]:
            by_acn.setdefault(r["acn"], []).append([r[c] or "" for c in officer_cols])
    for r in con.execute("SELECT * FROM abr_entities"):
        if r["abn"] in ents:
            ents[r["abn"]]["abr"] = {k: r[k] for k in ("status", "status_from", "entity_type", "name", "state", "postcode", "acn",
                                                        "gst_from", "dgr_from") if r[k]}
    for r in con.execute("SELECT abn, name_type, name FROM abr_names"):
        if r[0] in ents:
            ents[r[0]].setdefault("other_names", []).append([r[1], r[2]])
    for r in con.execute("SELECT a.*, e.abn eabn FROM asic_companies a LEFT JOIN abr_entities e ON e.acn=a.acn"):
        abn = r["eabn"] or r["abn"]
        if abn in ents:
            ents[abn]["asic"] = {k: r[k] for k in ("acn", "name", "company_type", "company_class", "status", "registered",
                                                   "deregistered", "previous_names") if r[k]}
    for abn, e in ents.items():  # officers loaded without an ABN, found via the entity's ACN
        if not e.get("officers") and e.get("abr", {}).get("acn") in by_acn:
            e["officers"] = by_acn[e["abr"]["acn"]]
    for r in con.execute("""SELECT dm.abn, dm.aec_name, dm.tier, dm.matched_on, dm.review_status FROM donor_matches dm WHERE dm.abn IS NOT NULL"""):
        if r[0] in ents:
            ents[r[0]].setdefault("donor_matches", []).append(list(r)[1:])
    donations = defaultdict(list)
    for r in con.execute("""SELECT r.received_from, r.fy, r.recipient_name, p.coalition_group, r.receipt_type, r.value
                            FROM aec_receipts r LEFT JOIN parties p ON p.party_id=r.recipient_party_id
                            WHERE r.received_from IN (SELECT aec_name FROM donor_matches WHERE abn IS NOT NULL)"""):
        donations[r[0]].append(list(r)[1:])
    for abn, e in ents.items():
        rows = [d for name, *_ in e.get("donor_matches", []) for d in donations.get(name, [])]
        if rows:
            rows.sort(key=lambda x: x[0], reverse=True)
            # all actual donations (needed for totals/ROI) + up to 100 other receipts for context
            e["donations"] = [d for d in rows if (d[3] or "").startswith("Donation")] + \
                             [d for d in rows if not (d[3] or "").startswith("Donation")][:100]
    _add_state_donations(con, ents)
    _add_lobbying(con, ents)
    for r in con.execute("SELECT abn, award_id, kind, person_name, person_role, match_type, score, review_status FROM name_matches WHERE abn IS NOT NULL"):
        if r[0] in ents:
            ents[r[0]].setdefault("name_matches", []).append(list(r)[1:])
    search = []
    for abn, e in ents.items():
        e["names"] = sorted(n for n in e["names"] if n)
        gv = sum((g[1] or 0) for g in e.get("grants", []))
        cv = sum((c[1] or 0) for c in e.get("contracts", []))
        e["totals"] = [len(e.get("grants", [])), gv, len(e.get("contracts", [])), cv]
        display = e.get("abr", {}).get("name") or (e["names"][0] if e["names"] else abn)
        search.append([display, abn, round(gv), round(cv), 1 if e.get("donations") else 0])
    n = _write_shards(out, "e", ents)
    search.sort(key=lambda x: -(x[2] + x[3]))
    (out / "data" / "search.json").write_text(json.dumps(search, separators=(",", ":")))
    return n, search


def _add_state_donations(con: sqlite3.Connection, ents: dict) -> None:
    """state_donor_matches: [donor name, tier, matched on, status]; state_donations: [jurisdiction, level, direction,
    date, period, donor, recipient, party group, type, amount, source url] (newest first, at most 300)."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='state_donor_matches'").fetchone():
        return
    by_donor = defaultdict(list)
    for r in con.execute("""SELECT d.donor_name, d.jurisdiction, d.level, d.direction, COALESCE(d.date_made, d.date_received) date, d.period,
                                   d.recipient_name, p.coalition_group, COALESCE(d.gift_type, d.disclosure_type), d.amount, d.source_url
                            FROM state_donations d LEFT JOIN parties p ON p.party_id=d.recipient_party_id
                            WHERE d.donor_name IN (SELECT donor_name FROM state_donor_matches WHERE abn IS NOT NULL)"""):
        by_donor[r[0]].append([r[1], r[2], r[3], r[4], r[5], r[0], *list(r)[6:]])
    for r in con.execute("SELECT abn, donor_name, tier, matched_on, review_status FROM state_donor_matches WHERE abn IS NOT NULL"):
        if r[0] in ents:
            ents[r[0]].setdefault("state_donor_matches", []).append(list(r)[1:])
    for e in ents.values():
        names = {m[0] for m in e.get("state_donor_matches", [])}
        rows = [d for n in names for d in by_donor.get(n, [])]
        if rows:
            rows.sort(key=lambda d: (d[3] or d[4] or "", d[9] or 0), reverse=True)
            e["state_donations"] = rows[:300]


HEADERS = """/data/*
  Cache-Control: public, max-age=3600
  Access-Control-Allow-Origin: *
/static/*
  Cache-Control: public, max-age=3600
/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
"""


def _add_lobbying(con: sqlite3.Connection, ents: dict) -> None:
    """lobbying: {firm: [name, since, until, lobbyists, clients] | absent, clients_of: [[firm, client name, matched on,
    since, until, lobbyists]]}; lobbyists: [name, position, former_rep, previous_position, cessation, listed, ended];
    clients: [name, abn, listed, ended]."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='entity_lobbying'").fetchone():
        return
    people = defaultdict(list)
    for r in con.execute("""SELECT org_id, name, position, former_rep, previous_position, cessation_date, published_on, ended_on
                            FROM lobby_lobbyists ORDER BY ended_on IS NOT NULL, former_rep DESC, name"""):
        people[r[0]].append(list(r)[1:])
    clients = defaultdict(list)
    for r in con.execute("SELECT org_id, name, abn, published_on, ended_on FROM lobby_clients ORDER BY ended_on IS NOT NULL, name"):
        clients[r[0]].append(list(r)[1:])
    for r in con.execute("SELECT * FROM entity_lobbying ORDER BY role, COALESCE(until,'9999') DESC, since DESC"):
        if r["abn"] not in ents:
            continue
        lob = ents[r["abn"]].setdefault("lobbying", {})
        if r["role"] == "lobbying_firm":
            lob.setdefault("firm", [r["firm_name"], r["since"], r["until"], people[r["org_id"]], clients[r["org_id"]]])
        else:
            lob.setdefault("clients_of", []).append([r["firm_name"], r["client_name"], r["matched_on"], r["since"], r["until"],
                                                     people[r["org_id"]]])


def cloudflare_files(out: Path) -> None:
    """Cloudflare Pages extras: cache headers for the (immutable per build) data shards and assets."""
    (out / "_headers").write_text(HEADERS)


def check_limits(out: Path) -> dict:
    files = [p for p in out.rglob("*") if p.is_file()]
    too_big = [str(p.relative_to(out)) for p in files if p.stat().st_size > MAX_FILE_BYTES]
    if len(files) > MAX_FILES:
        log.warning("static: %d files is over Cloudflare Pages' %d-file limit", len(files), MAX_FILES)
    for p in too_big:
        log.warning("static: %s is over Cloudflare Pages' 25 MiB per-file limit", p)
    return {"files": len(files), "over_file_limit": len(files) > MAX_FILES, "files_over_25mib": too_big}


def build(out: Path, clean: bool = True, api_base: str = "") -> dict:
    con = db.connect()
    if clean and out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "static", out / "static", dirs_exist_ok=True)
    stats = {}
    log.info("static: rendering pages…")
    stats["pages"] = render_pages(out, con, api_base.rstrip("/"))
    build_electorate_data(out, con)
    log.info("static: %d pages; writing grant shards…", stats["pages"])
    stats["grants"] = build_grants(out, con)
    log.info("static: %d grants; writing contract shards…", stats["grants"])
    stats["contracts"] = build_contracts(out, con)
    log.info("static: %d contracts; writing entity shards…", stats["contracts"])
    stats["entities"], _ = build_entities(out, con)
    cloudflare_files(out)
    stats.update(check_limits(out))
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    stats["size_mb"] = round(size / 1e6, 1)
    log.info("static: done %s", stats)
    return stats
