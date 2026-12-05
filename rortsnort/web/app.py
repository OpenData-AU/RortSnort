"""Read-only website over the RortSnort database (FastAPI + Jinja, charts via Observable Plot)."""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import db, people
from ..link.context import Members, Timeline, alignment
from ..parties import party_group
from . import electorates as divisions
from . import concentration, leaderboard

HERE = Path(__file__).parent
app = FastAPI(title="RortSnort")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
# The static build (e.g. on Cloudflare Pages) calls /api/* from another origin. Comma-separated origins, or "*".
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in os.environ.get("RORTSNORT_CORS", "*").split(",")],
                   allow_methods=["GET"], allow_headers=[])
tpl = Jinja2Templates(directory=HERE / "templates")
ADMIN = lambda: os.environ.get("RORTSNORT_ADMIN") == "1"


def money(v):
    if v is None:
        return "–"
    v = float(v)
    for div, suf in ((1e9, "b"), (1e6, "m"), (1e3, "k")):
        if abs(v) >= div:
            return f"${v / div:,.1f}{suf}"
    return f"${v:,.0f}"


tpl.env.filters["money"] = money
tpl.env.filters["total"] = lambda rows, attr: sum((r.get(attr) or 0) for r in rows)
from jinja2 import pass_context
from markupsafe import Markup, escape


def _tojson_script(v):
    """JSON for embedding inside <script>: not HTML-escaped, but '<', '>', '&' escaped as unicode so data
    can never close the script tag."""
    s = json.dumps(v, default=str).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return Markup(s)


tpl.env.filters["tojson_safe"] = _tojson_script
tpl.env.globals["admin"] = ADMIN
tpl.env.globals["static"] = False
tpl.env.globals["api_base"] = ""  # static build only: origin serving /api/* for filtered views


def _flag_label(code):
    from ..link.flags import FLAGS
    return FLAGS.get(code, (code, ""))[0]


tpl.env.filters["flag_label"] = _flag_label


def source_url(ident: str | None) -> str:
    """Official search link for a GA/GO (GrantConnect) or CN (AusTender) id."""
    from urllib.parse import quote
    i = (ident or "").strip()
    if i.upper().startswith("CN"):
        return f"https://www.tenders.gov.au/Search/KeywordSearch?keyword={quote(i)}"
    return f"https://www.grants.gov.au/Search/KeywordSearch?keyword={quote(i)}"


tpl.env.filters["source_url"] = source_url


def pm_name(pm: str | None) -> str:
    """'TURNBULL, the Hon. Malcolm Bligh, AC' -> 'Turnbull'."""
    import re as _re
    sur = (pm or "").split(",")[0].strip().lower()
    return _re.sub(r"(^|[\s'-])(\w)", lambda m: m.group(1) + m.group(2).upper(), sur)


GOV_GROUP_LABEL = {"ALP": "Labor", "COALITION": "Coalition"}
tpl.env.filters["pm_name"] = pm_name
tpl.env.filters["gov_group"] = lambda g: GOV_GROUP_LABEL.get(g or "", g or "")


@lru_cache(maxsize=4)
def _govs_cached(stamp):
    return rows("SELECT start_date, end_date, prime_minister, government_group FROM governments WHERE COALESCE(end_date,'9999') >= '1990-01-01' ORDER BY start_date")


tpl.env.globals["govs_json"] = lambda: _tojson_script(_govs_cached(db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0))
tpl.env.globals["FLAG_CODES"] = lambda: __import__("rortsnort.link.flags", fromlist=["FLAGS"]).FLAGS
tpl.env.filters["fromjson"] = lambda s: json.loads(s) if s else []


# ------------------------------------------------------------------ server-side column sorting
# Every paged or truncated grid sorts in SQL, so a sort covers all matching rows, not just the page on screen.
# Each grid has a whitelist {key: (SQL expression, first direction)}; requests carry ?sort=key&dir=asc|desc
# (prefixed, e.g. grants_sort, when a page has several grids).

def order_by(cols: dict, sort: str | None, direction: str | None, default: str) -> tuple[str, str, str]:
    """(key, dir, 'ORDER BY' clause body) for a whitelisted sort; unknown keys fall back to the default."""
    key = sort if sort in cols else default
    expr, first = cols[key]
    d = direction if direction in ("asc", "desc") else first
    return key, d, f"{expr} {d.upper()} NULLS LAST"


@pass_context
def server_sort(ctx) -> bool:
    """Header links re-query the server (or the API on the static site); otherwise sort.js sorts the rows on screen."""
    return not ctx.get("static") or bool(ctx.get("api_base"))


@pass_context
def qs_with(ctx, **changes) -> str:
    """The current query string with some parameters changed (None or '' removes one)."""
    items = [(k, v) for k, v in ctx["request"].query_params.multi_items() if k not in changes]  # keeps repeated keys (flag=…&flag=…)
    items += [(k, v) for k, v in changes.items()]
    return urlencode([(k, v) for k, v in items if v not in (None, "")])


@pass_context
def sort_th(ctx, label: str, key: str, first: str = "desc", cls: str = "", prefix: str = "", link: bool | None = None,
            anchor: str = "") -> Markup:
    """A sortable column header. Links to ?sort=key&dir=… (page reset) when the server can sort."""
    if link is None:
        link = server_sort(ctx)
    active = ctx.get(f"{prefix}sort") == key
    cur = ctx.get(f"{prefix}dir")
    arrow = f'<span class="sort-arrow">{" ▲" if cur == "asc" else " ▼"}</span>' if active else ""
    attrs = f' class="{escape(cls)}"' if cls else ""
    if active:
        attrs += f' aria-sort="{"ascending" if cur == "asc" else "descending"}"'
    attrs += f' data-sort-key="{escape(key)}" data-sort-first="{escape(first)}"'
    inner = f"{escape(label)}{arrow}"
    if link:
        drop = {f"{prefix}page", f"{prefix}sort", f"{prefix}dir"}
        params = [(k, v) for k, v in ctx["request"].query_params.multi_items() if k not in drop and v]
        params += [(f"{prefix}sort", key), (f"{prefix}dir", ("asc" if cur == "desc" else "desc") if active else first)]
        inner = f'<a class="sort" href="?{escape(urlencode(params))}{escape(anchor)}">{inner}</a>'
    return Markup(f"<th{attrs}>{inner}</th>")


tpl.env.globals.update(sort_th=sort_th, server_sort=server_sort, qs_with=qs_with)


def con() -> sqlite3.Connection:
    c = db.connect()
    return c


def rows(sql, *args):
    c = con()
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def one(sql, *args):
    r = rows(sql, *args)
    return r[0] if r else None


# ------------------------------------------------------------------ shared filters

GRANT_FILTERS = ["q", "flag", "agency", "parliament", "electorate", "alignment", "party", "category", "selection", "min_value", "caretaker", "no_unis"]


# Column expressions for grant filters: over the joined award tables, or over the flat grant_facts table.
JOIN_COLS = dict(agency="g.agency", pid="ac.parliament_pid", elec="am.electorate", align="COALESCE(am.alignment,'unknown')",
                 party="am.party_group", cat="g.category", sel="g.selection_process", val="g.total_value", period="ac.period",
                 recipient="g.recipient_name")
FACT_COLS = dict(agency="g.agency", pid="g.parliament_pid", elec="g.electorate", align="g.alignment", party="g.party_group",
                 cat="g.category", sel="g.selection_process", val="g.total_value", period="g.period",
                 recipient="g.recipient_name")


def grant_where(f: dict, facts: bool = False) -> tuple[str, list]:
    c = FACT_COLS if facts else JOIN_COLS
    w, a = ["1=1"], []
    if f.get("q"):
        w.append("g.ga_id IN (SELECT ga_id FROM grants_fts WHERE grants_fts MATCH ?)")
        a.append(f["q"])
    if f.get("flag"):
        if f["flag"] == "any":
            w.append("g.ga_id IN (SELECT ga_id FROM grant_flags)")
        else:
            w.append("g.ga_id IN (SELECT ga_id FROM grant_flags WHERE flag = ?)"); a.append(f["flag"])
    if f.get("agency"):
        w.append(f"{c['agency']} = ?"); a.append(f["agency"])
    if f.get("parliament"):
        w.append(f"{c['pid']} = ?"); a.append(int(f["parliament"]))
    if f.get("electorate"):
        w.append(f"{c['elec']} = ?"); a.append(f["electorate"])
    if f.get("alignment"):
        w.append(f"{c['align']} = ?"); a.append(f["alignment"])
    if f.get("party"):
        w.append(f"{c['party']} = ?"); a.append(f["party"])
    if f.get("category"):
        w.append(f"{c['cat']} = ?"); a.append(f["category"])
    if f.get("selection"):
        w.append(f"{c['sel']} = ?"); a.append(f["selection"])
    if f.get("min_value"):
        w.append(f"{c['val']} >= ?"); a.append(float(f["min_value"]))
    if f.get("caretaker"):
        w.append(f"{c['period']} = 'caretaker'")
    if f.get("no_unis"):  # universities receive thousands of research grants and swamp per-recipient flags
        w.append(f"lower(coalesce({c['recipient']},'')) NOT LIKE '%universit%'")
    return " AND ".join(w), a


# Local member's party, folded to the groups the charts colour (anything else is "OTHER").
PARTY_EXPR = ("CASE WHEN am.award_id IS NULL THEN 'UNKNOWN' WHEN am.phid IS NULL THEN 'VACANT' "
              "WHEN am.party_group IN ('ALP','COALITION','GRN','IND','ON','KAP') THEN am.party_group "
              "WHEN am.party_group IS NULL OR am.party_group='UNKNOWN' THEN 'UNKNOWN' ELSE 'OTHER' END")

