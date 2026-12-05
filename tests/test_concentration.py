import sqlite3

from rortsnort.db import init_db
from rortsnort.web import concentration


def test_concentration_counts_each_contract_once_and_excludes_withdrawn(monkeypatch):
    db_conn = sqlite3.connect(":memory:")
    init_db(db_conn)
    monkeypatch.setattr(concentration, "CUTS", (1, 2))
    db_conn.executemany(
        "INSERT INTO contracts (cn_id, value, withdrawn, raw_json) VALUES (?, ?, ?, '{}')",
        [("CN1", 60, 0), ("CN2", 30, 0), ("CN3", None, 0), ("CN4", 900, 1), ("CN5", 800, 0)],
    )
    db_conn.executemany(
        "INSERT INTO contract_suppliers (cn_id, name, abn) VALUES (?, ?, ?)",
        [
            ("CN1", "A", "11111111111"),
            ("CN1", "A as published elsewhere", "11111111111"),
            ("CN1", "B", "22222222222"),
            ("CN2", "B", "22222222222"),
            ("CN3", "A", "11111111111"),
            ("CN4", "C", "33333333333"),
            ("CN5", "Missing ABN", None),
        ],
    )
    db_conn.executemany(
        "INSERT INTO grant_awards (ga_id, recipient_abn, total_value, raw_json) VALUES (?, ?, ?, '{}')",
        [("GA1", "11111111111", 10), ("GA2", "11111111111", 20), ("GA3", "22222222222", 70)],
    )
    stats = concentration.award_concentration(db_conn)
    contracts, grants = stats["Contracts"], stats["Grants"]
    assert contracts["count"]["total"] == 3
    assert contracts["count"]["shares"] == {1: 200 / 3, 2: 100}
    assert contracts["count"]["reach_80"] == 2
    assert contracts["value"]["total"] == 90
    assert contracts["value"]["shares"] == {1: 100, 2: 100}
    assert contracts["value"]["reach_80"] == 1
    assert grants["count"]["shares"][1] == 200 / 3
    assert grants["value"]["shares"][1] == 70
