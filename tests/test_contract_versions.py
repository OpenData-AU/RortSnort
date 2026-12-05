"""AusTender contract versions: newest amendment wins on shared timestamps; joined-digit values are corrected."""
import itertools
import sqlite3

import pytest

from rortsnort import db
from rortsnort.sources.austender_ocds import _store


def rel(cn, version, amount, date="2023-04-27T08:08:01Z", status="active"):
    contract = {"id": cn, "awardID": f"{cn}-x", "dateSigned": "2018-04-16T06:42:44Z", "value": {"amount": f"{amount:.2f}"},
                "status": status, "amendments": [{"id": f"{cn}-A{version}"}] if version else []}
    return {"ocid": "prod-1", "id": f"r-{cn}-{version}", "date": date, "tag": ["contractAmendment"],
            "parties": [{"id": "s1", "name": "Gilbert and Tobin", "roles": ["supplier"]},
                        {"id": "a1", "name": "Department of the Treasury", "roles": ["procuringEntity"]}],
            "awards": [{"id": f"{cn}-x", "suppliers": [{"id": "s1", "name": "Gilbert and Tobin"}]}],
            "contracts": [contract]}


# CN3497785 as AusTender publishes it: the cancellation (A3) joins A1's and A2's digits.
HISTORY = [rel("CN1", 0, 109500, date="2018-04-16T06:42:44Z"), rel("CN1", 1, 121149), rel("CN1", 2, 136502),
           rel("CN1", 3, 121149136502, status="cancelled")]


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    db.init_db(c)
    return c


def held(con, cn="CN1"):
    return dict(con.execute("SELECT version, value, published_value, value_note, status FROM contracts WHERE cn_id=?", (cn,)).fetchone())


@pytest.mark.parametrize("order", list(itertools.permutations(range(4))))
def test_cancelled_amendment_leaves_contract_at_previous_version_in_any_order(con, order):
    for i in order:
        _store(con, HISTORY[i])
    h = held(con)
    assert h["version"] == 3 and h["published_value"] == 121149136502  # A3 is still the version held
    assert h["value"] == 136502 and h["status"] == "active"  # but only A3 was withdrawn
    assert "A3 ($121,149,136,502.00) as cancelled" in h["value_note"] and "A2's $136,502.00" in h["value_note"]


JOINED_ACTIVE = [rel("CN5", 0, 58000, date="2018-01-01T00:00:00Z"), rel("CN5", 1, 123000), rel("CN5", 2, 198000),
                 rel("CN5", 3, 123000198000)]


@pytest.mark.parametrize("order", list(itertools.permutations(range(4))))
def test_joined_digits_on_an_active_amendment_are_corrected(con, order):
    for i in order:
        _store(con, JOINED_ACTIVE[i])
    h = held(con, "CN5")
    assert h["value"] == 198000 and h["status"] == "active"
    assert "A1 ($123,000.00) and A2 ($198,000.00) with their digits run together" in h["value_note"]


def test_withdrawn_notice_counts_for_nothing(con):
    # CN3594034: a single cancelled original notice with a keying error, gone from the AusTender website.
    _store(con, rel("CN6", 0, 38_815_999_999.99, date="2019-05-23T04:47:01Z", status="cancelled"))
    h = held(con, "CN6")
    assert h["value"] is None and h["status"] == "cancelled" and h["published_value"] == 38_815_999_999.99
    assert "withdrew it" in h["value_note"]
    assert con.execute("SELECT sum(value) FROM contracts").fetchone()[0] is None


def test_every_version_cancelled_is_withdrawn(con):
    for v in range(3):
        _store(con, rel("CN7", v, 832_700_000, status="cancelled"))
    h = held(con, "CN7")
    assert h["value"] is None and "withdrew it" in h["value_note"]


def test_cancelled_amendment_without_history_counts_for_nothing_until_fetched(con):
    _store(con, rel("CN8", 4, 2_271_426_183.34, status="cancelled"))
    assert held(con, "CN8")["value"] is None and "haven't been fetched" in held(con, "CN8")["value_note"]
    _store(con, rel("CN8", 3, 2_160_740.34, date="2023-04-26T00:00:00Z"))
    assert held(con, "CN8")["value"] == 2_160_740.34


def test_shared_timestamp_keeps_highest_amendment_not_last_arrival(con):
    # A99 arrives after A152 with the same release date (the April 2023 republish): A152 stays held.
    for v, amount in [(1, 10_000), (152, 57_852_742), (99, 53_822_833)]:
        _store(con, rel("CN2", v, amount))
    h = held(con, "CN2")
    assert (h["version"], h["value"], h["value_note"]) == (152, 57_852_742, None)


def test_ordinary_increases_are_not_flagged(con):
    for v, amount in [(0, 100_000), (1, 200_000), (2, 1_200_000), (3, 100_000_200_001)]:
        _store(con, rel("CN3", v, amount))
    h = held(con, "CN3")
    # 100000200001 isn't two earlier values joined (100000 + 200001), so it is kept as published
    assert h["value"] == 100_000_200_001 and h["value_note"] is None


def test_rows_from_before_versions_were_recorded_still_compare_by_amendment(con):
    _store(con, rel("CN4", 7, 3_188_355.86))
    con.execute("UPDATE contracts SET version = NULL WHERE cn_id='CN4'")  # as stored by the old importer
    _store(con, rel("CN4", 5, 2_271_426_183.34, status="cancelled"))
    assert held(con, "CN4")["value"] == 3_188_355.86


class FakeClient:
    def __init__(self, data):
        self.data = data

    def get(self, url):
        data = self.data
        return type("R", (), {"json": lambda self: data})()


def test_fetched_history_is_saved_and_replays_to_the_same_result(con, tmp_path, monkeypatch):
    from rortsnort.sources import austender_ocds as a
    monkeypatch.setattr(a, "RAW", tmp_path)
    a.fetch_history(FakeClient({"releases": HISTORY}), con, "CN1")
    saved = a.saved_responses(tmp_path)
    assert len(saved) == 1 and saved[0].parent.name == "CN1" and saved[0].name.endswith(".json.gz")
    first = held(con)

    fresh = sqlite3.connect(":memory:")
    fresh.row_factory = sqlite3.Row
    db.init_db(fresh)
    assert a.replay(fresh, tmp_path) == {"files": 1, "releases": 4}
    assert held(fresh) == first and first["value"] == 136502
    assert fresh.execute("SELECT count(*) FROM contract_versions").fetchone()[0] == 4


def test_contract_list_hides_withdrawn_unless_filtered():
    from rortsnort.web.app import contract_where
    assert contract_where({})[0].startswith("f.withdrawn = 0")
    assert contract_where({"withdrawn": "include"})[0].startswith("1=1")
    assert contract_where({"withdrawn": "only"})[0].startswith("f.withdrawn = 1")