GRANT_FROM = ("FROM grant_awards g LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id "
              "LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=g.ga_id "
              "LEFT JOIN award_location al ON al.kind='grant' AND al.award_id=g.ga_id "
              "LEFT JOIN governments gov ON gov.id=ac.government_id")


def _filters(request: Request) -> dict:
    return {k: request.query_params.get(k) for k in GRANT_FILTERS if request.query_params.get(k)}


@lru_cache(maxsize=1)
def _options_cached(stamp):
    t = "grant_facts" if _facts_ready() else None
    distinct = lambda col, src: [r["x"] for r in rows(f"SELECT DISTINCT {col} x FROM {src} WHERE {col} IS NOT NULL ORDER BY 1")]
    return {
        "agencies": distinct("agency", t or "grant_awards"),
        "categories": distinct("category", t or "grant_awards"),
        "selections": distinct("selection_process", t or "grant_awards"),
        "parliaments": rows(f"SELECT pid, name, election_date FROM parliaments WHERE pid IN (SELECT DISTINCT parliament_pid FROM {t or 'award_context'}) ORDER BY pid DESC"),
        "electorates": distinct("electorate", t or "award_member"),
        "parties": distinct("party_group", t or "award_member"),
    }


def options():
    st = db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0
    return _options_cached(st)


# ------------------------------------------------------------------ seat baseline

CHART_PARTIES = ("ALP", "COALITION", "GRN", "IND", "ON", "KAP")


@lru_cache(maxsize=64)
def seat_parties(date: str, stamp: float = 0) -> dict[str, int]:
    """House seats held by each (chart-folded) party on `date`."""
    c = con()
    try:
        mem = Members(c)
        out: dict[str, int] = {}
        for elec in mem.by_elec:
            m = mem.member(elec, date)
            if not m:
                continue
            g = party_group(mem.party(m["phid"], date))
            g = g if g in CHART_PARTIES else "OTHER"
            out[g] = out.get(g, 0) + 1
        return out
    finally:
        c.close()


@lru_cache(maxsize=64)
def seat_shares(date: str, stamp: float = 0) -> dict[str, int]:
    """How many House seats each side held on `date` (the baseline a fair split would track)."""
    c = con()
    try:
        tl, mem = Timeline(c), Members(c)
        gov = tl.government(date)
        out: dict[str, int] = {}
        for elec in mem.by_elec:
            m = mem.member(elec, date)
            if not m:
                continue
            al = alignment(party_group(mem.party(m["phid"], date)), gov)
            out[al] = out.get(al, 0) + 1
        return out
    finally:
        c.close()


# ------------------------------------------------------------------ pages

def _stamp() -> float:
    return db.DB_PATH.stat().st_mtime if db.DB_PATH.exists() else 0


def _facts_ready() -> bool:
    return _has_table("grant_facts") and bool(one("SELECT 1 x FROM grant_facts LIMIT 1"))


def overview_data(f: dict) -> dict:
    """Everything the overview charts need for a set of grant filters (JSON-serialisable; also served at /api/overview)."""
    key = json.dumps(sorted(f.items()))
    return _overview_cached(key, _stamp())


@lru_cache(maxsize=64)
def _overview_cached(key: str, stamp: float) -> dict:
    f = dict(json.loads(key))
    facts = _facts_ready()
    where, args = grant_where(f, facts=facts)
    if facts:
        src, party, align, month, located, conf = "FROM grant_facts g", "g.party", "g.alignment", "g.month", "g.located", "g.confidence"
        pid, basis = "g.parliament_pid", "g.basis_date"
    else:
        src, party, align, month = GRANT_FROM, PARTY_EXPR, "COALESCE(am.alignment,'unknown')", "substr(ac.basis_date,1,7)"
        located, conf, pid, basis = "am.award_id IS NOT NULL", "al.confidence", "ac.parliament_pid", "ac.basis_date"
    totals = one(f"SELECT count(*) n, sum(g.total_value) v, sum({located}) located, avg({conf}) c, sum({conf} < 0.6) low {src} WHERE {where}", *args)
    by_parl = rows(f"""SELECT x.*, p.name, p.election_date FROM (
                         SELECT {pid} pid, {align} alignment, {party} party, count(*) n, sum(g.total_value) v
                         {src} WHERE {where} AND {pid} IS NOT NULL GROUP BY 1,2,3) x
                       LEFT JOIN parliaments p ON p.pid=x.pid ORDER BY x.pid""", *args)
    baselines, seats = {}, {}
    pids = sorted({int(r["pid"]) for r in by_parl})
    for p in rows(f"SELECT pid, election_date, opening_date FROM parliaments WHERE pid IN ({','.join(map(str, pids)) or 'NULL'})"):
        baselines[p["pid"]] = seat_shares(p["opening_date"] or p["election_date"], stamp)
        seats[p["pid"]] = seat_parties(p["opening_date"] or p["election_date"], stamp)
    over_time = rows(f"""SELECT {month} month, {align} alignment, {party} party, count(*) n, sum(g.total_value) v
                         {src} WHERE {where} AND {basis} IS NOT NULL GROUP BY 1,2,3 ORDER BY 1""", *args)
    types = rows(f"""SELECT COALESCE(g.category,'(none)') category, {align} alignment, {party} party, count(*) n, sum(g.total_value) v
                     {src} WHERE {where} GROUP BY 1,2,3""", *args)
    selection = rows(f"""SELECT COALESCE(g.selection_process,'(none)') selection, {align} alignment, {party} party, count(*) n,
                         sum(g.total_value) v {src} WHERE {where} GROUP BY 1,2,3""", *args)
    agencies = rows(f"SELECT g.agency, count(*) n, sum(g.total_value) v {src} WHERE {where} GROUP BY 1 ORDER BY v DESC LIMIT 12", *args)
    return dict(totals={k: totals[k] for k in ("n", "v", "located")}, conf={"c": totals["c"], "low": totals["low"]},
                by_parl=by_parl, baselines=baselines, seats=seats, over_time=over_time, types=types, selection=selection, agencies=agencies)


@lru_cache(maxsize=2)
def _home_counts(stamp: float) -> dict:
    return one("SELECT (SELECT count(*) FROM contracts WHERE withdrawn = 0) contracts, (SELECT count(*) FROM name_matches) matches, "
               "(SELECT count(DISTINCT abn) FROM donor_matches WHERE tier IN ('high','medium')) donors")


def _wal_stamp() -> int:
    try:
        return db.DB_PATH.with_name(db.DB_PATH.name + "-wal").stat().st_mtime_ns
    except FileNotFoundError:
        return 0


@lru_cache(maxsize=2)
def _award_concentration(stamp: float, wal_stamp: int) -> dict:
    c = con()
    try:
        return concentration.award_concentration(c)
    finally:
        c.close()


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    f = _filters(request)
    d = overview_data(f)
    parls = rows("SELECT pid, name, election_date, dissolution_date FROM parliaments WHERE election_date >= '2007-01-01' ORDER BY pid")
    stamp = _stamp()
    return tpl.TemplateResponse(request, "home.html", dict(
        f=f, opts=options(), parls=parls, counts=_home_counts(stamp),
        concentration=_award_concentration(stamp, _wal_stamp()), **d))


GRANT_LIST_COLS = """g.ga_id, g.recipient_name, g.recipient_abn, g.agency, g.program, g.total_value, ac.basis_date, ac.period,
                     (SELECT group_concat(flag) FROM grant_flags gf WHERE gf.ga_id = g.ga_id) flags,
                     (SELECT detail FROM grant_flags gf WHERE gf.ga_id=g.ga_id AND gf.flag='marginal_seat') marginal_detail,
                     am.electorate, am.member_name, am.party_name, am.alignment, al.confidence,
                     gov.prime_minister, gov.government_group,
                     (SELECT group_concat(DISTINCT role) FROM entity_lobbying el WHERE el.abn=g.recipient_abn) lobbying"""


# Grant list columns: over grant_facts, or over the joined award tables before `rortsnort link` has built it.
GRANT_SORTS_FACTS = {"grant": ("g.ga_id", "asc"), "recipient": ("g.recipient_name COLLATE NOCASE", "asc"), "agency": ("g.agency", "asc"),
                     "value": ("g.total_value", "desc"), "date": ("g.basis_date", "desc"), "government": ("g.government_id", "desc"),
                     "electorate": ("g.electorate", "asc"), "member": ("g.member_name COLLATE NOCASE", "asc"), "side": ("g.alignment", "asc")}
GRANT_SORTS_JOIN = {"grant": ("g.ga_id", "asc"), "recipient": ("g.recipient_name COLLATE NOCASE", "asc"), "agency": ("g.agency", "asc"),
                    "value": ("g.total_value", "desc"), "date": ("ac.basis_date", "desc"), "government": ("ac.government_id", "desc"),
                    "electorate": ("am.electorate", "asc"), "member": ("am.member_name COLLATE NOCASE", "asc"),
                    "side": ("COALESCE(am.alignment,'unknown')", "asc")}


@lru_cache(maxsize=2)
def _grant_facts_have_names(stamp: float) -> bool:
    """grant_facts built before recipient/member names were added to it can't sort by them until the next link."""
    return bool(one("SELECT 1 x FROM grant_facts WHERE recipient_name IS NOT NULL LIMIT 1"))


