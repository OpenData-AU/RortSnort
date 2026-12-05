"""rortsnort command line."""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from typing import Optional

import typer

from . import db

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Australian federal grants & tenders in political context.")


def _con():
    con = db.connect()
    db.init_db(con)
    return con


def _date(s: Optional[str]) -> Optional[dt.date]:
    if not s:
        return None
    for f in ("%Y-%m-%d", "%d-%b-%Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise typer.BadParameter(f"Unrecognised date {s!r} (use YYYY-MM-DD)")


@app.callback()
def main(verbose: bool = typer.Option(False, "-v", "--verbose")):
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command("init-db")
def init_db():
    """Create/upgrade the SQLite schema."""
    _con()
    typer.echo(f"Database ready at {db.DB_PATH}")


@app.command("sync-parliament")
def sync_parliament():
    """Parliaments, members, party history, ministries, governments (APH Parliamentary Handbook API)."""
    from .sources import aph_handbook
    typer.echo(aph_handbook.sync(_con()))


@app.command("sync-boundaries")
def sync_boundaries():
    """Electoral boundaries (ABS CED 2016/2018/2021/2025) + suburb/postcode polygons and area shares."""
    from .sources import boundaries
    typer.echo(boundaries.sync(_con()))


@app.command("sync-tenders")
def sync_tenders(since: Optional[str] = typer.Option(None, help="Start date (default: resume from last sync, or 2005-01-01)"),
                 until: Optional[str] = typer.Option(None), window_days: int = 7):
    """AusTender contract notices via the OCDS API. Every response is saved under data/raw/austender/."""
    from .sources import austender_ocds
    con = _con()
    n = austender_ocds.sync(con, since=_date(since), until=_date(until), window_days=window_days)
    typer.echo(f"{n} contract releases stored")


@app.command("replay-tenders")
def replay_tenders():
    """Re-import every saved AusTender API response (data/raw/austender/) without calling the API, then rebuild
    contract_facts. Use after an importer fix."""
    from .link import facts
    from .sources import austender_ocds
    con = _con()
    stats = austender_ocds.replay(con)
    stats["contract_facts"] = facts.build_contracts(con)
    typer.echo(json.dumps(stats, indent=1))


@app.command("repair-contracts")
def repair_contracts(day: Optional[list[str]] = typer.Option(None, help="Re-fetch releases modified on this day (repeatable); "
                                                                         "default: every bulk-republish day in the database"),
                     min_value: float = typer.Option(1e9, help="Fetch the full history of contracts worth this much or more"),
                     cn: Optional[list[str]] = typer.Option(None, help="Only fetch these contracts' histories (repeatable)")):
    """Re-check held contract values against AusTender's version history, then rebuild contract_facts.
    Fixes contracts that held an older amendment (shared release timestamps) and values published as two earlier
    values with their digits run together."""
    from .link import facts
    from .sources import austender_ocds
    from .sources.http import Client
    con = _con()
    if cn:
        client = Client(min_interval=0.5)
        for c in cn:
            austender_ocds.fetch_history(client, con, c)
        stats = {"histories": len(cn)}
    else:
        stats = austender_ocds.repair(con, days=[_date(d) for d in day] if day else None, min_value=min_value)
    stats["contract_facts"] = facts.build_contracts(con)
    stats.update(dict(con.execute("""SELECT sum(withdrawn) withdrawn, sum(value_note IS NOT NULL AND NOT withdrawn) corrected,
                                            sum(value IS NULL AND value_note LIKE '%fetched yet%') awaiting_history
                                     FROM contracts""").fetchone()))
    typer.echo(json.dumps(stats, indent=1))


@app.command("sync-grants")
def sync_grants(since: Optional[str] = typer.Option(None, help="Export DateStart (default: last publish date - 7d)"),
                full: bool = typer.Option(False, help="Download the full export"),
                details: bool = typer.Option(True, help="Fetch Show pages + grant opportunities"),
                detail_limit: Optional[int] = typer.Option(None, help="Max Show pages to fetch this run"),
                headed: bool = typer.Option(False, help="Show the browser window")):
    """GrantConnect awards via browser automation (falls back to data/inbox/*.csv)."""
    from .sources import grants
    typer.echo(grants.sync(_con(), since=_date(since), full=full, details=details, detail_limit=detail_limit, headless=not headed))


@app.command("index-grants")
def index_grants(limit: Optional[int] = typer.Option(None, help="Max Show pages this run"),
                 opportunities: bool = typer.Option(True, help="Also fetch linked grant opportunities"),
                 headed: bool = typer.Option(False, help="Show the browser window"),
                 chrome: bool = typer.Option(False, help="Use the installed Google Chrome (implies --headed)"),
                 every: int = typer.Option(1, help="Print a progress line every N grants"),
                 delay: str = typer.Option("1.5-2.5", help="Seconds each browser waits before a page load, as MIN-MAX (at least 1)"),
                 threads: int = typer.Option(1, "--threads", "-t", help="Browsers working in parallel (each opens a window)"),
                 max_rate: Optional[float] = typer.Option(None, help="Shared cap on page loads per second (default: 0.5 "
                                                                    "when no grants target is set)"),
                 grants_per_second: Optional[float] = typer.Option(None, "--grants-per-second",
                    help="Target grants per second across all browsers, budgeted at two page loads per grant"),
                 retry_after: float = typer.Option(2, help="Minutes to wait after a block before checking again "
                                                           "(doubles while still blocked; 0 = stop on a block)"),
                 max_retry_after: float = typer.Option(60, help="Longest wait between checks, in minutes")):
    """Fetch GrantConnect Show pages for grants already loaded, newest first (resumable; no export download).
    The user agent identifies Chrome or Chromium and RortSnort, with a random request ID."""
    from math import isfinite

    from .sources import grants
    page_rate = 0.5 if max_rate is None else max(0.1, max_rate)
    if grants_per_second is not None:
        target_rate = 2 * grants_per_second
        if not isfinite(target_rate) or target_rate <= 0 or not isfinite(1 / target_rate):
            raise typer.BadParameter("must be a finite positive rate", param_hint="--grants-per-second")
        page_rate = target_rate if max_rate is None else min(page_rate, target_rate)
    typer.echo(grants.index_details(_con(), limit=limit, headless=not (headed or chrome), opportunities=opportunities,
                                    channel="chrome" if chrome else None, every=max(1, every),
                                    delay=_delay_range(delay), threads=max(1, threads), max_rate=page_rate,
                                    retry_after=max(0.0, retry_after) * 60, max_retry_after=max(1.0, max_retry_after) * 60))


def _delay_range(s: str) -> tuple[float, float]:
    try:
        lo, _, hi = s.partition("-")
        return float(lo), float(hi or lo)
    except ValueError:
        raise typer.BadParameter(f"--delay must look like 1.5-2.5, not {s!r}")


@app.command("grants-todo")
def grants_todo(out: Path = typer.Option(Path("data/browser/ga_ids.txt"), help="Where to write the GA ID list"),
                limit: Optional[int] = typer.Option(None, help="Only the newest N")):
    """Write GA IDs still missing detail pages (newest first) for scripts/grantconnect_console.js."""
    from .sources import grants
    typer.echo(f"{grants.write_todo(_con(), out, limit)} GA IDs written to {out}")


@app.command("import-grant-pages")
def import_grant_pages(paths: list[Path] = typer.Argument(..., help="grants_show_*.csv files saved by the console script")):
    """Import detail pages exported from your browser with scripts/grantconnect_console.js."""
    from .sources import grants
    typer.echo(grants.import_pages(_con(), paths))


@app.command("import-grants")
def import_grants(path: Optional[Path] = typer.Argument(None, help="CSV/XLSX export, or a folder of parts from split-csv; "
                                                                  "default: everything in data/inbox/")):
    """Import a manually downloaded GrantConnect export."""
    from .sources import grants
    con = _con()
    if path:
        r = grants.import_export(con, path)
        typer.echo(json.dumps({k: v for k, v in r.items()}, indent=1, default=str))
    else:
        typer.echo(f"{grants.import_inbox(con)} files imported")


@app.command("split-csv")
def split_csv(path: Path, out: Optional[Path] = typer.Option(None, help="Folder for the parts; default: next to the file, "
                                                                         "named after it"),
              max_mb: float = typer.Option(95, help="Largest part in MB (GitHub refuses files over 100 MB)")):
    """Split a large CSV into part-001.csv, part-002.csv … under the size limit, breaking only between records.
    Each part keeps the header, and the parts are checked to join back into the original byte for byte."""
    from . import splitcsv
    parts = splitcsv.split(path, out, int(max_mb * 1_000_000))
    for p in parts:
        typer.echo(f"{p}  {p.stat().st_size / 1e6:,.1f} MB")
    typer.echo(f"{len(parts)} parts; joining them rebuilds {path.name} exactly")


@app.command("join-csv")
def join_csv(folder: Path, dest: Path):
    """Rebuild the original file from the parts split-csv made (byte for byte)."""
    from . import splitcsv
    parts = splitcsv.parts_in(folder)
    if not parts:
        raise typer.BadParameter(f"no part-*.csv files in {folder}")
    splitcsv.join(parts, dest)
    typer.echo(f"{dest}  {dest.stat().st_size / 1e6:,.1f} MB from {len(parts)} parts")


@app.command("grants-reparse")
def grants_reparse():
    """Re-apply cached Show/GO pages after parser changes."""
    from .sources import grants
    typer.echo(f"{grants.reparse_cached(_con())} detail pages re-applied")


@app.command("grants-inspect")
def grants_inspect(path: Path):
    """Print headers/labels found in an export CSV or a saved Show page, and how they map to fields."""
    from .sources import grants_parse as gp
    if path.suffix.lower() == ".csv":
        recs, hmap, headers = gp.read_export(path.read_bytes())
        typer.echo(json.dumps({"headers": headers, "mapped": hmap, "unmapped_fields": [f for f in gp.ALIASES if f not in hmap],
                               "rows": len(recs), "sample": {k: v for k, v in (recs[0] if recs else {}).items() if k != "_raw"}},
                              indent=1, default=str))
    else:
        rec = gp.show_page_to_record(path.read_text())
        typer.echo(json.dumps(rec, indent=1, default=str))


@app.command("sync-abr")
def sync_abr(all_records: bool = typer.Option(False, "--all", help="Load every ABN/company, not just recipients/suppliers"),
             history_limit: Optional[int] = typer.Option(None, help="Max ABN Lookup API calls (needs ABR_GUID)"),
             skip_bulk: bool = False, skip_asic: bool = False):
    """ABN bulk extract + ASIC company dataset (+ ABN Lookup history if ABR_GUID is set)."""
    from .sources import abr_asic
    con = _con()
    out = {}
    if not skip_bulk:
        out["abr"] = abr_asic.sync_abr_bulk(con, load_all=all_records)
    if not skip_asic:
        out["asic"] = abr_asic.sync_asic(con, load_all=all_records)
    out["abn_history"] = abr_asic.sync_abn_history(con, limit=history_limit)
    typer.echo(out)


@app.command("sync-aec")
def sync_aec(force: bool = False):
    """AEC Transparency Register annual returns (donations/receipts)."""
    from .sources import aec_transparency
    typer.echo(aec_transparency.sync(_con(), force=force))


@app.command("sync-election-results")
def sync_election_results(force: bool = False):
    """Final federal House counts and every House and Senate candidate from the AEC Tally Room."""
    from .sources import aec_results
    typer.echo(aec_results.sync(_con(), force=force))


@app.command("sync-parties")
def sync_parties():
    """AEC Register of Political Parties and curated party officials."""
    from .sources import party_registry
    typer.echo(party_registry.sync(_con()))


@app.command("sync-officers")
def sync_officers():
    """Load company officers and public endorsements from the curated JSON Lines files."""
    from .sources import company_officers
    typer.echo(company_officers.sync(_con()))


@app.command("validate-public-data")
def validate_public_data():
    """Validate the GitHub contribution files without a local database."""
    from . import public_data
    try:
        typer.echo(json.dumps(public_data.validate(), indent=2))
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("public-data-fingerprint", hidden=True)
def public_data_fingerprint():
    """Identify the current contribution files for the server's sync stamp."""
    from . import public_data
    typer.echo(public_data.fingerprint())


@app.command("export-grants-yaml")
def export_grants_yaml(
    award_id: Optional[str] = typer.Argument(None, help="One GrantConnect award ID, such as GA123"),
    out: Optional[Path] = typer.Option(None, help="ZIP path for all grants, one YAML file per award"),
):
    """Export a grant with its revisions as YAML, or archive all grants."""
    import sqlite3
    from contextlib import closing

    from . import grant_yaml

    if (award_id is None) == (out is None):
        raise typer.BadParameter("Give an award ID for one YAML document or --out for the full archive")
    try:
        with closing(sqlite3.connect(db.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            if out is not None:
                out.parent.mkdir(parents=True, exist_ok=True)
                count = grant_yaml.export_archive(con, out)
                typer.echo(f"{count:,} per-grant YAML files saved to {out}")
            else:
                document = next(grant_yaml.documents(con, award_id), None)
                if document is None:
                    raise ValueError(f"Unknown GrantConnect award {award_id!r}")
                typer.echo(grant_yaml.dump(document), nl=False)
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("export-public")
def export_public(
    dataset: str = typer.Argument("list", help="Dataset name, 'list' for the catalog, or 'all' for a ZIP snapshot"),
    where: str = typer.Option("{}", help="JSON object of exact-match field values"),
    limit: int = typer.Option(-1, min=-1, help="Maximum rows to export. Use -1 for all rows."),
    out: Optional[Path] = typer.Option(None, help="ZIP output path for 'all'"),
):
    """Stream normalized public records as UTF-8 JSON Lines."""
    import sqlite3
    from contextlib import closing
    from . import public_data
    if dataset == "list":
        with closing(sqlite3.connect(":memory:")) as con:
            con.executescript(db.SCHEMA.read_text())
            typer.echo(json.dumps(public_data.catalog(con), indent=2))
        return
    if dataset != "all" and dataset not in public_data.SOURCE_KEYS and dataset not in public_data.GENERATED_KEYS:
        raise typer.BadParameter(f"Unknown public dataset {dataset!r}")
    try:
        match = json.loads(where)
        if not isinstance(match, dict):
            raise ValueError("--where must be a JSON object")
        with closing(sqlite3.connect(db.DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)) as con:
            con.row_factory = sqlite3.Row
            if dataset == "all":
                if out is None or match or limit != -1:
                    raise ValueError("'all' requires --out and takes no row filters")
                out.parent.mkdir(parents=True, exist_ok=True)
                counts = public_data.export_archive(con, out)
                typer.echo(f"{sum(counts.values()):,} rows across {len(counts)} datasets saved to {out}")
                return
            if out is not None:
                raise ValueError("--out is for 'all'. Redirect a single dataset from stdout.")
            for record in public_data.export_rows(con, dataset, match=match, limit=limit):
                typer.echo(json.dumps(record, ensure_ascii=False, allow_nan=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise typer.BadParameter(str(exc)) from exc


@app.command("research-worklist")
def research_worklist(top: int = typer.Option(50, help="How many recipients/donors per list")):
    """Write director research worklists for top grant and contract recipients and donors."""
    from . import research
    typer.echo(research.write_worklists(_con(), top))


@app.command("reimport-grants")
def reimport_grants(path: Path):
    """Clear all grant tables and import an export from scratch (use after importer fixes)."""
    from .sources import grants
    con = _con()
    with db.transaction(con):
        for t in ("grant_award_versions", "grant_awards", "grant_opportunities", "grants_fts"):
            con.execute(f"DELETE FROM {t}")
        con.execute("DELETE FROM award_context WHERE kind='grant'")
        con.execute("DELETE FROM award_location WHERE kind='grant'")
        con.execute("DELETE FROM award_member WHERE kind='grant'")
    typer.echo("grant tables cleared")
    r = grants.import_export(con, path)
    typer.echo({"rows": r["rows"]})


@app.command("sync-state-donations")
def sync_state_donations(
    only: Optional[str] = typer.Option(None, help="Comma-separated subset of qld,vic,tas,wa,nt,nsw"),
    offline: bool = typer.Option(False, help="Reload from the latest saved downloads instead of fetching"),
    nsw_crawl: bool = typer.Option(False, "--nsw-crawl", help="Also crawl NSW disclosures into the cache first (hours on first run)"),
    nsw_periods: Optional[str] = typer.Option(None, help="NSW reporting periods to crawl, e.g. '2024/2025,2025/2026'"),
):
    """State and territory political donation disclosures (NSW, VIC, QLD, WA, TAS, NT) → state_donations."""
    from .sources import nsw_efa, state_disclosures
    con = _con()
    which = [w.strip().lower() for w in only.split(",")] if only else list(state_disclosures.ALL)
    if nsw_crawl and "nsw" in which:
        typer.echo({"nsw_crawl": nsw_efa.crawl(periods=[p.strip() for p in nsw_periods.split(",")] if nsw_periods else None)})
    typer.echo(state_disclosures.sync(con, which, offline=offline))


@app.command("sync-lobbyists")
def sync_lobbyists(offline: bool = typer.Option(False, help="Reload the latest download without fetching")):
    """Australian Government Register of Lobbyists: firms, their lobbyists, clients and owners."""
    from .sources import lobbyists
    con = _con()
    typer.echo(lobbyists.sync(con, offline=offline))
    from .link import lobbying
    typer.echo(lobbying.link(con))


@app.command("build-static")
def build_static(out: Path = typer.Option(Path("site"), help="Output folder"),
                 api_base: str = typer.Option("", help="Origin serving /api/* (e.g. https://api.example.org) for filtered "
                                                       "views; empty hides filter forms")):
    """Build a static copy of the website (pre-rendered pages + sharded JSON) into --out, e.g. for Cloudflare Pages."""
    from . import static_site
    typer.echo(static_site.build(out, api_base=api_base))


@app.command("link")
def link(what: str = typer.Argument("all", help="all|context|names|candidates|donors|flags|facts|lobbying")):
    """Recompute derived links (parliament/electorate/member context, name matches, donor matches)."""
    from .link import context, matching
    con = _con()
    if what == "all":
        from . import public_data
        typer.echo({"public_data": public_data.sync(con)})
    if what in ("all", "context"):
        typer.echo({"context": context.link_all(con)})
    if what in ("all", "names", "donors"):
        typer.echo({"entity_names": matching.build_entity_names(con)})
    if what in ("all", "names"):
        typer.echo({"name_matches": matching.link_people(con)})
    if what in ("all", "donors"):
        typer.echo({"donor_matches": matching.link_donors(con)})
        typer.echo({"state_donor_matches": matching.link_state_donors(con)})
    if what in ("all", "names", "candidates"):
        from .link import candidates
        typer.echo({"candidate_name_matches": candidates.link(con)})
    if what in ("all", "flags"):
        from .link import flags
        typer.echo({"flags": flags.compute(con)})
    if what in ("all", "names", "lobbying"):
        from .link import lobbying
        typer.echo(lobbying.link(con))
    if what in ("all", "context", "facts"):
        from .link import facts
        typer.echo({"grant_facts": facts.build(con)})
        typer.echo({"contract_facts": facts.build_contracts(con)})
    db.rebuild_fts(con)


@app.command("sync-all")
def sync_all(skip_grants: bool = False):
    """Run every sync step then link."""
    from .sources import aec_results, aec_transparency, aph_handbook, austender_ocds, boundaries, party_registry
    con = _con()
    typer.echo(aph_handbook.sync(con))
    typer.echo(party_registry.sync(con))
    if not con.execute("SELECT 1 FROM electorate_boundaries LIMIT 1").fetchone():
        typer.echo(boundaries.sync(con))
    typer.echo(aec_transparency.sync(con))
    from .sources import state_disclosures
    typer.echo(state_disclosures.sync(con))
    from .sources import lobbyists
    typer.echo(lobbyists.sync(con))
    typer.echo(aec_results.sync(con))
    typer.echo(austender_ocds.sync(con))
    if not skip_grants:
        from .sources import grants
        typer.echo(grants.sync(con))
    from .sources import abr_asic
    abr_asic.sync_abr_bulk(con)
    abr_asic.sync_asic(con)
    abr_asic.sync_abn_history(con)
    link("all")


@app.command("stats")
def stats():
    """Row counts and link coverage."""
    con = _con()
    q = lambda s: con.execute(s).fetchone()[0]
    out = {t: q(f"SELECT count(*) FROM {t}") for t in
           ["parliaments", "people", "member_service", "governments", "parties", "party_officials", "company_officers", "endorsements", "grant_awards",
            "grant_opportunities", "contracts", "abr_entities", "asic_companies", "aec_receipts", "aec_names",
            "state_donations", "state_donor_names", "electorate_boundaries", "places", "award_location", "award_member", "name_matches", "election_candidates", "candidate_name_matches", "donor_matches", "state_donor_matches", "lobby_firms", "lobby_lobbyists", "lobby_clients", "entity_lobbying"]}
    out["state_donations_by_jurisdiction"] = dict(con.execute(
        "SELECT jurisdiction, count(*) FROM state_donations GROUP BY jurisdiction ORDER BY jurisdiction").fetchall())
    g = q("SELECT count(*) FROM grant_awards") or 1
    out["grants_with_electorate_%"] = round(100 * q("SELECT count(*) FROM award_location WHERE kind='grant'") / g, 1)
    out["grants_with_abn_record_%"] = round(100 * q("SELECT count(*) FROM grant_awards g JOIN abr_entities e ON e.abn=g.recipient_abn") / g, 1)
    typer.echo(json.dumps(out, indent=1))


@app.command("serve")
def serve(host: str = "127.0.0.1", port: int = 8000, admin: bool = typer.Option(False, help="Enable review buttons")):
    """Run the website."""
    import os
    import uvicorn
    if admin:
        os.environ["RORTSNORT_ADMIN"] = "1"
    uvicorn.run("rortsnort.web.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
