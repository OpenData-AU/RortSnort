"""Grant awards: import exports (browser-downloaded or dropped into data/inbox/), enrich from Show pages,
and fetch linked grant opportunities."""
from __future__ import annotations

import datetime as dt
import logging
import re
import shutil
import sqlite3
from pathlib import Path

from ..db import DATA_DIR, RAW_DIR, dumps, get_state, set_state, transaction
from . import grants_parse as gp

log = logging.getLogger(__name__)
INBOX = DATA_DIR / "inbox"

_FIELDS = ["uuid", "agency", "program", "sub_program", "category", "go_id", "selection_process", "purpose",
           "approval_date", "publish_date", "start_date", "end_date", "value", "variation_value",
           "recipient_name", "recipient_abn", "recipient_suburb", "recipient_postcode", "recipient_state",
           "recipient_country", "activity_location", "delivery_postcode", "delivery_state", "delivery_country"]
_DELIVERY = ("delivery_postcode", "delivery_state", "delivery_country")


def _base_ga(ga_id: str) -> str:
    """GA603649-V2 → GA603649"""
    m = re.match(r"(GA\d+)", ga_id.strip(), re.I)
    return m.group(1).upper() if m else ga_id.strip().upper()


# Fields a variation row (GA…-V1) may fill in on its parent only when the parent lacks them.
_PARENT_ONLY = {"value", "variation_value", "approval_date", "publish_date", "start_date"}


