import sqlite3

from rortsnort import db
from rortsnort.web.electorates import funding_summary
from rortsnort.web.leaderboard import grant_totals, rank


def test_rankings_count_each_grant_once_and_keep_electorates_distinct_by_state():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    db.init_db(con)
    con.execute("INSERT INTO electorate_boundary_sets(set_id,effective_from) VALUES ('old','2018-07-01')")
    con.execute("INSERT INTO electorate_boundaries(set_id,electorate,state,geom_wkb) VALUES ('old','Shared','',x'00')")
    con.executemany(
        """INSERT INTO electorate_results(electorate,state,poll_date,event_kind,winner,party,winner_votes,runner_up_votes,source_url)
           VALUES ('Shared',?,?,'general','Winner','Party',2,1,'source')""",
        [("VIC", "2018-07-01"), ("ACT", "2015-01-01")],
    )
    con.executemany("INSERT INTO people(phid,display_name) VALUES (?,?)", [("mp1", "Member"), ("mp2", "Member")])
    con.executemany(
        "INSERT INTO grant_awards(ga_id,recipient_name,total_value,raw_json) VALUES (?,'Recipient',?,'{}')",
        [("GA1", 80), ("GA2", 120), ("GA3", 120), ("GA4", None), ("GA5", 999)],
    )
    con.executemany(
        "INSERT INTO award_location(kind,award_id,electorate,state,boundary_set_id) VALUES ('grant',?,'Shared',?,?)",
        [("GA1", "NSW", "old"), ("GA2", "ACT", None), ("GA3", "ACT", None), ("GA4", "VIC", "old")],
    )
    con.executemany(
        "INSERT INTO award_member(kind,award_id,electorate,phid) VALUES ('grant',?,'Shared',?)",
        [("GA1", "mp1"), ("GA2", "mp1"), ("GA4", "mp2")],
    )

    members, seats = grant_totals(con)
    multi_seat, unknown_value = sorted(members, key=lambda row: -row.count)
    assert (multi_seat.count, multi_seat.value, multi_seat.largest_id) == (2, 200, "GA2")
    assert multi_seat.seats == {("Shared", "VIC"), ("Shared", "ACT")}
    assert (unknown_value.count, unknown_value.value, unknown_value.largest_id) == (1, None, "")
    assert [position for position, _ in rank(members, "largest")] == [1, None]
    assert [position for position, _ in rank(seats, "count")] == [1, 1]
    ranked = [row for _, row in rank(seats, "value")]
    assert [(row.seats, row.value, row.largest_id) for row in ranked] == [
        ({("Shared", "ACT")}, 240, "GA2"), ({("Shared", "VIC")}, 80, "GA1"),
    ]
    assert funding_summary(con, "Shared", "VIC")["grants"] == 2
