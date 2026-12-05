import sqlite3

from rortsnort import db
from rortsnort.link.flags import election_flags
from rortsnort.web.electorates import election_history


def test_grant_flags_use_only_the_results_for_the_seat_and_time():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    db.init_db(con)
    con.executemany(
        "INSERT INTO electorate_results VALUES ('Division',?,?,?,?,?,?,?, 'source')",
        [
            ("VIC", "2022-05-21", "general", "First winner", "Party", 559, 441),
            ("VIC", "2023-04-01", "by-election", "Second winner", "Party", 560, 440),
            ("VIC", "2025-05-03", "general", "Third winner", "Party", 530, 470),
            ("VIC", "2026-05-09", "by-election", "Fourth winner", "Party", 520, 480),
            ("NSW", "2022-05-21", "general", "Different winner", "Party", 610, 390),
        ],
    )
    grants = [
        ("early", "2022-12-31", "VIC"),  # 91 days before the by-election
        ("both", "2023-01-01", "VIC"),  # exactly 90 days before
        ("polling", "2023-04-01", "VIC"),
        ("after", "2023-04-02", "VIC"),
        ("next", "2025-05-02", "VIC"),  # new marginal result is still in the future
        ("continued", "2026-06-01", "VIC"),
        ("elsewhere", "2023-03-31", "NSW"),
        ("before_results", "2022-01-01", "VIC"),
    ]
    con.executemany("INSERT INTO grant_awards(ga_id, approval_date, raw_json) VALUES (?,?,'{}')",
                    [(ga, date) for ga, date, _ in grants])
    con.executemany("INSERT INTO award_location(kind,award_id,electorate,state) VALUES ('grant',?,'Division',?)",
                    [(ga, state) for ga, _, state in grants])
    flags = {(ga, flag): detail for ga, flag, detail in election_flags(con)}
    assert flags.keys() == {
        ("early", "marginal_seat"), ("both", "marginal_seat"), ("both", "near_election"),
        ("polling", "marginal_seat"), ("next", "near_election"), ("continued", "marginal_seat"),
    }
    assert "First recorded as marginal at the 2022-05-21 general" in flags["both", "marginal_seat"]
    assert "2.00 percentage points at the 2026-05-09 by-election" in flags["continued", "marginal_seat"]
    assert "Marginal since the 2025-05-03 general" in flags["continued", "marginal_seat"]
    results = election_history(con, "Division", "VIC")
    assert [(r["status"], r["prior_status"]) for r in results] == [
        ("Marginal", "Marginal"), ("Marginal", "Fairly safe"), ("Fairly safe", "Marginal"), ("Marginal", None),
    ]
    assert "3.00 percentage points at the 2025-05-03 general" in results[0]["prior_marginal_detail"]