def upsert_award(con: sqlite3.Connection, rec: dict, raw: dict, from_detail: bool = False) -> None:
    """Upsert one export/detail row. Base rows (GA123) carry the original award; variation rows (GA123-V1)
    carry the *change* in value, recorded in grant_award_versions and summed by recompute_totals()."""
    ga_full = rec["ga_id"].strip().upper()
    ga = _base_ga(ga_full)
    is_variation = ga_full != ga
    if is_variation:
        con.execute(
            "INSERT INTO grant_award_versions(ga_version_id,ga_id,publish_date,value,reason,raw_json) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(ga_version_id) DO UPDATE SET publish_date=excluded.publish_date,value=excluded.value,"
            "reason=excluded.reason,raw_json=excluded.raw_json",
            (ga_full, ga, rec.get("publish_date"), rec.get("value"), rec.get("variation_reason"), dumps(raw)))
    existing = con.execute("SELECT * FROM grant_awards WHERE ga_id=?", (ga,)).fetchone()
    row = {f: rec.get(f) for f in _FIELDS}
    # A published delivery location is taken whole: GrantConnect leaves the postcode blank when a grant is delivered
    # state-wide, and keeping an older postcode would pair it with the wrong state (often the recipient's own).
    whole = set(_DELIVERY) if rec.get("_delivery_given") and not is_variation else set()
    if is_variation:
        row["value"] = None  # a variation's value is a delta, never the award's value
        row["variation_value"] = None
    if existing:
        merged = dict(existing)
        for f, v in row.items():
            if v in (None, "") and f not in whole:
                continue
            if is_variation and merged.get(f) not in (None, "") and (f in _PARENT_ONLY or not from_detail):
                continue  # don't let a variation overwrite what the original award says
            merged[f] = v
        old = _json(existing["raw_json"])
        if from_detail:
            merged["detail_fetched_at"] = dt.datetime.now().isoformat(timespec="seconds")
            old["detail"] = raw
        elif not is_variation:
            old["export"] = raw
        merged["raw_json"] = dumps(old)
        cols = [c for c in merged if c != "ga_id"]
        con.execute(f"UPDATE grant_awards SET {','.join(f'{c}=?' for c in cols)} WHERE ga_id=?", [merged[c] for c in cols] + [ga])
    else:
        row["ga_id"] = ga
        row["raw_json"] = dumps({"detail": raw} if from_detail else ({} if is_variation else {"export": raw}))
        if from_detail:
            row["detail_fetched_at"] = dt.datetime.now().isoformat(timespec="seconds")
        cols = list(row)
        con.execute(f"INSERT INTO grant_awards({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [row[c] for c in cols])


def recompute_totals(con: sqlite3.Connection) -> None:
    """variation_value = sum of variation deltas; total_value = original value + variations."""
    con.executescript("""
        CREATE INDEX IF NOT EXISTS ix_gav_ga ON grant_award_versions(ga_id);
        UPDATE grant_awards SET variation_value = NULL, total_value = value;
        UPDATE grant_awards SET variation_value = v.s, total_value = COALESCE(grant_awards.value, 0) + v.s
          FROM (SELECT ga_id, sum(value) s FROM grant_award_versions GROUP BY ga_id) v
          WHERE v.ga_id = grant_awards.ga_id;
    """)
    con.commit()


def _json(s):
    import json
    try:
        return json.loads(s) if s else {}
    except ValueError:
        return {}


def import_export(con: sqlite3.Connection, path: Path) -> dict:
    """Import a GrantConnect export (.xlsx as downloaded, or .csv), or a folder of parts made by
    `rortsnort split-csv` (part-001.csv, part-002.csv …), which is imported in order as one export."""
    path = Path(path)
    if path.is_dir():
        from ..splitcsv import parts_in
        parts = parts_in(path)
        if not parts:
            raise ValueError(f"no part-*.csv files in {path}")
        if all(gp.is_dashboard_export(p) for p in parts):
            return import_dashboard(con, parts)
        results = [import_export(con, p) for p in parts]
        return {"rows": sum(r["rows"] for r in results), "parts": len(parts), "truncated": any(r.get("truncated") for r in results)}
    truncated = False
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        heads, _, _ = gp.read_sheet(path) if _is_go_export(path) else ([], [], False)
        if heads:
            return import_go_export(con, path)
    if path.suffix.lower() == ".csv" and gp.is_dashboard_export(path):
        return import_dashboard(con, path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        recs, hmap, headers, truncated = gp.read_xlsx(path)
    else:
        data = path.read_bytes()
        recs, hmap, headers = gp.read_export(data)
        truncated = gp.TRUNCATION_MARKER.encode() in data[:5000]
    missing = [f for f in ("agency", "value", "recipient_name", "publish_date") if f not in hmap]
    if missing:
        log.warning("export %s: no column found for %s. Headers: %s", path.name, missing, headers)
    if truncated:
        log.warning("export %s hit GrantConnect's 50,000-row cap: it is an incomplete subset. "
                    "Use date-windowed exports (sync-grants does this automatically).", path.name)
    with transaction(con):
        for rec in recs:
            raw = rec.pop("_raw")
            upsert_award(con, rec, raw)
    pubs = [r["publish_date"] for r in recs if r.get("publish_date")]
    if pubs and not truncated:
        prev = get_state(con, "grants_export") or ""
        set_state(con, "grants_export", max(pubs + [prev]))
    recompute_totals(con)
    log.info("imported %d grant rows from %s", len(recs), path.name)
    return {"rows": len(recs), "header_map": hmap, "headers": headers, "truncated": truncated}


def _is_go_export(path: Path) -> bool:
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    for i, row in enumerate(ws.iter_rows(values_only=True, max_row=60)):
        first = str(row[0] or "").strip() if row else ""
        if sum(1 for c in row if c not in (None, "")) < 3:
            continue  # criteria lines like "GO ID | All"
        if re.match(r"GA\s*ID$", first, re.I):
            return False
        if re.match(r"GO\s*ID$", first, re.I):
            return True
    return False


def import_go_export(con: sqlite3.Connection, path: Path) -> dict:
    """GrantConnect Grant Opportunity export: titles, agencies, close dates (and open dates if present)."""
    headers, rows, truncated = gp.read_sheet(path)
    recs = gp.map_go_rows(headers, rows)
    with transaction(con):
        for r in recs:
            raw = r.pop("_raw")
            raw.pop("Description", None)
            con.execute(
                "INSERT INTO grant_opportunities(go_id,title,agency,go_type,selection_process,publish_date,close_date,description,raw_json,fetched_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,datetime('now')) ON CONFLICT(go_id) DO UPDATE SET "
                "title=COALESCE(excluded.title,title), agency=COALESCE(excluded.agency,agency), go_type=COALESCE(excluded.go_type,go_type), "
                "selection_process=COALESCE(excluded.selection_process,selection_process), publish_date=COALESCE(excluded.publish_date,publish_date), "
                "close_date=COALESCE(excluded.close_date,close_date), description=COALESCE(excluded.description,description), "
                "raw_json=excluded.raw_json, fetched_at=excluded.fetched_at",
                (r["go_id"], r["title"], r["agency"], r["go_type"], r["selection_process"], r["publish_date"], r["close_date"],
                 r["description"], dumps(raw)))
    log.info("imported %d grant opportunities from %s (columns: %s)%s", len(recs), path.name, headers,
             " — TRUNCATED at 50,000" if truncated else "")
    return {"rows": len(recs), "headers": headers, "truncated": truncated, "kind": "grant_opportunities"}


def import_dashboard(con: sqlite3.Connection, path: Path | list[Path]) -> dict:
    """GrantConnect Tableau 'Detailed Export': every award with ABN, address, approval date, selection process.
    `path` may be a list of parts from `rortsnort split-csv`, imported in order as one export."""
    paths = list(path) if isinstance(path, (list, tuple)) else [path]
    n = 0
    hmap = {}
    batches = (b for p in paths for b in gp.iter_dashboard(p))
    for batch, hmap in batches:
        mapped = set(hmap.values())
        with transaction(con):
            for rec in batch:
                # keep only columns not already in typed fields (saves ~1 GB on a full import)
                raw = {k: v for k, v in rec.pop("_raw").items() if v and k not in mapped}
                title = rec.pop("go_title", None)
                upsert_award(con, rec, raw)
                if rec.get("go_id") and title:
                    con.execute("INSERT OR IGNORE INTO grant_opportunities(go_id,title,agency,raw_json) VALUES(?,?,?,'{}')",
                                (rec["go_id"].strip().upper(), title, rec.get("agency")))
        n += len(batch)
        log.info("dashboard import: %d rows", n)
    recompute_totals(con)
    log.info("imported %d rows from %s; column map=%s", n, ", ".join(p.name for p in paths), hmap)
    return {"rows": n, "header_map": hmap, "truncated": False, "parts": len(paths)}


def import_inbox(con: sqlite3.Connection) -> int:
    INBOX.mkdir(parents=True, exist_ok=True)
    done = INBOX / "imported"
    n = 0
    for p in sorted([*INBOX.glob("*.csv"), *INBOX.glob("*.xlsx")]):
        import_export(con, p)
        done.mkdir(exist_ok=True)
        shutil.move(str(p), done / p.name)
        n += 1
    return n


def apply_detail(con: sqlite3.Connection, ga_id: str, uuid: str | None, html: str) -> dict:
    rec = gp.show_page_to_record(html)
    rec["uuid"] = uuid
    rec["ga_id"] = ga_id
    fields = rec.pop("fields")
    variations = rec.pop("variations")
    with transaction(con):
        upsert_award(con, rec, {"fields": fields, "variations": variations}, from_detail=True)
    return rec


def apply_go(con: sqlite3.Connection, go_id: str, uuid: str | None, html: str) -> None:
    r = gp.go_page_to_record(html)
    con.execute(
        "INSERT INTO grant_opportunities(go_id,uuid,title,agency,go_type,selection_process,publish_date,close_date,description,raw_json,fetched_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now')) ON CONFLICT(go_id) DO UPDATE SET uuid=excluded.uuid,title=excluded.title,"
        "agency=excluded.agency,go_type=excluded.go_type,selection_process=excluded.selection_process,publish_date=excluded.publish_date,"
        "close_date=excluded.close_date,description=excluded.description,raw_json=excluded.raw_json,fetched_at=excluded.fetched_at",
        (go_id, uuid, r["title"], r["agency"], r["go_type"], r["selection_process"], r["publish_date"], r["close_date"],
         r["description"], dumps(r["fields"])))
    con.commit()


def sync(con: sqlite3.Connection, since: dt.date | None = None, full: bool = False, details: bool = True,
         detail_limit: int | None = None, headless: bool = True) -> dict:
    """Download export (delta from last publish date − 7d unless full/since), import, then fetch details + GOs."""
    from .grants_browser import Blocked, GrantsBrowser

    stats = {"inbox": import_inbox(con)}
    if since is None and not full:
        cur = get_state(con, "grants_export")
        since = (dt.date.fromisoformat(cur[:10]) - dt.timedelta(days=7)) if cur else None
    gb = GrantsBrowser(headless=headless)
    start = since or FIRST_PUBLISH
    try:
        with gb.session():
            stats["export_rows"] = _windowed_exports(con, gb, start, dt.date.today())
            if details:
                stats.update(_fetch_details(con, gb, detail_limit))
    except Blocked as e:
        log.error("%s Drop manually downloaded exports into %s and re-run, or retry later.", e, INBOX)
        stats["blocked"] = str(e)
    return stats


FIRST_PUBLISH = dt.date(2017, 11, 1)  # GrantConnect award reporting began late 2017


def _windowed_exports(con: sqlite3.Connection, gb, start: dt.date, end: dt.date, months: int = 1) -> int:
    """Exports are capped at 50,000 rows, so download month by month, halving any window that is truncated."""
    total = 0
    todo: list[tuple[dt.date, dt.date]] = []
    d = start
    while d <= end:
        nxt = (d.replace(day=1) + dt.timedelta(days=32 * months)).replace(day=1)
        todo.append((d, min(nxt - dt.timedelta(days=1), end)))
        d = nxt
    while todo:
        a, b = todo.pop(0)
        path = gb.download_export(a, b)
        r = import_export(con, path)
        if r["truncated"] and b > a:
            mid = a + (b - a) // 2
            log.info("window %s..%s truncated; splitting", a, b)
            todo[:0] = [(a, mid), (mid + dt.timedelta(days=1), b)]
            continue
        total += r["rows"]
        set_state(con, "grants_export", b.isoformat())
    return total


def index_details(con: sqlite3.Connection, limit: int | None = None, headless: bool = True, opportunities: bool = True,
                  channel: str | None = None, every: int = 1, delay: tuple[float, float] = (1.5, 2.5), threads: int = 1,
                  max_rate: float = 0.5, retry_after: float = 120, max_retry_after: float = 3600) -> dict:
    """Fetch Show pages for every grant we already hold (newest first, resumable: cached pages and grants with
    detail_fetched_at are skipped). No export download. Stops on a WAF block.

    `threads` browsers work through the list together. Each waits `delay` between its own page loads, and all of
    them share one limit of `max_rate` page loads per second.

    On a block it waits `retry_after` seconds, checks with a single home-page load, and doubles the wait (up to
    `max_retry_after`) while the site is still refusing; then all browsers resume. retry_after=0 stops instead."""
    from .grants_browser import Blocked, GrantsBrowser, Pacer
    pacer = Pacer(max_rate)

    def make_browser():
        return GrantsBrowser(headless=headless, channel=channel, delay=delay, pacer=pacer, vary_user_agent=True)

    stats: dict = {"details": 0, "skipped": 0, "errors": 0, "blocks": 0}
    try:
        while True:
            left = None if limit is None else limit - stats["details"] - stats["skipped"] - stats["errors"]
            if left is not None and left <= 0:
                break
            run = _fetch_details_threaded(con, make_browser, left, max(1, threads), every)
            for k in ("details", "skipped", "errors"):
                stats[k] += run.get(k, 0)
            if not run.get("blocked"):
                stats.pop("blocked", None)
                break
            stats["blocks"] += 1
            stats["blocked"] = run["blocked"]
            if not retry_after:
                break
            _wait_until_unblocked(make_browser, retry_after, max_retry_after)
        if opportunities and not stats.get("blocked"):
            gb = make_browser()
            with gb.session():
                stats["opportunities"] = _fetch_opportunities(con, gb)
    except Blocked as e:
        log.error("%s", e)
        stats["blocked"] = str(e)
    stats["remaining"] = con.execute("SELECT count(*) FROM grant_awards WHERE detail_fetched_at IS NULL").fetchone()[0]
    return stats


def _wait_until_unblocked(make_browser, wait: float, max_wait: float) -> None:
    """Sleep, then check with one home-page load; double the wait while still blocked. Same identity throughout."""
    import time
    from .grants_browser import Blocked
    while True:
        log.warning("grants.gov.au is refusing requests; waiting %s before checking again", _eta(wait))
        time.sleep(wait)
        try:
            with make_browser().session():  # session() loads the home page and raises Blocked if refused
                log.info("grants.gov.au is answering again; resuming")
                return
        except Blocked:
            wait = min(max_wait, wait * 2)


def _fetch_details_threaded(con: sqlite3.Connection, make_browser, limit: int | None, threads: int, every: int) -> dict:
    import threading
    import time
    from .. import db
    from .grants_browser import Blocked
    todo = [(r[0], r[1]) for r in con.execute(
        "SELECT ga_id, publish_date FROM grant_awards WHERE detail_fetched_at IS NULL ORDER BY publish_date DESC, ga_id DESC"
        + (f" LIMIT {int(limit)}" if limit else ""))]
    total_all, done_before = con.execute("SELECT count(*), count(detail_fetched_at) FROM grant_awards").fetchone()
    log.info("grant details: %s still to fetch of %s grants (%s already done, %.2f%%); this run: %s, newest first, %d browser%s",
             f"{total_all - done_before:,}", f"{total_all:,}", f"{done_before:,}", 100 * done_before / (total_all or 1),
             f"{len(todo):,}", threads, "s" if threads > 1 else "")
    lock = threading.Lock()
    items = iter(todo)
    c = {"i": 0, "n": 0, "skipped": 0, "errors": 0, "blocked": None}
    started = time.monotonic()

    def report(ga, published, status):
        c["i"] += 1
        i = c["i"]
        if i % every == 0 or i == len(todo) or status != "ok":
            per = (time.monotonic() - started) / i
            done = done_before + c["n"]
            log.info("[%s/%s %5.2f%%] %s published %s: %s | overall %s/%s (%.2f%%), %s left | %.1fs/grant, ETA %s | "
                     "skipped %d, errors %d",
                     f"{i:,}", f"{len(todo):,}", 100 * i / len(todo), ga, published or "?", status, f"{done:,}", f"{total_all:,}",
                     100 * done / (total_all or 1), f"{total_all - done:,}", per, _eta(per * (len(todo) - i)), c["skipped"], c["errors"])

    def worker(k: int):
        wcon = db.connect()  # one connection per thread
        try:
            gb = make_browser()
            with gb.session():
                while True:
                    with lock:
                        item = None if c["blocked"] else next(items, None)
                    if item is None:
                        return
                    ga, published = item
                    uuid, html = gb.fetch_ga(ga)
                    status = "ok"
                    if not html:
                        status = "skipped (no matching page)"
                    else:
                        try:
                            _apply_waiting(wcon, ga, uuid, html)
                        except Exception:  # one odd page shouldn't end a long run; the HTML stays cached for grants-reparse
                            log.exception("could not apply Show page for %s", ga)
                            status = "ERROR (see above)"
                    with lock:
                        c["n" if status == "ok" else "skipped" if status.startswith("skipped") else "errors"] += 1
                        report(ga, published, status)
        except Blocked as e:
            with lock:
                c["blocked"] = c["blocked"] or str(e)
            log.error("browser %d: %s; stopping all browsers", k, e)
        except Exception as e:
            log.error("browser %d failed (%s); the others carry on", k, str(e).splitlines()[0])
        finally:
            wcon.close()

    if threads == 1:
        worker(1)
    else:
        ts = [threading.Thread(target=worker, args=(k,), name=f"grants-{k}", daemon=True) for k in range(1, threads + 1)]
        for t in ts:
            t.start()
            time.sleep(2)  # stagger the browsers' start-up
        for t in ts:
            t.join()
    if c["n"]:
        recompute_totals(con)
    out = {"details": c["n"], "skipped": c["skipped"], "errors": c["errors"]}
    if c["blocked"]:
        out["blocked"] = c["blocked"]
    return out


def _apply_waiting(con: sqlite3.Connection, ga: str, uuid: str | None, html: str, tries: int = 20) -> None:
    """apply_detail, waiting out other writers (e.g. a long sync-tenders backfill) instead of giving up."""
    import time
    for attempt in range(tries):
        try:
            apply_detail(con, ga, uuid, html)
            return
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) or attempt == tries - 1:
                raise
            con.rollback()
            log.info("database busy; retrying %s in 30s", ga)
            time.sleep(30)


def _eta(seconds: float) -> str:
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return f"{d}d {h}h" if d else f"{h}h {m:02d}m" if h else f"{m}m" if m else f"{seconds}s"


def _fetch_details(con: sqlite3.Connection, gb, limit: int | None, opportunities: bool = True, every: int = 1) -> dict:
    import time
    todo = [(r[0], r[1]) for r in con.execute(
        "SELECT ga_id, publish_date FROM grant_awards WHERE detail_fetched_at IS NULL ORDER BY publish_date DESC, ga_id DESC"
        + (f" LIMIT {int(limit)}" if limit else ""))]
    total_all, done_before = con.execute("SELECT count(*), count(detail_fetched_at) FROM grant_awards").fetchone()
    log.info("grant details: %s still to fetch of %s grants (%s already done, %.2f%%); this run: %s, newest first",
             f"{total_all - done_before:,}", f"{total_all:,}", f"{done_before:,}", 100 * done_before / (total_all or 1), f"{len(todo):,}")
    n = errors = skipped = 0
    started = time.monotonic()
    for i, (ga, published) in enumerate(todo, 1):
        uuid, html = gb.fetch_ga(ga)
        status = "ok"
        if not html:
            skipped += 1
            status = "skipped (no matching page)"
        else:
            try:
                _apply_waiting(con, ga, uuid, html)
                n += 1
            except Exception:  # one odd page shouldn't end a long run; the HTML stays cached for grants-reparse
                log.exception("could not apply Show page for %s", ga)
                errors += 1
                status = "ERROR (see above)"
        if i % every == 0 or i == len(todo) or status != "ok":
            per = (time.monotonic() - started) / i
            done = done_before + n
            log.info("[%s/%s %5.2f%%] %s published %s: %s | overall %s/%s (%.2f%%), %s left | %.1fs/grant, ETA %s | "
                     "skipped %d, errors %d",
                     f"{i:,}", f"{len(todo):,}", 100 * i / len(todo), ga, published or "?", status, f"{done:,}", f"{total_all:,}",
                     100 * done / (total_all or 1), f"{total_all - done:,}", per, _eta(per * (len(todo) - i)), skipped, errors)
    if n:
        recompute_totals(con)
    if not opportunities:
        return {"details": n, "skipped": skipped, "errors": errors}
    return {"details": n, "skipped": skipped, "errors": errors, "opportunities": _fetch_opportunities(con, gb)}


def _fetch_opportunities(con: sqlite3.Connection, gb) -> int:
    gos = [r[0] for r in con.execute(
        "SELECT DISTINCT go_id FROM grant_awards WHERE go_id IS NOT NULL AND go_id<>'' "
        "AND go_id NOT IN (SELECT go_id FROM grant_opportunities)")]
    m = 0
    for go in gos:
        go = go.strip().upper()
        if not re.match(r"GO\d+", go):
            continue
        uuid, html = gb.fetch_go(go)
        if html:
            apply_go(con, go, uuid, html)
            m += 1
    return m


def write_todo(con: sqlite3.Connection, path: Path, limit: int | None = None) -> int:
    """GA IDs still missing Show-page details, newest first, for scripts/grantconnect_console.js."""
    ids = [r[0] for r in con.execute(
        "SELECT ga_id FROM grant_awards WHERE detail_fetched_at IS NULL ORDER BY publish_date DESC, ga_id DESC"
        + (f" LIMIT {int(limit)}" if limit else ""))]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(ids) + "\n")
    return len(ids)


