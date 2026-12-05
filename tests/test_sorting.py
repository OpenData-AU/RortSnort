"""Server-side grid sorting, contract donor status and the contract government fallback."""
import re
import sqlite3

import pytest

from rortsnort import db
from rortsnort.link import facts
from rortsnort.web import app as webapp


@pytest.fixture
def site(tmp_path, monkeypatch):
    path = tmp_path / "t.sqlite"
    monkeypatch.setattr(db, "DB_PATH", path)
    c = db.connect(path)
    db.init_db(c)
    c.executemany("INSERT INTO governments(id,start_date,end_date,prime_minister,government_group,opposition_group) VALUES(?,?,?,?,?,?)", [
        (36, "2018-08-24", "2022-05-23", "MORRISON, the Hon. Scott John AC", "COALITION", "ALP"),
        (37, "2022-05-23", None, "ALBANESE, the Hon. Anthony Norman", "ALP", "COALITION")])
    c.executemany("INSERT INTO contracts(cn_id,agency,description,value,date_signed,raw_json) VALUES(?,?,?,?,?,'{}')", [
        ("CN1", "Defence", "boats", 300, "2021-01-01"),
        ("CN2", "Health", "masks", 100, "2023-01-01"),
        ("CN3", "Defence", "planes", 200, "2022-01-01")])
    c.executemany("INSERT INTO contract_suppliers(cn_id,name,abn) VALUES(?,?,?)", [
        ("CN1", "Zeta Pty Ltd", "11111111111"), ("CN2", "Alpha Pty Ltd", "22222222222"), ("CN3", "Mid Pty Ltd", "33333333333")])
    # Alpha donated to a party (AEC); Mid has a board member flagged as a possible donor.
    c.execute("INSERT INTO donor_matches(aec_name,abn,entity_name,tier,score,matched_on) VALUES('Alpha','22222222222','Alpha Pty Ltd','high',1,'exact_name')")
    c.execute("INSERT INTO aec_receipts(fy,received_from,recipient_name,receipt_type,value) VALUES('2020-21','Alpha','Party','Donation Received',5000)")
    c.execute("""INSERT INTO company_officers(acn,abn,company,person_name,role,body,aec_donor,aec_donor_detail)
                 VALUES('333333333','33333333333','Mid Pty Ltd','Pat Smith','Director','board','possible','Pat Smith -> Party: $1,000')""")
    # Mid's company also gave in Queensland (state disclosures, matched by name).
    c.execute("INSERT INTO state_donor_matches(donor_name,abn,entity_name,tier,score,matched_on) VALUES('Mid','33333333333','Mid Pty Ltd','high',1,'exact_name')")
    c.execute("INSERT INTO state_donations(jurisdiction,source,direction,donor_name,recipient_name,amount,date_received) VALUES('QLD','qld_eds','received','Mid','Party',500,'2021-02-01')")
    c.execute("INSERT INTO parliaments(pid,name,election_date) VALUES(46,'46th','2019-05-18')")
    c.execute("INSERT INTO award_context(kind,award_id,basis_date,parliament_pid,period) VALUES('contract','CN1','2021-01-01',46,'sitting')")
    c.execute("INSERT INTO award_member(kind,award_id,electorate) VALUES('contract','CN1','Kennedy')")
    c.execute("INSERT INTO entity_lobbying(abn,role,org_id,firm_name,client_name,matched_on) VALUES('11111111111','client',1,'Firm','Zeta','abn')")
    c.commit()
    facts.build_contracts(c)
    c.close()
    webapp._TABLES.clear()
    for f in (webapp._contract_totals, webapp._contract_options):
        f.cache_clear()
    yield path
    webapp._TABLES.clear()


def test_order_by_whitelists_keys_and_directions():
    cols = {"value": ("g.total_value", "desc"), "name": ("g.name", "asc")}
    assert webapp.order_by(cols, "name", None, "value") == ("name", "asc", "g.name ASC NULLS LAST")
    assert webapp.order_by(cols, "name", "desc", "value")[2] == "g.name DESC NULLS LAST"
    # Unknown keys and directions never reach the SQL.
    assert webapp.order_by(cols, "1; DROP TABLE x", "sideways", "value") == ("value", "desc", "g.total_value DESC NULLS LAST")


def test_contract_sort_spans_pages(site):
    page1 = webapp.tender_list(sort="value", direction="asc", size=2)
    page2 = webapp.tender_list(sort="value", direction="asc", page=2, size=2)
    assert [c["cn_id"] for c in page1["items"]] + [c["cn_id"] for c in page2["items"]] == ["CN2", "CN3", "CN1"]
    assert [c["cn_id"] for c in webapp.tender_list(sort="supplier", size=2)["items"]] == ["CN2", "CN3"]


def test_contract_donor_status_and_flag_filters(site):
    by_id = {c["cn_id"]: c for c in webapp.tender_list()["items"]}
    assert by_id["CN2"]["donor_entity"] == "AEC" and by_id["CN2"]["donor_officers"] == []
    assert by_id["CN3"]["donor_entity"] == "Qld" and [o["name"] for o in by_id["CN3"]["donor_officers"]] == ["Pat Smith"]
    assert by_id["CN1"]["donor_entity"] == "" and by_id["CN1"]["donor_officers"] == []
    ids = lambda **f: sorted(c["cn_id"] for c in webapp.tender_list(f)["items"])
    assert ids(flag=["company_donor"]) == ["CN2", "CN3"]
    assert ids(flag=["board_donor"]) == ["CN3"]
    assert ids(flag=["executive_donor"]) == []
    assert ids(flag=["donor"]) == ["CN2", "CN3"]
    assert ids(flag=["lobbyist_client"]) == ["CN1"]
    assert ids(flag=["lobbyist_client", "company_donor"]) == []  # flags combine with AND


def test_contract_filters(site):
    ids = lambda **f: sorted(c["cn_id"] for c in webapp.tender_list(f)["items"])
    assert ids(parliament="46") == ["CN1"]
    assert ids(electorate="Kennedy") == ["CN1"]
    assert ids(date_from="2022-01-01") == ["CN2", "CN3"]
    assert ids(date_to="2022-01-01") == ["CN1", "CN3"]  # inclusive
    assert ids(min_value="150", max_value="250") == ["CN3"]
    assert webapp.tender_list({"agency": "Defence"})["total"]["n"] == 2


def test_contract_government_falls_back_to_signing_date(site):
    # No award_context rows at all: the government still comes from the date signed.
    by_id = {c["cn_id"]: c for c in webapp.tender_list(sort="government", direction="asc")["items"]}
    assert by_id["CN1"]["prime_minister"].startswith("MORRISON") and by_id["CN2"]["government_group"] == "ALP"


def test_sort_headers_link_to_server_sort(site):
    from fastapi.testclient import TestClient
    html = TestClient(webapp.app).get("/tenders?agency=Defence&page=2&sort=supplier&dir=asc").text
    assert re.search(r'<th aria-sort="ascending" data-sort-key="supplier"', html)
    href = re.search(r'data-sort-key="supplier"[^>]*><a class="sort" href="\?([^"]+)"', html).group(1)
    assert "dir=desc" in href and "agency=Defence" in href and "page=" not in href  # flips direction, keeps filters, resets page
    assert "<table data-fixed-order>" in html  # sort.js must not re-sort just the rows on screen
    html = TestClient(webapp.app).get("/tenders?flag=company_donor&flag=board_donor&sort=value").text
    assert "flag=company_donor&amp;flag=board_donor" in html  # repeated filters survive sort and pager links