def grant_list(f: dict, page: int = 1, sort: str = "value", direction: str | None = None, size: int = 100) -> dict:
    """One page of the grant list plus totals (also served at /api/grants)."""
    page = max(1, page)
    facts = _facts_ready() and (sort not in ("recipient", "member") or _grant_facts_have_names(_stamp()))
    sort, direction, order = order_by(GRANT_SORTS_FACTS if facts else GRANT_SORTS_JOIN, sort, direction, "value")
    if facts:
        where, args = grant_where(f, facts=True)
        total = one(f"SELECT count(*) n, sum(g.total_value) v FROM grant_facts g WHERE {where}", *args)
        ids = [r["ga_id"] for r in rows(f"SELECT g.ga_id FROM grant_facts g WHERE {where} ORDER BY {order}, g.ga_id LIMIT ? OFFSET ?",
                                         *args, size, (page - 1) * size)]
        got = {r["ga_id"]: r for r in rows(f"SELECT {GRANT_LIST_COLS} {GRANT_FROM} WHERE g.ga_id IN ({','.join('?' * len(ids)) or 'NULL'})", *ids)}
        items = [got[i] for i in ids if i in got]
    else:
        where, args = grant_where(f)
        total = one(f"SELECT count(*) n, sum(g.total_value) v {GRANT_FROM} WHERE {where}", *args)
        items = rows(f"SELECT {GRANT_LIST_COLS} {GRANT_FROM} WHERE {where} ORDER BY {order}, g.ga_id LIMIT ? OFFSET ?", *args, size, (page - 1) * size)
    return dict(items=items, total=total, page=page, sort=sort, dir=direction, more=len(items) == size)


@app.get("/grants", response_class=HTMLResponse)
def grants(request: Request, page: int = 1, sort: str = "value", dir: str = ""):
    f = _filters(request)
    return tpl.TemplateResponse(request, "grants.html", dict(f=f, opts=options(), **grant_list(f, page, sort, dir)))


@app.get("/grants.csv")
def grants_csv(request: Request):
    where, args = grant_where(_filters(request))
    data = rows(f"""SELECT g.ga_id, g.agency, g.program, g.category, g.selection_process, g.recipient_name, g.recipient_abn,
                    g.recipient_suburb, g.recipient_postcode, g.recipient_state, g.total_value, g.approval_date, g.publish_date,
                    ac.basis_date, ac.parliament_pid, ac.period, am.electorate, al.confidence electorate_confidence,
                    am.member_name, am.party_name, am.alignment, gov.prime_minister, gov.government_group
                    {GRANT_FROM} WHERE {where}""", *args)
    for r in data:
        r["government"] = f"{pm_name(r.pop('prime_minister'))} ({GOV_GROUP_LABEL.get(r['government_group'] or '', r['government_group'] or '')})" if r.get("prime_minister") else ""
        r.pop("government_group", None)
    return _csv(data, "grants.csv")


def _csv(data: list[dict], name: str):
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={name}"})


def _entity(abn):
    if not abn:
        return None, [], None
    e = one("SELECT * FROM abr_entities WHERE abn=?", abn)
    names = rows("SELECT name_type, name FROM abr_names WHERE abn=?", abn)
    asic = one("SELECT * FROM asic_companies WHERE abn=? OR acn=?", abn, (e or {}).get("acn") or "-")
    return e, names, asic


def _donations(abn, names: list[str]):
    m = rows("SELECT * FROM donor_matches WHERE abn=? OR entity_name IN (%s)" % ",".join("?" * len(names or [""])), abn or "-", *(names or [""]))
    if not m:
        return [], []
    aec_names = sorted({x["aec_name"] for x in m})
    ph = ",".join("?" * len(aec_names))
    d = rows(f"""SELECT r.fy, r.received_from donor, r.recipient_name, p.coalition_group party_group, r.receipt_type, r.value
                 FROM aec_receipts r LEFT JOIN parties p ON p.party_id=r.recipient_party_id
                 WHERE r.received_from IN ({ph}) ORDER BY r.fy DESC, r.value DESC LIMIT 300""", *aec_names)
    return m, d


def _state_donations(abn, names: list[str]):
    """State/territory disclosures under a name (or published ABN) matching this entity."""
    if not _has_table("state_donor_matches"):
        return [], []
    m = rows("SELECT * FROM state_donor_matches WHERE abn=? OR entity_name IN (%s) ORDER BY tier, donor_name"
             % ",".join("?" * len(names or [""])), abn or "-", *(names or [""]))
    if not m:
        return [], []
    donors = sorted({x["donor_name"] for x in m})
    ph = ",".join("?" * len(donors))
    d = rows(f"""SELECT d.jurisdiction, d.level, d.direction, COALESCE(d.date_made, d.date_received) date, d.period, d.donor_name donor,
                        d.recipient_name, p.coalition_group party_group, COALESCE(d.gift_type, d.disclosure_type) kind, d.amount, d.source_url
                 FROM state_donations d LEFT JOIN parties p ON p.party_id=d.recipient_party_id
                 WHERE d.donor_name IN ({ph}) ORDER BY COALESCE(d.date_made, d.date_received, d.period) DESC, d.amount DESC LIMIT 300""", *donors)
    return m, d


def lobbying(abn: str | None) -> dict:
    """Register of Lobbyists links for one ABN: as a lobbying firm (its lobbyists and clients) and as a client
    (the firms that represent it, with their lobbyists). Empty dict if neither."""
    if not abn or not _has_table("entity_lobbying"):
        return {}
    links = rows("SELECT * FROM entity_lobbying WHERE abn=? ORDER BY role, COALESCE(until,'9999') DESC, since DESC", abn)
    if not links:
        return {}
    people = lambda oid: rows("""SELECT name, position, former_rep, previous_position, cessation_date, published_on, ended_on
                                 FROM lobby_lobbyists WHERE org_id=? ORDER BY ended_on IS NOT NULL, former_rep DESC, name""", oid)
    out = {"firm": None, "clients_of": []}
    for l in links:
        if l["role"] == "lobbying_firm" and not out["firm"]:
            out["firm"] = dict(l, lobbyists=people(l["org_id"]),
                               clients=rows("SELECT name, abn, published_on, ended_on FROM lobby_clients WHERE org_id=? "
                                            "ORDER BY ended_on IS NOT NULL, name", l["org_id"]))
        elif l["role"] == "client":
            out["clients_of"].append(dict(l, lobbyists=people(l["org_id"])))
    return out


_TABLES: dict[str, bool] = {}


def _has_table(name: str) -> bool:
    if name not in _TABLES:
        _TABLES[name] = bool(one("SELECT 1 x FROM sqlite_master WHERE type='table' AND name=?", name))
    return _TABLES[name]


# Officers with their candidate name match (see link/candidates.py).
OFFICERS = ("(SELECT o.*, CASE WHEN m.name IS NOT NULL AND o.former_mp='name_match_only' THEN 'namesake' "
            "ELSE m.confidence END candidate, m.detail candidate_detail FROM company_officers o "
            "LEFT JOIN candidate_name_matches m ON m.name=o.person_name)")
OFFICER_ORDER = "CASE body WHEN 'board' THEN 0 ELSE 1 END, CASE WHEN lower(role) LIKE '%chair%' THEN 0 WHEN lower(role) LIKE '%chief executive%' OR role LIKE '%CEO%' OR lower(role) LIKE '%managing director%' THEN 1 ELSE 2 END, person_name"


def _officers(abn, e=None, asic=None):
    """Officers for an entity: by ABN, or by ACN from the ABR/ASIC record (companies' ABNs end in their ACN)."""
    acns = {x for x in [(e or {}).get("acn"), (asic or {}).get("acn"), (abn or "")[2:] if len(abn or "") == 11 else None] if x}
    ph = ",".join("?" * len(acns)) or "NULL"
    return rows(f"SELECT * FROM {OFFICERS} WHERE abn=? OR (acn<>'' AND acn IN ({ph})) ORDER BY {OFFICER_ORDER}", abn or "-", *acns)


@app.get("/grants/{ga_id}", response_class=HTMLResponse)
def grant(request: Request, ga_id: str):
    g = one("SELECT * FROM grant_awards WHERE ga_id=?", ga_id)
    if not g:
        raise HTTPException(404)
    ctx = one("""SELECT ac.*, p.name parliament, gv.prime_minister, gv.government_group FROM award_context ac
                 LEFT JOIN parliaments p ON p.pid=ac.parliament_pid LEFT JOIN governments gv ON gv.id=ac.government_id
                 WHERE ac.kind='grant' AND ac.award_id=?""", ga_id)
    loc = one("SELECT * FROM award_location WHERE kind='grant' AND award_id=?", ga_id)
    mem = one("SELECT * FROM award_member WHERE kind='grant' AND award_id=?", ga_id)
    e, names, asic = _entity(g["recipient_abn"])
    go = one("SELECT * FROM grant_opportunities WHERE go_id=?", g["go_id"]) if g["go_id"] else None
    versions = rows("SELECT * FROM grant_award_versions WHERE ga_id=? ORDER BY publish_date", ga_id)
    matches = rows("SELECT * FROM name_matches WHERE kind='grant' AND award_id=? ORDER BY score DESC", ga_id)
    flags = rows("SELECT flag, detail FROM grant_flags WHERE ga_id=?", ga_id)
    dm, dons = _donations(g["recipient_abn"], [g["recipient_name"]] if g["recipient_name"] else [])
    sdm, sdons = _state_donations(g["recipient_abn"], [g["recipient_name"]] if g["recipient_name"] else [])
    lob = lobbying(g["recipient_abn"])
    raw = json.loads(g["raw_json"] or "{}")
    return tpl.TemplateResponse(request, "grant.html", dict(g=g, ctx=ctx, loc=loc, mem=mem, e=e, names=names, asic=asic, go=go,
                                                            versions=versions, matches=matches, flags=flags, donor_matches=dm, donations=dons,
                                                            state_donor_matches=sdm, state_donations=sdons, lobbying=lob,
                                                            alts=json.loads(loc["alternatives_json"]) if loc and loc["alternatives_json"] else [],
                                                            raw=raw))


