"""State and territory political donation disclosures → state_donations / state_donor_names.

| Jurisdiction | Source | How |
|---|---|---|
| QLD | disclosures.ecq.qld.gov.au (Electronic Disclosure System) | CSV export of all gifts, state and local |
| VIC | disclosures.vec.vic.gov.au | Power Pages grids: donations since 2020 and before 2020 |
| TAS | disclosures.tec.tas.gov.au | Power Pages grid: donations (scheme began 1 July 2025) |
| WA  | disclosures.elections.wa.gov.au | Power Pages grid: gift disclosures (scheme began 1 July 2024) |
| NT  | ntec.nt.gov.au | HTML tables on annual, election and local-government return pages (browser; site uses a JS challenge) |
| NSW | efadisclosures.elections.nsw.gov.au | crawled into a cache by nsw_efa.crawl(); loaded here |

Each source is replaced in full on load. Raw downloads are kept under data/raw/state/<jurisdiction>/.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import logging
import re
import sqlite3
import time
from pathlib import Path
from typing import Iterable

from ..db import RAW_DIR, dumps, set_state, transaction
from ..names import normalise
from ..parties import resolve_party
from .http import UA, Client

log = logging.getLogger(__name__)

STATE_RAW = RAW_DIR / "state"
COLS = ["jurisdiction", "source", "source_ref", "level", "direction", "period", "event", "donor_name", "donor_abn",
        "donor_address", "donor_suburb", "donor_state", "donor_postcode", "recipient_name", "recipient_type",
        "recipient_party", "recipient_party_id", "electorate", "date_made", "date_received", "amount", "gift_type",
        "disclosure_type", "source_url", "raw_json"]

PARTY_TYPES = re.compile(r"party|political part", re.I)


# ------------------------------------------------------------------ shared

def _clean(v) -> str | None:
    if v is None:
        return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s or None


def _date(v, *fmts) -> str | None:
    v = _clean(v)
    if not v:
        return None
    for f in fmts or ("%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(v, f).date().isoformat()
        except ValueError:
            pass
    return None


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d.\-]", "", str(v or ""))
    try:
        return float(s) if s and s not in ("-", ".") else None
    except ValueError:
        return None


def fy_of(iso: str | None) -> str | None:
    if not iso:
        return None
    y, m = int(iso[:4]), int(iso[5:7])
    start = y if m >= 7 else y - 1
    return f"{start}-{str(start + 1)[2:]}"


def replace_source(con: sqlite3.Connection, source: str, rows: Iterable[dict]) -> int:
    """Replace every row of `source` with `rows` (dicts keyed by COLS; 'raw' is stored as raw_json)."""
    party_cache: dict[tuple[str, bool], int | None] = {}

    def party(text: str | None, known: bool) -> int | None:
        if not text:
            return None
        k = (text, known)
        if k not in party_cache:
            party_cache[k] = resolve_party(con, text, known_party=known)
        return party_cache[k]

    batch = []
    for r in rows:
        r = dict(r)
        raw = r.pop("raw", None)
        for k in ("donor_name", "recipient_name", "recipient_party", "donor_address", "donor_suburb", "electorate", "event"):
            r[k] = _clean(r.get(k))
        if not r.get("donor_name") or r.get("amount") is None:
            continue
        is_party = bool(PARTY_TYPES.search(r.get("recipient_type") or ""))
        if r.get("direction", "received") == "received":
            r["recipient_party_id"] = party(r.get("recipient_party"), False) or party(r.get("recipient_name"), is_party)
        else:
            r["recipient_party_id"] = party(r.get("recipient_name"), False)
        r.setdefault("level", "state")
        r.setdefault("direction", "received")
        r["period"] = r.get("period") or fy_of(r.get("date_made") or r.get("date_received"))
        r["raw_json"] = dumps(raw) if raw is not None else None
        batch.append(tuple(r.get(c) for c in COLS))
    con.commit()  # resolve_party may have inserted party rows in an implicit transaction
    with transaction(con):
        con.execute("DELETE FROM state_donations WHERE source=?", (source,))
        con.executemany(f"INSERT INTO state_donations({','.join(COLS)}) VALUES({','.join('?' * len(COLS))})", batch)
    log.info("%s: %d rows", source, len(batch))
    return len(batch)


def build_names(con: sqlite3.Connection) -> int:
    """Distinct donor names across all state sources, normalised for matching."""
    names = con.execute("""SELECT donor_name, SUM(amount), COUNT(*), group_concat(DISTINCT jurisdiction)
                           FROM state_donations WHERE donor_name <> '' GROUP BY donor_name""").fetchall()
    with transaction(con):
        con.execute("DELETE FROM state_donor_names")
        n = 0
        for raw, v, cnt, jur in names:
            nn = normalise(raw)
            if not nn.norm:
                continue
            con.execute("INSERT OR REPLACE INTO state_donor_names(raw_name,norm_name,trust_name,trustee,total_value,n_rows,jurisdictions) "
                        "VALUES(?,?,?,?,?,?,?)", (raw, nn.norm, nn.trust_name, nn.trustee, v, cnt, ",".join(sorted(set(jur.split(","))))))
            n += 1
    return n


# ------------------------------------------------------------------ QLD

QLD_EXPORT = "https://disclosures.ecq.qld.gov.au/Map/ExportCsv"


def fetch_qld(client: Client | None = None) -> dict[str, Path]:
    client = client or Client()
    out = {}
    for level, gov in (("state", "State"), ("local", "Local")):
        dest = STATE_RAW / "qld" / f"gifts_{level}_{dt.date.today().isoformat()}.csv"
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = client._c.post(QLD_EXPORT, data={"ViewFilter.View": "Table", "ViewFilter.GovernmentType": gov})
        r.raise_for_status()
        if "text/csv" not in r.headers.get("content-type", ""):
            raise RuntimeError(f"QLD export returned {r.headers.get('content-type')}")
        dest.write_bytes(r.content)
        out[level] = dest
    return out


def qld_rows(paths: dict[str, Path]) -> Iterable[dict]:
    for level, p in paths.items():
        for r in csv.DictReader(io.StringIO(p.read_text(encoding="utf-8-sig"))):
            committee = _clean(r.get("Name of electoral committee"))
            yield dict(jurisdiction="QLD", source="qld_eds", level=level, direction="received",
                       event=r.get("Election"), donor_name=r.get("Donor"), recipient_name=r.get("Recipient"),
                       date_made=_date(r.get("Date Gift Made"), "%d-%m-%Y"), amount=_num(r.get("Gift value")),
                       disclosure_type="political donation" if (r.get("Political donation") or "").lower() == "yes" else "gift",
                       source_url="https://disclosures.ecq.qld.gov.au/Map",
                       recipient_type="electoral committee" if committee else None, raw=r)


# ------------------------------------------------------------------ VIC / TAS / WA (Power Pages)

VIC_VIEWS = ["https://disclosures.vec.vic.gov.au/public-donations/", "https://disclosures.vec.vic.gov.au/public-donations-before-2020/"]
TAS_VIEW = "https://disclosures.tec.tas.gov.au/public-donations/"
WA_VIEW = "https://disclosures.elections.wa.gov.au/public-dashboard/"


def _grid(url: str, **kw) -> list[dict]:
    from .powerpages import Grid
    g = Grid(url, **kw)
    try:
        return list(g.records())
    finally:
        g.close()


def _save(jur: str, name: str, recs: list[dict]) -> Path:
    import json
    p = STATE_RAW / jur / f"{name}_{dt.date.today().isoformat()}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(recs, ensure_ascii=False))
    return p


def vic_rows(recs: list[dict], url: str) -> Iterable[dict]:
    for r in recs:
        party = r.get("pit_recipientrpp")
        yield dict(jurisdiction="VIC", source="vic_vec", source_ref=r["_id"], direction="received",
                   donor_name=r.get("vec_donor"), donor_suburb=r.get("pit_donorsuburb"), donor_state=_clean(r.get("pit_donorstate")),
                   recipient_name=r.get("vec_recipient"), recipient_party=party,
                   recipient_type="party" if party and _clean(party) == _clean(r.get("vec_recipient")) else ("candidate" if party else None),
                   electorate=r.get("pit_electorate"),
                   date_made=r.get("vec_datedonationmade") or r.get("pit_donationdate"), date_received=r.get("vec_datedonationreceived"),
                   amount=_num(r.get("pit_amount")), gift_type=r.get("pit_donationtype"), disclosure_type=r.get("statuscode"),
                   source_url=url, raw=r)


def tas_rows(recs: list[dict]) -> Iterable[dict]:
    for r in recs:
        yield dict(jurisdiction="TAS", source="tas_tec", source_ref=r["_id"], direction="received",
                   donor_name=r.get("vec_donor"), donor_abn=re.sub(r"\D", "", r.get("accountnumber") or "") or None,
                   recipient_name=r.get("vec_recipient"), recipient_type=r.get("pit_accounttype"),
                   date_made=r.get("vec_donationdate"), date_received=r.get("vec_recipientdiscloseddate"),
                   amount=_num(r.get("vec_amount")), source_url=TAS_VIEW, raw=r)


def wa_rows(recs: list[dict]) -> Iterable[dict]:
    for r in recs:
        fy = r.get("waec_financialyearid") or ""
        m = re.match(r"(\d{4})-(\d{4})", fy)
        yield dict(jurisdiction="WA", source="wa_ods", source_ref=r["_id"], direction="received",
                   period=f"{m.group(1)}-{m.group(2)[2:]}" if m else fy or None,
                   donor_name=r.get("waec_donorid"), donor_postcode=r.get("waec_publicpostcode"), donor_state=None,
                   recipient_name=r.get("waec_politicalentityaccountid"),
                   date_received=r.get("waec_datedisclosurereceived"), amount=_num(r.get("waec_amount")),
                   gift_type=r.get("waec_politicalcontributiontype"), disclosure_type=r.get("waec_disclosureversiontype"),
                   source_url=WA_VIEW, raw=r)


# ------------------------------------------------------------------ NT

NT_BASE = "https://ntec.nt.gov.au/financial-disclosure/"
NT_INDEXES = [NT_BASE + "published-annual-returns", NT_BASE + "published-election-returns", NT_BASE + "published-election-returns2"]


def fetch_nt(delay: float = 2.0) -> list[Path]:
    """Save every NT annual / election / local-government return page. ntec.nt.gov.au answers scripted HTTP
    with a JavaScript challenge, so this uses a real browser, one page at a time."""
    from playwright.sync_api import sync_playwright
    d = STATE_RAW / "nt" / dt.date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    saved = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(user_agent=UA)
        urls: list[str] = []
        for idx in NT_INDEXES:
            pg.goto(idx, wait_until="networkidle", timeout=120000)
            for h in pg.eval_on_selector_all("main a, #content a", "e => e.map(x => x.href)"):
                h = h.split("#")[0].rstrip("/")
                if h.startswith(idx + "/") and h not in urls:
                    urls.append(h)
            time.sleep(delay)
        for u in urls:
            pg.goto(u, wait_until="networkidle", timeout=120000)
            if "Just a moment" in pg.title():
                raise RuntimeError(f"NT page still behind challenge: {u}")
            f = d / (re.sub(r"[^a-z0-9]+", "_", u[len(NT_BASE):].lower()).strip("_") + ".html")
            f.write_text(f"<!-- {u} -->\n" + pg.content())
            saved.append(f)
            time.sleep(delay)
        b.close()
    log.info("NT: saved %d pages", len(saved))
    return saved


def _split_entity(heading: str) -> str:
    return re.split(r"\s+[-–]\s+", heading, maxsplit=1)[0].strip()


def nt_rows(paths: list[Path]) -> Iterable[dict]:
    from selectolax.lexbor import LexborHTMLParser
    for path in paths:
        text = path.read_text()
        m = re.match(r"<!-- (\S+) -->", text)
        url = m.group(1) if m else None
        tree = LexborHTMLParser(text)
        main = tree.css_first("main") or tree.body
        h1 = (main.css_first("h1").text(strip=True) if main.css_first("h1") else "")
        fy = re.search(r"(\d{4})-(\d{4})", h1)
        annual = "annual returns" in h1.lower()
        local = "lg-election-returns" in (url or "") or "local government" in h1.lower()
        period = f"{fy.group(1)}-{fy.group(2)[2:]}" if (annual and fy) else None
        event = None if annual else h1
        h2 = h3 = h4 = ""
        for node in main.traverse():
            tag = node.tag
            if tag == "h2":
                h2, h3, h4 = node.text(strip=True), "", ""
            elif tag == "h3":
                h3, h4 = node.text(strip=True), ""
            elif tag == "h4":
                h4 = node.text(strip=True)
            elif tag == "table":
                trs = node.css("tr")
                if not trs:
                    continue
                head = [c.text(strip=True) for c in (node.css("thead th") or trs[0].css("th,td"))]
                body = node.css("tbody tr") or trs[1:]
                section = h3.lower()
                label = re.split(r"\s[-–]\s", h3)[-1].strip()
                rtype = re.sub(r"\s*\(.*$", "", h2).strip() or None
                for tr in body:
                    cells = [_clean(c.text(separator=" ")) or "" for c in tr.css("td,th")]
                    if len(cells) != len(head) or not any(cells) or cells == head or cells[0].lower().startswith("total"):
                        continue
                    row = dict(zip(head, cells))
                    base = dict(jurisdiction="NT", source="nt_ntec", level="local" if local else "state", period=period,
                                event=event, source_url=url, raw=row)
                    if head[:2] == ["Received from", "Address"] and re.search(r"gift|receipt|donation", section):
                        if "debt" in section or "loan" in section:
                            continue
                        recipient = _split_entity(h4) if h4 else _split_entity(re.sub(r"^.*?\)\s*-\s*", "", h3))
                        yield dict(base, direction="received", donor_name=row["Received from"], donor_address=row["Address"],
                                   recipient_name=recipient, recipient_type=rtype, amount=_num(row.get("Amount")),
                                   gift_type=row.get("Receipt type"), disclosure_type=label)
                    elif head == ["Name", "Date", "Amount"] and "donations made" in section and h4:
                        yield dict(base, direction="made", donor_name=_split_entity(h4), recipient_name=row["Name"],
                                   date_made=_date(row["Date"]), amount=_num(row["Amount"]), disclosure_type=label,
                                   recipient_type=None)
                    elif "Donor surname" in head and "Amount" in head:
                        if "loan" in (row.get("Donation or loan") or "").lower():
                            continue
                        person = " ".join(x for x in (row.get("Donor given name"), row.get("Donor surname")) if x)
                        yield dict(base, direction="received", donor_name=row.get("Organisation") or person,
                                   donor_suburb=row.get("Suburb"), recipient_name=_split_entity(h3), recipient_type="candidate",
                                   date_made=_date(row.get("Date")), amount=_num(row.get("Amount")),
                                   gift_type=row.get("Donation or loan"), disclosure_type="local government election return")


def latest_nt_pages() -> list[Path]:
    dirs = sorted(p for p in (STATE_RAW / "nt").glob("*") if p.is_dir())
    return sorted(dirs[-1].glob("*.html")) if dirs else []


# ------------------------------------------------------------------ orchestration

ALL = ("qld", "vic", "tas", "wa", "nt", "nsw")


def sync(con: sqlite3.Connection, which: Iterable[str] = ALL, offline: bool = False) -> dict:
    """Download (unless offline) and load each jurisdiction. NSW loads whatever nsw_efa.crawl() has cached;
    run `rortsnort sync-state-donations --nsw-crawl` (or nsw_efa.crawl()) to refresh that cache."""
    import json
    stats: dict[str, object] = {}
    which = [w.lower() for w in which]
    for w in which:
        try:
            if w == "qld":
                if offline:
                    files = sorted((STATE_RAW / "qld").glob("gifts_*.csv"))
                    paths = {lvl: max(p for p in files if f"_{lvl}_" in p.name) for lvl in ("state", "local")}
                else:
                    paths = fetch_qld()
                stats["qld"] = replace_source(con, "qld_eds", qld_rows(paths))
            elif w in ("vic", "tas", "wa"):
                def get(name, url, **kw):
                    if offline:
                        return json.loads(max((STATE_RAW / w).glob(f"{name}_*.json")).read_text())
                    recs = _grid(url, **kw)
                    _save(w, name, recs)
                    return recs
                if w == "vic":
                    rows = []
                    for i, url in enumerate(VIC_VIEWS):
                        rows += list(vic_rows(get(f"donations_{i}", url), url))
                    stats["vic"] = replace_source(con, "vic_vec", rows)
                elif w == "tas":
                    stats["tas"] = replace_source(con, "tas_tec", tas_rows(get("donations", TAS_VIEW)))
                else:
                    stats["wa"] = replace_source(con, "wa_ods", wa_rows(get("disclosures", WA_VIEW, entity="waec_disclosure",
                                                                              date_format="%m/%d/%Y")))
            elif w == "nt":
                pages = latest_nt_pages() if offline else fetch_nt()
                stats["nt"] = replace_source(con, "nt_ntec", nt_rows(pages))
            elif w == "nsw":
                from . import nsw_efa
                stats["nsw"] = replace_source(con, "nsw_efa", nsw_efa.rows())
            set_state(con, f"state_donations_{w}", dt.datetime.now().isoformat(timespec="seconds"), notes=str(stats.get(w)))
        except Exception as e:  # one portal failing shouldn't stop the others
            log.exception("%s failed", w)
            stats[w] = f"error: {e}"
    stats["names"] = build_names(con)
    return stats
