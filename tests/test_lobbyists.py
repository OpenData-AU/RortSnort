"""Register of Lobbyists: loading the API's JSON and linking firms/clients to grant recipients."""
import sqlite3

from rortsnort import db
from rortsnort.link import lobbying
from rortsnort.sources import lobbyists


def _con():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    db.init_db(con)
    return con


DATA = {"org1": {
    "summary": {"id": "org1", "displayName": "Acme Advisory Pty Ltd ", "abn": "12 684 183 373", "registeredOn": "2025-07-03T03:06:34Z",
                "dateDeregistered": None, "isDeregistered": False},
    "profile": {
        "summary": {"id": "org1", "displayName": "Acme Advisory Pty Ltd ", "abn": "12 684 183 373", "registeredOn": "2025-07-03T03:06:34Z",
                    "dateDeregistered": None, "isDeregistered": False},
        "lobbyists": [{"displayName": "Jane Citizen", "position": "Director", "isFormerRepresentative": True,
                       "previousPositionOther": "Employed or engaged by a Minister", "cessationDate": "2019-05-29T00:00:00",
                       "datePublished": "2020-03-19T22:41:19Z", "dateDeregistered": None}],
        "clients": [{"displayName": " Big Builder Pty Ltd", "abn": "30 700 604 977", "datePublished": "2026-10-02T05:23:52Z"},
                    {"displayName": "Smalltown Rural Co-op", "abn": None, "datePublished": "2024-01-01T00:00:00Z"}],
        "stakeholders": [{"firstName": "Jane", "lastName": "Citizen", "isBusiness": False, "datePublished": "2025-07-03T03:06:36Z"}]},
    "history": {"clients": [{"displayName": "Big Builder Pty Ltd", "abn": "30700604977", "datePublished": "2026-10-02T05:23:52Z",
                             "dateDeregistered": None},
                            {"displayName": "Old Client Ltd", "abn": "64 127 851 263", "datePublished": "2020-07-12T23:24:04Z",
                             "dateDeregistered": "2022-12-22T22:17:48Z"}]},
}}


def test_load_and_link():
    con = _con()
    assert lobbyists.load(con, DATA) == {"firms": 1, "lobbyists": 1, "clients": 3, "owners": 1}
    f = con.execute("SELECT name, abn FROM lobby_firms").fetchone()
    assert tuple(f) == ("Acme Advisory Pty Ltd", "12684183373")
    p = con.execute("SELECT former_rep, cessation_date, published_on FROM lobby_lobbyists").fetchone()
    assert tuple(p) == (1, "2019-05-29", "2020-03-19")
    assert con.execute("SELECT ended_on FROM lobby_clients WHERE name='Old Client Ltd'").fetchone()[0] == "2022-12-22"

    con.executemany("INSERT INTO entity_names(abn,raw_name,norm_name,origin) VALUES(?,?,?,?)", [
        ("30700604977", "BIG BUILDER PTY LTD", "big builder", "grant_recipient"),
        ("12684183373", "ACME ADVISORY PTY LTD", "acme advisory", "contract_supplier"),
        ("99999999999", "SMALLTOWN RURAL CO-OPERATIVE", "smalltown rural", "grant_recipient"),
        ("88888888888", "SMALLTOWN RURAL CO-OP", "smalltown rural", "grant_recipient"),
        ("", "Smalltown Rural Co-op", "smalltown rural", "grant_recipient")])  # recipients without an ABN never match
    con.commit()
    lobbying.link(con)
    got = {(r["abn"], r["role"], r["matched_on"]) for r in con.execute("SELECT * FROM entity_lobbying")}
    assert ("30700604977", "client", "abn") in got and ("12684183373", "lobbying_firm", "abn") in got
    # a client listed without an ABN matches on its exact normalised name
    assert {a for a, role, how in got if how == "name"} == {"88888888888", "99999999999"}
    assert len(got) == 4  # the ended client has no matching entity


# ------------------------------------------------------------------ browser-exported GrantConnect pages
def test_import_grant_pages(tmp_path, monkeypatch):
    import csv
    from rortsnort.sources import grants
    monkeypatch.setattr(grants, "RAW_DIR", tmp_path)
    con = _con()
    con.execute("INSERT INTO grant_awards(ga_id, value, recipient_name, raw_json) VALUES('GA1', 5, 'Old Name', '{}')")
    con.commit()
    frag = ('<div class="box boxW r9 listInner"><div class="list-desc"><span>GA ID:</span><div class="list-desc-inner">GA1</div></div>'
            '<div class="list-desc"><span>Value (AUD):</span><div class="list-desc-inner">$0.00 Original: $10.00</div></div>'
            '<div class="list-desc"><span>Recipient Name:</span><div class="list-desc-inner">New Name Pty Ltd</div></div></div>')
    p = tmp_path / "grants_show_0001.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ga_id", "uuid", "fetched_at", "html"])
        w.writerow(["GA1", "u-1", "2026-12-05T00:00:00Z", frag])
        w.writerow(["GA2", "u-2", "2026-12-05T00:00:00Z", frag])  # page shows GA1: rejected
    assert grants.import_pages(con, [p]) == {"applied": 1, "mismatched": 1, "errors": 0, "remaining": 0}
    r = con.execute("SELECT value, total_value, recipient_name, detail_fetched_at IS NOT NULL FROM grant_awards").fetchone()
    assert tuple(r) == (10.0, 10.0, "New Name Pty Ltd", 1)
    assert (tmp_path / "grants" / "show" / "GA1.html").exists()


def test_wait_until_unblocked_doubles_then_resumes(monkeypatch):
    import contextlib
    import time
    from rortsnort.sources import grants
    from rortsnort.sources.grants_browser import Blocked
    waits, checks = [], []
    monkeypatch.setattr(time, "sleep", waits.append)

    class FakeBrowser:
        @contextlib.contextmanager
        def session(self):
            checks.append(1)
            if len(checks) <= 2:
                raise Blocked("refused")
            yield self

    grants._wait_until_unblocked(FakeBrowser, 120, 300)
    assert waits == [120, 240, 300] and len(checks) == 3  # 2 min, doubled, capped