# ABNs that disclosed political donations under a matched name (high/medium tier, not rejected in review):
# AEC returns (actual donations, not other receipts) and state/territory disclosures.
AEC_DONOR_ABNS = """SELECT dm.abn FROM donor_matches dm WHERE dm.tier IN ('high','medium') AND dm.review_status <> 'false_positive'
    AND dm.abn <> '' AND EXISTS (SELECT 1 FROM aec_receipts r WHERE r.received_from = dm.aec_name AND r.receipt_type LIKE 'Donation%')"""
STATE_DONOR_ABNS = """SELECT abn FROM state_donor_matches WHERE tier IN ('high','medium') AND review_status <> 'false_positive' AND abn <> ''"""
# ABNs with a board member or executive in company_officers who appears as a possible AEC donor.
OFFICER_DONOR_FLAGS = ("possible", "possible_weak")
def officer_donor_abns_sql(body: str = "") -> str:
    """ABNs with a company_officers person flagged as a possible AEC donor: any officer, or only the board
    (body='board') or only executives (body='executive', which also covers committees and unlabelled officers)."""
    cond = {"board": " AND o.body = 'board'", "executive": " AND COALESCE(o.body,'') <> 'board'"}.get(body, "")
    return f"""SELECT o.abn FROM company_officers o WHERE o.aec_donor IN ('possible','possible_weak') AND o.abn <> ''{cond}
    UNION SELECT e.abn FROM company_officers o JOIN abr_entities e ON e.acn = o.acn
    WHERE o.aec_donor IN ('possible','possible_weak') AND o.acn <> ''{cond}"""


JURISDICTION_LABEL = {"NSW": "NSW", "VIC": "Vic", "QLD": "Qld", "WA": "WA", "SA": "SA", "TAS": "Tas", "NT": "NT", "ACT": "ACT"}


def _entity_donor_abns_sql() -> str:
    return AEC_DONOR_ABNS + (" UNION " + STATE_DONOR_ABNS if _has_table("state_donor_matches") else "")


def donor_status(abns) -> dict[str, dict]:
    """{abn: {"entity": "AEC, NSW, Qld" (where the entity's own donations were disclosed) or "",
              "officers": [{name, role, body, flag, detail}]}} for ABNs that are donors or have donor officers."""
    abns = sorted({a for a in abns if a})
    if not abns:
        return {}
    ph = ",".join("?" * len(abns))
    out: dict[str, dict] = {}
    get = lambda a: out.setdefault(a, {"entity": [], "officers": []})
    for r in rows(f"SELECT DISTINCT abn FROM ({AEC_DONOR_ABNS}) WHERE abn IN ({ph})", *abns):
        get(r["abn"])["entity"].append("AEC")
    if _has_table("state_donor_matches"):
        for r in rows(f"""SELECT m.abn, group_concat(DISTINCT d.jurisdiction) j FROM state_donor_matches m
                          JOIN state_donations d ON d.donor_name = m.donor_name
                          WHERE m.abn IN ({ph}) AND m.tier IN ('high','medium') AND m.review_status <> 'false_positive' GROUP BY m.abn""", *abns):
            get(r["abn"])["entity"] += sorted(JURISDICTION_LABEL.get(x.upper(), x) for x in (r["j"] or "").split(",") if x)
    acns = {a[2:]: a for a in abns if len(a) == 11}
    for r in rows(f"""SELECT DISTINCT o.abn, o.acn, o.person_name, o.role, o.body, o.aec_donor, o.aec_donor_detail FROM company_officers o
                      WHERE o.aec_donor IN ('possible','possible_weak')
                        AND (o.abn IN ({ph}) OR o.acn IN ({','.join('?' * len(acns)) or 'NULL'}))
                      ORDER BY CASE o.body WHEN 'board' THEN 0 ELSE 1 END, o.person_name""", *abns, *acns):
        abn = r["abn"] if r["abn"] in abns else acns.get(r["acn"])
        if abn:
            get(abn)["officers"].append(dict(name=r["person_name"], role=r["role"], body=r["body"], flag=r["aec_donor"],
                                             detail=r["aec_donor_detail"]))
    for v in out.values():
        v["entity"] = ", ".join(dict.fromkeys(v["entity"]))
    return out


def _contract_facts_ready() -> bool:
    return _has_table("contract_facts") and bool(one("SELECT 1 x FROM contract_facts LIMIT 1"))


CONTRACT_SORTS = {"cn": ("f.cn_id", "asc"), "supplier": ("f.supplier COLLATE NOCASE", "asc"), "agency": ("f.agency", "asc"),
                  "description": ("(SELECT NULLIF(x.description,'') FROM contracts x WHERE x.cn_id = f.cn_id) COLLATE NOCASE", "asc"),
                  "value": ("f.value", "desc"), "date": ("f.date_signed", "desc"), "government": ("f.government_id", "desc"),
                  "parliament": ("f.parliament_pid", "desc"), "electorate": ("f.electorate COLLATE NOCASE", "asc")}

# Supplier flags for the contract filter: code -> (label, SQL returning the ABNs that have it). Several flags combine with AND.
CONTRACT_FLAGS = {
    "donor": ("Any donor link (company, board or executive)", lambda: _entity_donor_abns_sql() + " UNION " + officer_donor_abns_sql()),
    "company_donor": ("Company donor", lambda: _entity_donor_abns_sql()),
    "board_donor": ("Board donor", lambda: officer_donor_abns_sql("board")),
    "executive_donor": ("Executive donor", lambda: officer_donor_abns_sql("executive")),
    "lobbyist_client": ("Lobbyist client", lambda: "SELECT abn FROM entity_lobbying WHERE role = 'client'"),
    "lobbying_firm": ("Lobbying firm", lambda: "SELECT abn FROM entity_lobbying WHERE role = 'lobbying_firm'"),
}
tpl.env.globals["CONTRACT_FLAGS"] = CONTRACT_FLAGS
CONTRACT_FILTERS = ["q", "agency", "parliament", "electorate", "date_from", "date_to", "min_value", "max_value", "withdrawn"]
# Withdrawn notices (cancelled by the agency, gone from AusTender's website) are left out unless this filter asks for them.
WITHDRAWN_CHOICES = {"include": "Include withdrawn notices", "only": "Only withdrawn notices"}
tpl.env.globals["WITHDRAWN_CHOICES"] = WITHDRAWN_CHOICES


def _contract_filters(request: Request) -> dict:
    f = {k: request.query_params.get(k) for k in CONTRACT_FILTERS if request.query_params.get(k)}
    if f.get("withdrawn") not in WITHDRAWN_CHOICES:
        f.pop("withdrawn", None)
    flags = [x for x in request.query_params.getlist("flag") if x in CONTRACT_FLAGS]
    if flags:
        f["flag"] = flags
    return f


def contract_where(f: dict) -> tuple[str, list]:
    """WHERE clause over contract_facts (alias f) for the contract list filters."""
    w, a = [{"include": "1=1", "only": "f.withdrawn = 1"}.get(f.get("withdrawn"), "f.withdrawn = 0")], []
    if f.get("q"):
        w.append("f.cn_id IN (SELECT cn_id FROM contracts_fts WHERE contracts_fts MATCH ?)"); a.append(f["q"])
    if f.get("agency"):
        w.append("f.agency = ?"); a.append(f["agency"])
    if f.get("parliament"):
        w.append("f.parliament_pid = ?"); a.append(int(f["parliament"]))
    if f.get("electorate"):
        w.append("f.electorate = ?"); a.append(f["electorate"])
    if f.get("date_from"):
        w.append("f.date_signed >= ?"); a.append(str(f["date_from"])[:10])
    if f.get("date_to"):  # inclusive: date_signed may carry a time after the date
        w.append("f.date_signed < date(?, '+1 day')"); a.append(str(f["date_to"])[:10])
    if f.get("min_value"):
        w.append("f.value >= ?"); a.append(float(f["min_value"]))
    if f.get("max_value"):
        w.append("f.value <= ?"); a.append(float(f["max_value"]))
    for flag in f.get("flag") or []:
        w.append(f"f.abn IN ({CONTRACT_FLAGS[flag][1]()})")
    return " AND ".join(w), a