def import_pages(con: sqlite3.Connection, paths: list[Path]) -> dict:
    """Load CSVs saved by scripts/grantconnect_console.js (ga_id, uuid, fetched_at, html of the page's .listInner
    block). Each page is checked against its GA ID, cached like a fetched page, and applied."""
    import csv
    import sys
    csv.field_size_limit(sys.maxsize)
    cache = RAW_DIR / "grants" / "show"
    cache.mkdir(parents=True, exist_ok=True)
    stats = {"applied": 0, "mismatched": 0, "errors": 0}
    for path in paths:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ga = _base_ga(row["ga_id"])
                html = row["html"]
                shown = gp.show_ga_id(html)
                if not shown or _base_ga(shown) != ga:
                    stats["mismatched"] += 1
                    log.warning("%s: page shows %s; skipped", ga, shown)
                    continue
                (cache / f"{ga}.html").write_text(html)
                (cache / f"{ga}.uuid").write_text(row.get("uuid") or "")
                try:
                    _apply_waiting(con, ga, row.get("uuid") or None, html)
                    stats["applied"] += 1
                except Exception:
                    log.exception("could not apply %s", ga)
                    stats["errors"] += 1
    if stats["applied"]:
        recompute_totals(con)
    stats["remaining"] = con.execute("SELECT count(*) FROM grant_awards WHERE detail_fetched_at IS NULL").fetchone()[0]
    return stats


def reparse_cached(con: sqlite3.Connection) -> int:
    """Re-apply all cached Show/GO HTML (after improving parsers) without refetching."""
    n = 0
    for p in sorted((RAW_DIR / "grants" / "show").glob("GA*.html")):
        u = p.with_suffix(".uuid")
        apply_detail(con, p.stem, u.read_text().strip() if u.exists() else None, p.read_text())
        n += 1
    for p in sorted((RAW_DIR / "grants" / "go").glob("GO*.html")):
        u = p.with_suffix(".uuid")
        apply_go(con, p.stem, u.read_text().strip() if u.exists() else None, p.read_text())
    return n
