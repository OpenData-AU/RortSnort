"""Final House two-candidate-preferred counts from the AEC Tally Room."""
from __future__ import annotations

import csv
import io
import re
import sqlite3
from collections import defaultdict

from lxml import html

from ..db import RAW_DIR, insert_many, set_state, transaction
from .http import Client

TALLY_ROOM = "https://results.aec.gov.au"
# AEC election-dates.htm and Elections/supplementary_by_elections/
GENERAL = (
    ("2004-10-09", 12246, 150), ("2007-11-24", 13745, 150), ("2010-08-21", 15508, 150),
    ("2013-09-07", 17496, 150), ("2016-07-02", 20499, 150), ("2019-05-18", 24310, 151),
    ("2022-05-21", 27966, 151), ("2025-05-03", 31496, 150),
)
# Polling day, tally-room event ID, division ID.
BY_ELECTIONS = (
    ("2005-03-19", 12426, 153), ("2008-06-28", 13813, 213), ("2008-09-06", 13826, 188),
    ("2008-09-06", 13827, 130), ("2009-12-05", 14357, 108), ("2009-12-05", 14358, 215),
    ("2014-02-08", 17552, 163), ("2015-09-19", 18126, 236), ("2015-12-05", 19402, 137),
    ("2017-12-02", 21364, 135), ("2017-12-16", 21379, 105), ("2018-03-17", 21751, 199),
    ("2018-07-28", 22692, 193), ("2018-07-28", 22693, 240), ("2018-07-28", 22694, 302),
    ("2018-07-28", 22695, 188), ("2018-07-28", 22696, 245), ("2018-10-20", 22844, 152),
    ("2020-07-04", 25820, 117), ("2020-11-28", 25881, 164), ("2023-04-01", 28791, 197),
    ("2023-07-15", 29422, 159), ("2024-03-02", 29778, 210), ("2024-04-13", 29807, 112),
    ("2026-05-09", 31633, 118),
)


def _result(electorate, state, date, kind, candidates, url):
    if len(candidates) != 2:
        raise ValueError(f"Expected two final TCP candidates for {electorate} in {date}")
    winner, runner_up = sorted(candidates, key=lambda c: (c[2], c[3]), reverse=True)
    if runner_up[3] or winner[2] <= 0 or runner_up[2] <= 0:
        raise ValueError(f"Inconsistent final TCP counts for {electorate} in {date}")
    return dict(electorate=electorate, state=state, poll_date=date, event_kind=kind, winner=winner[0],
                party=winner[1], winner_votes=winner[2], runner_up_votes=runner_up[2], source_url=url)


def parse_general(payload: bytes, date: str, url: str) -> list[dict]:
    try:
        contents = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        contents = payload.decode("cp1252")
    stream = io.StringIO(contents)
    if "Two Candidate Preferred By Candidate By Vote Type" not in stream.readline():
        raise ValueError(f"Unexpected AEC TCP download at {url}")
    divisions = defaultdict(list)
    for r in csv.DictReader(stream):
        divisions[(r["DivisionNm"], r["StateAb"])].append(
            (f"{r['Surname']}, {r['GivenNm']}", r["PartyNm"], int(r["TotalVotes"]), r.get("Elected") == "Y"))
    return [_result(seat, state, date, "general", candidates, url)
            for (seat, state), candidates in divisions.items()]


def parse_by_election(payload: bytes, date: str, url: str) -> dict:
    tree = html.fromstring(payload)
    table = tree.find(".//table[@id='tcp']")
    if table is not None:
        caption = " ".join(table.findtext("caption").split())
        seat, state = re.fullmatch(r"Two candidate preferred \(TCP\) for (.+) \(([A-Z]+)\)", caption).groups()
    else:
        table, = tree.xpath("//table[caption[normalize-space(.)='Two Candidate Preferred']]")
        state, seat = tree.xpath("normalize-space(//h1)").split(" DIVISION - ", 1)
        seat = seat.title()
    candidates = []
    for row in table.xpath(".//tr[td]"):
        cells = [" ".join(cell.text_content().split()) for cell in row.findall("td")]
        candidates.append((cells[0], cells[1], int(cells[2].replace(",", "")), cells[-1] == "Elected"))
    return _result(seat, state, date, "by-election", candidates, url)


def sync(con: sqlite3.Connection, *, force: bool = False) -> dict:
    raw = RAW_DIR / "aec_results"
    raw.mkdir(parents=True, exist_ok=True)
    client = Client()
    results = []

    def load(event, url, suffix, parse):
        path = raw / f"{event}.{suffix}"
        if path.exists() and not force:
            return parse(path.read_bytes())
        payload = client.get(url).content
        parsed = parse(payload)
        path.write_bytes(payload)
        return parsed

    try:
        for date, event, count in GENERAL:
            folder = "results" if event == 12246 else "Website"
            url = f"{TALLY_ROOM}/{event}/{folder}/Downloads/HouseTcpByCandidateByVoteTypeDownload-{event}.csv"
            event_results = load(event, url, "csv", lambda payload: parse_general(payload, date, url))
            if len(event_results) != count:
                raise ValueError(f"Expected {count} divisions in {date}, got {len(event_results)}")
            results.extend(event_results)
        for date, event, division in BY_ELECTIONS:
            folder = "" if event == 12426 else "Website/"
            page = "HouseDivisionFirstPrefs" if event <= 19402 else "HouseDivisionPage"
            url = f"{TALLY_ROOM}/{event}/{folder}{page}-{event}-{division}.htm"
            results.append(load(event, url, "html", lambda payload: parse_by_election(payload, date, url)))
    finally:
        client.close()
    with transaction(con):
        insert_many(con, "electorate_results", results, "OR REPLACE")
    set_state(con, "aec_results", max(r["poll_date"] for r in results))
    return {"division_results": len(results), "general_elections": len(GENERAL), "by_elections": len(BY_ELECTIONS)}