def tender_list(f: dict | None = None, page: int = 1, sort: str = "value", direction: str | None = None, size: int = 100) -> dict:
    """One page of the contract list plus totals (also served at /api/tenders)."""
    f = f or {}
    page = max(1, page)
    from ..link.facts import CONTRACT_FACTS_SELECT, CONTRACT_GOVERNMENT
    src = "contract_facts f" if _contract_facts_ready() else f"({CONTRACT_FACTS_SELECT}) f"
    where, a = contract_where(f)
    total = one(f"SELECT count(*) n, sum(f.value) v FROM {src} WHERE {where}", *a) if f else _contract_totals(_stamp())
    sort, direction, order = order_by(CONTRACT_SORTS, sort, direction, "value")
    ids = [r["cn_id"] for r in rows(f"SELECT f.cn_id FROM {src} WHERE {where} ORDER BY {order}, f.value DESC, f.cn_id "
                                     "LIMIT ? OFFSET ?", *a, size, (page - 1) * size)]
    got = {r["cn_id"]: r for r in rows(f"""
        SELECT c.cn_id, c.agency, c.description, c.value, c.date_signed, c.procurement_method, c.withdrawn,
               (SELECT group_concat(name,' | ') FROM contract_suppliers s WHERE s.cn_id=c.cn_id) suppliers,
               (SELECT abn FROM contract_suppliers s WHERE s.cn_id=c.cn_id AND s.abn<>'' ORDER BY s.name LIMIT 1) abn,
               (SELECT group_concat(DISTINCT el.role) FROM contract_suppliers s JOIN entity_lobbying el ON el.abn=s.abn
                WHERE s.cn_id=c.cn_id) lobbying,
               p.name parliament, ac.period, am.electorate, am.alignment, gov.prime_minister, gov.government_group
        FROM contracts c LEFT JOIN award_context ac ON ac.kind='contract' AND ac.award_id=c.cn_id
        LEFT JOIN parliaments p ON p.pid=ac.parliament_pid
        LEFT JOIN governments gov ON gov.id={CONTRACT_GOVERNMENT}
        LEFT JOIN award_member am ON am.kind='contract' AND am.award_id=c.cn_id
        WHERE c.cn_id IN ({','.join('?' * len(ids)) or 'NULL'})""", *ids)}
    items = [got[i] for i in ids if i in got]
    donors = donor_status(c["abn"] for c in items)
    for c in items:
        d = donors.get(c["abn"]) or {}
        c["donor_entity"], c["donor_officers"] = d.get("entity", ""), d.get("officers", [])
    return dict(items=items, total=total, f=f, page=page, sort=sort, dir=direction, more=len(items) == size)


@lru_cache(maxsize=2)
def _contract_totals(stamp: float) -> dict:
    return one("SELECT count(*) n, sum(value) v FROM contracts WHERE withdrawn = 0")


@lru_cache(maxsize=2)
def _contract_options(stamp: float) -> dict:
    """Filter dropdowns for the contract list (contract_facts has indexes on these columns)."""
    src = "contract_facts" if _contract_facts_ready() else None
    distinct = lambda col: [r["x"] for r in rows(f"SELECT DISTINCT {col} x FROM {src} WHERE {col} IS NOT NULL AND {col} <> '' "
                                                 "AND withdrawn = 0 ORDER BY 1")]
    return {
        "agencies": distinct("agency") if src else [r["agency"] for r in rows(
            "SELECT DISTINCT agency FROM contracts WHERE agency IS NOT NULL AND withdrawn = 0 ORDER BY 1")],
        "parliaments": rows(f"""SELECT pid, name, election_date FROM parliaments WHERE pid IN
                                (SELECT DISTINCT parliament_pid FROM {src or 'award_context'}) ORDER BY pid DESC"""),
        "electorates": distinct("electorate") if src else [],
    }


@app.get("/tenders", response_class=HTMLResponse)
def tenders(request: Request, page: int = 1, sort: str = "value", dir: str = ""):
    return tpl.TemplateResponse(request, "tenders.html", dict(opts=_contract_options(_stamp()),
                                                              **tender_list(_contract_filters(request), page, sort, dir)))


@app.get("/tenders/{cn_id}", response_class=HTMLResponse)
def tender(request: Request, cn_id: str):
    c = one("SELECT * FROM contracts WHERE cn_id=?", cn_id)
    if not c:
        raise HTTPException(404)
    sups = rows("SELECT * FROM contract_suppliers WHERE cn_id=?", cn_id)
    ctx = one("""SELECT ac.*, p.name parliament, gv.prime_minister FROM award_context ac LEFT JOIN parliaments p ON p.pid=ac.parliament_pid
                 LEFT JOIN governments gv ON gv.id=ac.government_id WHERE ac.kind='contract' AND ac.award_id=?""", cn_id)
    mem = one("SELECT * FROM award_member WHERE kind='contract' AND award_id=?", cn_id)
    matches = rows("SELECT * FROM name_matches WHERE kind='contract' AND award_id=? ORDER BY score DESC", cn_id)
    versions = rows("SELECT * FROM contract_versions WHERE cn_id=? ORDER BY version", cn_id) if _has_table("contract_versions") else []
    return tpl.TemplateResponse(request, "tender.html", dict(c=c, sups=sups, ctx=ctx, mem=mem, matches=matches, versions=versions,
                                                             raw=json.loads(c["raw_json"] or "{}")))


@app.get("/entities/{abn}", response_class=HTMLResponse)
def entity(request: Request, abn: str):
    e, names, asic = _entity(abn)
    gr = rows(f"""SELECT g.ga_id, g.recipient_name, g.agency, g.program, g.total_value, ac.basis_date, am.electorate, am.member_name, am.alignment,
                  gov.prime_minister, gov.government_group
                  {GRANT_FROM} WHERE g.recipient_abn=? ORDER BY ac.basis_date DESC""", abn)
    ct = rows("""SELECT c.cn_id, c.agency, c.description, c.value, c.date_signed FROM contracts c JOIN contract_suppliers s USING(cn_id)
                 WHERE s.abn=? AND c.withdrawn = 0 ORDER BY c.date_signed DESC""", abn)
    hist = rows("SELECT * FROM abr_history WHERE abn=? ORDER BY kind, from_date", abn)
    officers = _officers(abn, e, asic)
    if not (e or gr or ct or officers):
        raise HTTPException(404)
    display = (e or {}).get("name") or (gr[0]["recipient_name"] if gr else None) or (officers[0]["company"] if officers else None) or abn
    matches = rows("SELECT * FROM name_matches WHERE abn=? ORDER BY score DESC", abn)
    dm, dons = _donations(abn, [display])
    sdm, sdons = _state_donations(abn, [display] + [n["name"] for n in names])
    # Every disclosed AEC receipt (not just the 300 shown in the table) so totals and ROI are complete. The charts count
    # only receipt types starting "Donation" as donations, and show the rest as other receipts.
    all_dons = []
    if dm:
        aec_names = sorted({x["aec_name"] for x in dm if x["tier"] in ("high", "medium") and x["review_status"] != "false_positive"})
        if aec_names:
            all_dons = [[r["fy"], r["recipient_name"], r["party_group"], r["receipt_type"], r["value"]] for r in rows(
                f"""SELECT r.fy, r.recipient_name, p.coalition_group party_group, r.receipt_type, r.value FROM aec_receipts r
                    LEFT JOIN parties p ON p.party_id=r.recipient_party_id
                    WHERE r.received_from IN ({','.join('?' * len(aec_names))})""", *aec_names)]
    # Every state/territory gift under a high/medium matched donor name, for the timeline: [date, recipient, party group,
    # amount, jurisdiction]. A gift can appear in both the donor's and the recipient's return; count it once.
    all_state = []
    ok_state = sorted({m["donor_name"] for m in sdm if m["tier"] in ("high", "medium") and m["review_status"] != "false_positive"})
    if ok_state:
        seen = set()
        for r in rows(f"""SELECT COALESCE(d.date_made, d.date_received) date, d.recipient_name, p.coalition_group party_group,
                                 d.amount, d.jurisdiction FROM state_donations d LEFT JOIN parties p ON p.party_id=d.recipient_party_id
                          WHERE d.donor_name IN ({','.join('?' * len(ok_state))}) ORDER BY d.direction = 'made'""", *ok_state):
            k = (r["date"], (r["recipient_name"] or "").casefold(), r["amount"])
            if k not in seen:
                seen.add(k)
                all_state.append([r["date"], r["recipient_name"], r["party_group"], r["amount"], r["jurisdiction"]])
    money_data = {"grants": [[g["ga_id"], g["total_value"], g["basis_date"]] for g in gr],
                  "contracts": [[c["cn_id"], c["value"], c["date_signed"]] for c in ct], "donations": all_dons,
                  "state_donations": all_state}
    return tpl.TemplateResponse(request, "entity.html", dict(abn=abn, e=e, names=names, asic=asic, grants=gr, contracts=ct, hist=hist,
                                                             display=display, matches=matches, donor_matches=dm, donations=dons, money_data=money_data,
                                                             state_donor_matches=sdm, state_donations=sdons,
                                                             lobbying=lobbying(abn), officers=officers))


def electorate_url(name, state=None):
    return f"/electorates/{quote(name, safe='')}" + (f"/{state}" if state else "")


tpl.env.globals["electorate_url"] = electorate_url


@lru_cache(maxsize=1)
def _leaderboard_totals(stamp, wal_stamp):
    c = con()
    try:
        return leaderboard.grant_totals(c)
    finally:
        c.close()


@app.get("/leaderboard", response_class=HTMLResponse)
@app.get("/leaderboard/{metric}", response_class=HTMLResponse)
def grant_leaderboard(request: Request, metric: str = "value"):
    if metric not in leaderboard.METRICS:
        raise HTTPException(404)
    members, seats = _leaderboard_totals(_stamp(), _wal_stamp())
    return tpl.TemplateResponse(request, "leaderboard.html", dict(
        metrics=leaderboard.METRICS, metric=metric, members=leaderboard.rank(members, metric),
        seats=leaderboard.rank(seats, metric)))


@app.get("/electorates", response_class=HTMLResponse)
def electorate_directory(request: Request):
    c = con()
    try:
        seats = divisions.division_directory(c)
    finally:
        c.close()
    return tpl.TemplateResponse(request, "electorates.html", dict(seats=seats))


@app.get("/electorate-map", response_class=HTMLResponse)
def electorate_map(request: Request):
    c = con()
    try:
        sets = divisions.boundary_sets(c)
        totals = divisions.map_totals(c, sets[0]["set_id"]) if sets else []
    finally:
        c.close()
    return tpl.TemplateResponse(request, "electorate_map.html", dict(sets=sets, totals=totals))


@app.get("/api/electorate-map/{set_id}")
def electorate_map_data(set_id: str):
    c = con()
    try:
        data = divisions.map_data(c, set_id)
    finally:
        c.close()
    if not data["features"]:
        raise HTTPException(404)
    return data


@app.get("/electorates/{name}", response_class=HTMLResponse)
@app.get("/electorates/{name}/{state}", response_class=HTMLResponse)
def electorate(request: Request, name: str, state: str | None = None,
               grants_page: int = Query(1, ge=1), contracts_page: int = Query(1, ge=1),
               grants_sort: str = "value", grants_dir: str = "", contracts_sort: str = "value", contracts_dir: str = ""):
    grants_sort, grants_dir, _ = divisions.award_order(grants_sort, grants_dir)
    contracts_sort, contracts_dir, _ = divisions.award_order(contracts_sort, contracts_dir)
    c = con()
    try:
        matches = [r for r in divisions.division_directory(c) if r["name"].casefold() == name.casefold()
                   and (not state or r["state"] == state.upper())]
        if not matches:
            raise HTTPException(404)
        seat = matches[0]
        name, state = seat["name"], seat["state"]
        members = [dict(r) for r in c.execute("""SELECT ms.*, p.display_name,
                    (SELECT group_concat(DISTINCT pm.party_name) FROM party_membership pm
                     WHERE pm.phid=ms.phid AND coalesce(pm.start_date,'0001') <= coalesce(ms.end_date,'9999')
                     AND coalesce(pm.end_date,'9999') >= ms.start_date) AS parties
                    FROM member_service ms JOIN people p USING(phid)
                    WHERE ms.chamber='HoR' AND ms.electorate=? COLLATE NOCASE AND ms.state=?
                    ORDER BY ms.start_date DESC""", (name, state))]
        history = divisions.election_history(c, name, state)
        summary = divisions.funding_summary(c, name, state)
        grants = divisions.awards(c, name, state, "grants", grants_page, grants_sort, grants_dir)
        contracts = divisions.awards(c, name, state, "contracts", contracts_page, contracts_sort, contracts_dir)
        years = [dict(r) for r in c.execute(f"""
            SELECT substr(ac.basis_date,1,4) AS year, am.member_name, am.party_name, am.alignment,
                   count(*) AS n, sum(g.total_value) AS v
            {divisions.LOCATION} JOIN grant_awards g ON g.ga_id=al.award_id
            LEFT JOIN award_context ac ON ac.kind=al.kind AND ac.award_id=al.award_id
            LEFT JOIN award_member am ON am.kind=al.kind AND am.award_id=al.award_id
            WHERE {divisions.IN_DIVISION} AND al.kind='grant' AND ac.basis_date IS NOT NULL
            GROUP BY 1,2,3,4 ORDER BY 1
        """, (name, state))]
    finally:
        c.close()
    return tpl.TemplateResponse(request, "electorate.html", dict(
        name=name, state=state, seat=seat, members=members, history=history, summary=summary, by_year=years,
        grants=grants, contracts=contracts, grants_page=grants_page, contracts_page=contracts_page, page_size=divisions.PAGE_SIZE,
        grants_sort=grants_sort, grants_dir=grants_dir, contracts_sort=contracts_sort, contracts_dir=contracts_dir,
        static_awards_url=lambda category: divisions.static_awards_path(name, state, category)))


@lru_cache(maxsize=2)
def _parliament_rows(stamp: float) -> list[dict]:
    gsrc = ("SELECT parliament_pid pid, count(*) n, sum(total_value) v FROM grant_facts GROUP BY 1" if _facts_ready() else
            "SELECT ac.parliament_pid pid, count(*) n, sum(g.total_value) v FROM award_context ac JOIN grant_awards g ON g.ga_id=ac.award_id "
            "WHERE ac.kind='grant' GROUP BY 1")
    return rows(f"""SELECT p.*, COALESCE(g.n,0) grants, g.v grant_value, COALESCE(c.n,0) contracts FROM parliaments p
                    LEFT JOIN ({gsrc}) g ON g.pid=p.pid
                    LEFT JOIN (SELECT parliament_pid pid, count(*) n FROM award_context WHERE kind='contract'
                               AND award_id NOT IN (SELECT cn_id FROM contracts WHERE withdrawn = 1) GROUP BY 1) c ON c.pid=p.pid
                    ORDER BY p.pid DESC""")


@app.get("/parliaments", response_class=HTMLResponse)
def parliaments(request: Request):
    ps = _parliament_rows(_stamp())
    govs = rows("SELECT * FROM governments ORDER BY start_date DESC")
    return tpl.TemplateResponse(request, "parliaments.html", dict(ps=ps, govs=govs))


MATCH_SORTS = {"award": ("m.award_id", "asc"), "entity": ("m.entity_name COLLATE NOCASE", "asc"), "person": ("m.person_name COLLATE NOCASE", "asc"),
               "role": ("m.person_role", "asc"), "match": ("m.match_type", "asc"), "score": ("m.score", "desc"), "value": ("value", "desc"),
               "status": ("m.review_status", "asc")}


def match_list(status: str = "unreviewed", person_kind: str = "", min_score: float = 0.3, sort: str = "score",
               direction: str | None = None) -> dict:
    w, a = ["score >= ?"], [min_score]
    if status:
        w.append("review_status=?"); a.append(status)
    if person_kind:
        w.append("person_kind=?"); a.append(person_kind)
    sort, direction, order = order_by(MATCH_SORTS, sort, direction, "score")
    items = rows(f"""SELECT m.*, COALESCE(g.total_value, c.value) value FROM name_matches m
                     LEFT JOIN grant_awards g ON m.kind='grant' AND g.ga_id=m.award_id
                     LEFT JOIN contracts c ON m.kind='contract' AND c.cn_id=m.award_id
                     WHERE {' AND '.join(w)} AND COALESCE(c.withdrawn, 0) = 0
                     ORDER BY {order}, m.score DESC, value DESC LIMIT 500""", *a)
    return dict(items=items, sort=sort, dir=direction)


@app.get("/matches", response_class=HTMLResponse)
def matches(request: Request, status: str = "unreviewed", person_kind: str = "", min_score: float = 0.3, sort: str = "score",
            dir: str = ""):
    return tpl.TemplateResponse(request, "matches.html", dict(match_list(status, person_kind, min_score, sort, dir), status=status,
                                                              person_kind=person_kind, min_score=min_score))


@app.get("/donors", response_class=HTMLResponse)
def donors(request: Request, tier: str = "high", status: str = "", receipts: int = 0, sort: str = "total", dir: str = ""):
    return tpl.TemplateResponse(request, "donors.html", dict(donor_list(tier, status, receipts, sort, dir), tier=tier, status=status,
                                                             receipts=receipts))


DONOR_SORTS = {"total": ("COALESCE(gr.v,0) + COALESCE(ct.v,0)", "desc"), "name": ("name COLLATE NOCASE", "asc"),
               "aec": ("e.aec_names COLLATE NOCASE", "asc"), "tier": ("e.t", "asc"), "donated": ("d.donated", "desc"),
               "receipts": ("d.received_total", "desc"), "to": ("d.groups", "asc"), "years": ("d.last_fy", "desc"),
               "grants": ("gr.v", "desc"), "contracts": ("ct.v", "desc"), "status": ("review_status", "asc")}


def donor_list(tier: str = "high", status: str = "", receipts: int = 0, sort: str = "total", direction: str | None = None) -> dict:
    """One row per entity (ABN): all AEC names matched to it, donations counted once per AEC name. The first 500 rows
    in the requested order (default: most grant + contract money first)."""
    sort, direction, order = order_by(DONOR_SORTS, sort, direction, "total")
    tiers = {"high": ("high",), "medium": ("high", "medium"), "low": ("high", "medium", "low"), "": ("high", "medium", "low")}.get(tier, ("high",))
    ph = ",".join("?" * len(tiers))
    items = rows(f"""
      WITH m AS (SELECT abn, aec_name, min(CASE tier WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END) t,
                        group_concat(DISTINCT matched_on) how, group_concat(id) ids, min(review_status) s_min, max(review_status) s_max
                 FROM donor_matches WHERE tier IN ({ph}) AND abn IS NOT NULL AND abn <> '' GROUP BY abn, aec_name),
           e AS (SELECT abn, min(t) t, count(*) n_names, group_concat(aec_name, ' | ') aec_names, group_concat(how) how,
                        group_concat(ids) ids, min(s_min) s_min, max(s_max) s_max FROM m GROUP BY abn),
           d AS (SELECT m.abn, sum(CASE WHEN r.receipt_type LIKE 'Donation%' THEN r.value ELSE 0 END) donated, sum(r.value) received_total,
                        group_concat(DISTINCT COALESCE(p.coalition_group, 'non-party')) groups, min(substr(r.fy,1,4)) first_fy, max(substr(r.fy,1,4)) last_fy
                 FROM (SELECT DISTINCT abn, aec_name FROM m) m JOIN aec_receipts r ON r.received_from = m.aec_name
                 LEFT JOIN parties p ON p.party_id = r.recipient_party_id GROUP BY m.abn),
           gr AS (SELECT recipient_abn abn, count(*) n, sum(total_value) v FROM grant_awards WHERE recipient_abn IN (SELECT abn FROM e) GROUP BY recipient_abn),
           ct AS (SELECT s.abn, count(*) n, sum(c.value) v FROM contract_suppliers s JOIN contracts c USING(cn_id)
                  WHERE s.abn IN (SELECT abn FROM e) AND c.withdrawn = 0 GROUP BY s.abn)
      SELECT e.*, CASE e.t WHEN 1 THEN 'high' WHEN 2 THEN 'medium' ELSE 'low' END best_tier,
             CASE WHEN e.s_min = e.s_max THEN e.s_min ELSE 'mixed' END review_status,
             COALESCE(ab.name, asic.name, (SELECT max(recipient_name) FROM grant_awards WHERE recipient_abn = e.abn),
                      (SELECT max(name) FROM contract_suppliers WHERE abn = e.abn)) name,
             ab.state, d.donated, d.received_total, d.groups, d.first_fy, d.last_fy,
             gr.n grants, gr.v grant_value, ct.n contracts, ct.v contract_value
      FROM e LEFT JOIN d ON d.abn = e.abn LEFT JOIN gr ON gr.abn = e.abn LEFT JOIN ct ON ct.abn = e.abn
      LEFT JOIN abr_entities ab ON ab.abn = e.abn LEFT JOIN asic_companies asic ON asic.acn = ab.acn
      WHERE (gr.n IS NOT NULL OR ct.n IS NOT NULL) {"" if receipts else "AND d.donated > 0"}
        {"AND CASE WHEN e.s_min = e.s_max THEN e.s_min ELSE 'mixed' END = ?" if status else ""}
      ORDER BY {order}, COALESCE(gr.v,0) + COALESCE(ct.v,0) DESC LIMIT 500""", *tiers, *([status] if status else []))
    for r in items:
        r["aec_list"] = sorted(set((r.pop("aec_names") or "").split(" | ")) - {""})
        r["how"] = sorted(set((r["how"] or "").split(",")) - {""})
    return dict(items=items, sort=sort, dir=direction)


# key -> (row field, first direction); sorted in Python because "received" depends on the include filter.
ROI_SORTS = {"roi": ("roi", "desc"), "received": ("received", "desc"), "donated": ("donated", "desc"), "grants": ("grant_value", "desc"),
             "contracts": ("contract_value", "desc"), "name": ("name", "asc"), "years": ("last_fy", "desc"), "to": ("to_coalition", "desc")}


@app.get("/roi", response_class=HTMLResponse)
def roi(request: Request, min_donated: float = 10000, tier: str = "high", after_first_donation: int = 0,
        include: str = "both", sort: str = "roi", party: str = "", dir: str = ""):
    d = roi_data(min_donated, tier, after_first_donation, include, sort, party, dir)
    return tpl.TemplateResponse(request, "roi.html", dict(d, min_donated=min_donated, tier=tier, after=after_first_donation,
                                                          include=include, party=party))


def roi_data(min_donated: float = 10000, tier: str = "high", after_first_donation: int = 0, include: str = "both",
             sort: str = "roi", party: str = "", direction: str | None = None) -> dict:
    """'Return on investment': for entities that disclosed political donations AND received grants/contracts,
    dollars received per dollar donated. Correlation only, never evidence of a quid pro quo."""
    tiers = ("high",) if tier == "high" else ("high", "medium")
    ph = ",".join("?" * len(tiers))
    # Donations per ABN: each AEC name counted once per ABN even if matched several ways.
    party_clause = "AND p.coalition_group = ?" if party else ""
    args: list = [*tiers] + ([party] if party else [])
    data = rows(f"""
      WITH m AS (SELECT DISTINCT abn, aec_name FROM donor_matches WHERE tier IN ({ph}) AND abn IS NOT NULL AND abn <> ''),
      d AS (SELECT m.abn, sum(r.value) donated, count(*) n_donations, min(substr(r.fy,1,4)) first_fy, max(substr(r.fy,1,4)) last_fy,
                   group_concat(DISTINCT COALESCE(p.coalition_group, 'non-party')) groups,
                   sum(CASE WHEN p.coalition_group='ALP' THEN r.value END) to_alp,
                   sum(CASE WHEN p.coalition_group='COALITION' THEN r.value END) to_coalition,
                   sum(CASE WHEN p.coalition_group NOT IN ('ALP','COALITION') OR p.coalition_group IS NULL THEN r.value END) to_other,
                   group_concat(DISTINCT m.aec_name) aec_names
            FROM m JOIN aec_receipts r ON r.received_from = m.aec_name
            LEFT JOIN parties p ON p.party_id = r.recipient_party_id
            WHERE r.receipt_type LIKE 'Donation%' {party_clause}
            GROUP BY m.abn),
      g AS (SELECT g.recipient_abn abn, count(*) n_grants, sum(g.total_value) grant_value, min(ac.basis_date) first_grant
            FROM grant_awards g JOIN d ON d.abn = g.recipient_abn
            LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id
            WHERE (? = 0 OR COALESCE(ac.basis_date, g.publish_date) >= d.first_fy || '-07-01')
            GROUP BY g.recipient_abn),
      c AS (SELECT s.abn, count(*) n_contracts, sum(c.value) contract_value
            FROM contract_suppliers s JOIN d ON d.abn = s.abn JOIN contracts c ON c.cn_id = s.cn_id
            WHERE c.withdrawn = 0 AND (? = 0 OR COALESCE(c.date_signed, c.publish_date) >= d.first_fy || '-07-01')
            GROUP BY s.abn)
      SELECT d.*, COALESCE(e.name, (SELECT entity_name FROM donor_matches WHERE abn=d.abn LIMIT 1)) name, e.entity_type,
             COALESCE(g.n_grants,0) n_grants, COALESCE(g.grant_value,0) grant_value,
             COALESCE(c.n_contracts,0) n_contracts, COALESCE(c.contract_value,0) contract_value
      FROM d LEFT JOIN g ON g.abn=d.abn LEFT JOIN c ON c.abn=d.abn LEFT JOIN abr_entities e ON e.abn=d.abn
      WHERE d.donated >= ?""", *args, after_first_donation, after_first_donation, min_donated)
    for r in data:
        r["received"] = (r["grant_value"] if include in ("both", "grants") else 0) + \
                        (r["contract_value"] if include in ("both", "contracts") else 0)
        r["roi"] = r["received"] / r["donated"] if r["donated"] else None
    data = [r for r in data if r["received"] > 0]
    sort = sort if sort in ROI_SORTS else "roi"
    key, first = ROI_SORTS[sort]
    direction = direction if direction in ("asc", "desc") else first
    present = [r for r in data if r[key] not in (None, "")]
    present.sort(key=lambda r: r[key].casefold() if isinstance(r[key], str) else r[key], reverse=direction == "desc")
    data = present + [r for r in data if r[key] in (None, "")]  # blanks last either way
    tot_d = sum(r["donated"] for r in data)
    tot_r = sum(r["received"] for r in data)
    return dict(items=data, tot_d=tot_d, tot_r=tot_r, median=sorted(r["roi"] for r in data)[len(data) // 2] if data else None,
                sort=sort, dir=direction)


@app.get("/roi.csv")
def roi_csv(request: Request, min_donated: float = 10000, tier: str = "high", after_first_donation: int = 0,
            include: str = "both", sort: str = "roi", party: str = "", dir: str = ""):
    return _csv(roi_data(min_donated, tier, after_first_donation, include, sort, party, dir)["items"], "donor_roi.csv")


@app.get("/unusual", response_class=HTMLResponse)
def unusual(request: Request):
    from ..link.flags import FLAGS
    counts = {r["flag"]: r for r in rows("""SELECT f.flag, count(*) n, sum(g.total_value) v FROM grant_flags f
                                            JOIN grant_awards g USING(ga_id) GROUP BY f.flag""")}
    top = rows(f"""SELECT g.ga_id, g.recipient_name, g.recipient_abn, g.agency, g.program, g.total_value, ac.basis_date,
                   am.electorate, am.member_name, am.party_name, am.alignment, f.flags, f.nflags, f.marginal_detail,
                   gov.prime_minister, gov.government_group
                   FROM (SELECT ga_id, group_concat(flag) flags, count(*) nflags,
                                max(CASE WHEN flag='marginal_seat' THEN detail END) marginal_detail FROM grant_flags
                         WHERE flag NOT IN ('big_variation') GROUP BY ga_id HAVING count(*) >= 2) f
                   JOIN grant_awards g USING(ga_id)
                   LEFT JOIN award_context ac ON ac.kind='grant' AND ac.award_id=g.ga_id
                   LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=g.ga_id
                   LEFT JOIN governments gov ON gov.id=ac.government_id
                   ORDER BY f.nflags DESC, g.total_value DESC LIMIT 300""")
    by_side = rows("""SELECT f.flag, COALESCE(am.alignment,'unknown') alignment, count(*) n, sum(g.total_value) v
                      FROM grant_flags f JOIN grant_awards g USING(ga_id)
                      LEFT JOIN award_member am ON am.kind='grant' AND am.award_id=f.ga_id GROUP BY 1,2""")
    no_window = not one("SELECT 1 x FROM grant_opportunities WHERE publish_date IS NOT NULL AND close_date IS NOT NULL LIMIT 1")
    return tpl.TemplateResponse(request, "unusual.html", dict(flags=FLAGS, counts=counts, top=top, by_side=by_side, no_window=no_window))


@app.post("/review")
def review(table: str = Form(...), id: str = Form(...), status: str = Form(...), notes: str = Form(""), back: str = Form("/")):
    """Record a review decision. `id` may be a comma-separated list (e.g. every match for one entity)."""
    if not ADMIN():
        raise HTTPException(403, "Reviews are only enabled with `rortsnort serve --admin` (local use).")
    from ..link.matching import record_review
    c = con()
    try:
        for i in {int(x) for x in id.split(",") if x.strip().isdigit()}:
            record_review(c, table, i, status, notes or None)
    finally:
        c.close()
    return RedirectResponse(back, status_code=303)


@app.get("/people", response_class=HTMLResponse)
def people_companies(request: Request):
    officers = rows(f"""SELECT o.*, (SELECT count(*) FROM grant_awards g WHERE g.recipient_abn=o.abn) n_grants,
                       (SELECT count(*) FROM contract_suppliers s WHERE s.abn=o.abn) n_contracts
                       FROM {OFFICERS} o ORDER BY o.company, {OFFICER_ORDER}""")
    orgs: dict[str, dict] = {}
    for o in officers:
        org = orgs.setdefault(o["abn"] or o["acn"] or o["company"], dict(company=o["company"], abn=o["abn"], acn=o["acn"], n_grants=o["n_grants"],
                                                        n_contracts=o["n_contracts"], people=[]))
        org["people"].append(o)
    for org in orgs.values():
        org["n_mp"] = len({o["person_name"] for o in org["people"] if o["former_mp"] == "yes"})
        org["n_donor"] = len({o["person_name"] for o in org["people"] if o["aec_donor"] in ("possible", "possible_weak")})
        org["n_candidate"] = len({o["person_name"] for o in org["people"] if o["candidate"] == "possible"})
    return tpl.TemplateResponse(request, "people.html", dict(view="companies", orgs=list(orgs.values()), n=len(officers)))


@app.get("/people/parties", response_class=HTMLResponse)
def people_parties(request: Request):
    items = rows("""SELECT po.*, p.coalition_group FROM party_officials po LEFT JOIN parties p ON p.party_id=po.party_id
                    ORDER BY p.coalition_group, po.party_name, po.role, COALESCE(po.start_date, po.first_seen) DESC""")
    seen = _aec_register_seen() or ""  # AEC officers are current if they were in the latest register snapshot
    for r in items:
        r["current"] = not r["end_date"] if r["source"] != "aec_register" else (r["last_seen"] or "") >= seen
    groups = sorted({r["coalition_group"] or "OTHER" for r in items})
    roles = sorted({r["role"] for r in items})
    return tpl.TemplateResponse(request, "people.html", dict(view="parties", items=items, groups=groups, roles=roles))


@app.get("/people/relationships", response_class=HTMLResponse)
def people_relationships(request: Request, q: str = Query("", max_length=120), role: str = "",
                         page: int = Query(1, ge=1, le=10000)):
    c = con()
    try:
        items, more = people.relationships(c, q, role, offset=(page - 1) * 100)
    finally:
        c.close()
    return tpl.TemplateResponse(request, "people.html", dict(
        view="relationships", items=items, q=q, role=role, roles=people.ROLE_LABELS, page=page,
        previous="?" + urlencode(dict(q=q, role=role, page=page - 1)) if page > 1 else "",
        following="?" + urlencode(dict(q=q, role=role, page=page + 1)) if more else "",
    ))


@app.get("/people/candidates", response_class=HTMLResponse)
def people_candidates(request: Request):
    """People in our other lists who share a name with a federal election candidate."""
    items = rows("""
        WITH o AS (SELECT o.person_name, o.role, o.company, coalesce(nullif(o.abn,''), e.abn) abn, o.source_url, o.former_mp
                   FROM company_officers o LEFT JOIN abr_entities e ON o.abn = '' AND o.acn <> '' AND e.acn=o.acn),
             g AS (SELECT recipient_abn abn, count(*) n, sum(total_value) v FROM grant_awards
                   WHERE recipient_abn IN (SELECT abn FROM o) GROUP BY recipient_abn)
        SELECT * FROM (
        SELECT 'officer' kind, o.person_name name, o.role, o.company organisation, o.abn, NULL ended,
               g.n n_grants, g.v grant_value, o.source_url, m.name match_name,
               CASE WHEN o.former_mp='name_match_only' THEN 'namesake' ELSE m.confidence END confidence,
               m.candidacies, m.first_poll, m.last_poll, m.parties, m.detail
        FROM o JOIN candidate_name_matches m ON m.name=o.person_name LEFT JOIN g ON g.abn=o.abn
        UNION ALL
        SELECT 'lobbyist', l.name, coalesce(l.position,'Lobbyist'), coalesce(f.trading_name,f.name), f.abn,
               coalesce(l.ended_on,f.deregistered_on), NULL, NULL, NULL, m.*
        FROM lobby_lobbyists l JOIN lobby_firms f USING(org_id) JOIN candidate_name_matches m ON m.name=l.name
        UNION ALL
        SELECT 'lobby owner', w.name, 'Owner', coalesce(f.trading_name,f.name), f.abn,
               coalesce(w.ended_on,f.deregistered_on), NULL, NULL, NULL, m.*
        FROM lobby_owners w JOIN lobby_firms f USING(org_id) JOIN candidate_name_matches m ON m.name=w.name
        WHERE coalesce(w.is_business,0) = 0
        UNION ALL
        SELECT 'endorser', e.person_name, e.title, coalesce(e.affiliated_org, e.endorsed_org), NULL, NULL,
               NULL, NULL, e.source_url, m.*
        FROM endorsements e JOIN candidate_name_matches m ON m.name=e.person_name)
        ORDER BY CASE confidence WHEN 'possible' THEN 0 WHEN 'possible_weak' THEN 1 ELSE 2 END,
                 coalesce(grant_value, 0) DESC, name""")
    n_candidates = one("SELECT count(*) n FROM election_candidates")
    return tpl.TemplateResponse(request, "people.html", dict(view="candidates", items=items,
                                                             n_candidates=n_candidates["n"] if n_candidates else 0))


def _aec_register_seen():
    r = one("SELECT max(last_seen) d FROM party_officials WHERE source='aec_register'")
    return r["d"] if r else None


@app.get("/people/supporters", response_class=HTMLResponse)
def people_supporters(request: Request):
    items = rows("""SELECT e.*, m.confidence candidate, m.detail candidate_detail FROM endorsements e
                    LEFT JOIN candidate_name_matches m ON m.name=e.person_name ORDER BY CASE category WHEN 'industry_leader' THEN 0 WHEN 'politician' THEN 1 ELSE 2 END, id""")
    abns = {r["company"]: r["abn"] for r in rows("SELECT DISTINCT company, abn FROM company_officers")}
    for r in items:
        r["affiliated_abn"] = abns.get(r["affiliated_org"])
    return tpl.TemplateResponse(request, "people.html", dict(view="supporters", items=items,
                                                             org=items[0]["endorsed_org"] if items else "", org_abn=items[0]["endorsed_abn"] if items else ""))


# ------------------------------------------------------------------ JSON API
# Everything the static build can't pre-render (arbitrary filters, search, paging) is fetched from here by
# static/api.js. Responses are plain JSON rows so another backend (e.g. a Worker over the same SQLite data)
# can serve the same contract.

API_MAX_PAGE = 1000


@app.exception_handler(sqlite3.OperationalError)
@app.exception_handler(ValueError)
async def _bad_query(request: Request, exc: Exception):
    """Malformed search syntax or filter values: a 400, not a 500."""
    from fastapi.responses import JSONResponse, PlainTextResponse
    if isinstance(exc, sqlite3.OperationalError) and not request.query_params.get("q"):
        raise exc  # a real database error, not bad search syntax
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Invalid search or filter"}, status_code=400)
    return PlainTextResponse("Invalid search or filter", status_code=400)


@app.get("/api/overview")
def api_overview(request: Request):
    return dict(overview_data(_filters(request)), counts=_home_counts(_stamp()))


@app.get("/api/grants")
def api_grants(request: Request, page: int = Query(1, ge=1, le=API_MAX_PAGE), sort: str = "value", dir: str = ""):
    return grant_list(_filters(request), page, sort, dir)


@app.get("/api/tenders")
def api_tenders(request: Request, page: int = Query(1, ge=1, le=API_MAX_PAGE), sort: str = "value", dir: str = ""):
    return tender_list(_contract_filters(request), page, sort, dir)


@app.get("/api/roi")
def api_roi(min_donated: float = 10000, tier: str = "high", after_first_donation: int = 0, include: str = "both",
            sort: str = "roi", party: str = "", dir: str = ""):
    return roi_data(min_donated, tier, after_first_donation, include, sort, party, dir)


@app.get("/api/donors")
def api_donors(tier: str = "high", status: str = "", receipts: int = 0, sort: str = "total", dir: str = ""):
    return donor_list(tier, status, receipts, sort, dir)


@app.get("/api/matches")
def api_matches(status: str = "unreviewed", person_kind: str = "", min_score: float = 0.3, sort: str = "score", dir: str = ""):
    return match_list(status, person_kind, min_score, sort, dir)


@app.on_event("startup")
def _warm():
    """Fill the overview/options caches in the background so the first visitor doesn't wait."""
    import threading
    def go():
        try:
            options(); overview_data({}); _parliament_rows(_stamp()); _contract_options(_stamp()); _contract_totals(_stamp())
        except Exception:  # an empty or missing database shouldn't stop the server
            pass
    threading.Thread(target=go, daemon=True).start()


@app.get("/about", response_class=HTMLResponse)
def about(request: Request):
    state = rows("SELECT * FROM sync_state ORDER BY source")
    return tpl.TemplateResponse(request, "about.html", dict(state=state))


@app.get("/_static_shell/{kind}", response_class=HTMLResponse)
def static_shell(request: Request, kind: str):
    """Client-rendered detail/search page used by the static build (also works locally for testing)."""
    if kind not in ("g", "c", "e", "search", "notfound"):
        raise HTTPException(404)
    return tpl.TemplateResponse(request, "static_shell.html", dict(kind=kind))
