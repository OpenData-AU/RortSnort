import sqlite3

import pytest

from rortsnort import db
from rortsnort.link.context import Timeline, alignment
from rortsnort.link.matching import _score_person
from rortsnort.names import normalise, parse_person
from rortsnort.parties import classify, party_group
from rortsnort.sources import grants_parse as gp
from rortsnort.sources.austender_ocds import release_to_rows


# ------------------------------------------------------------------ names / trusts

@pytest.mark.parametrize("raw", [
    "The Trustee for the SMITH FAMILY TRUST",
    "Smith Holdings Pty Ltd ATF Smith Family Trust",
    "SMITH HOLDINGS PTY. LIMITED as trustee for The Smith Family Trust",
    "Smith Family Trust",
    "Smith Family Trust No. 2",
    "Smith Family Trust (Investment Account)",
])
def test_trust_variants_share_trust_name(raw):
    assert normalise(raw).trust_name == "smith family"


def test_trust_kinds_stay_distinct():
    assert normalise("Smith Unit Trust").trust_name != normalise("Smith Family Trust").trust_name


def test_atf_trustee_extracted():
    n = normalise("ABC Pty Ltd ATF Smith Family Trust")
    assert n.trustee == "abc" and n.trust_name == "smith family"


def test_legal_suffixes_and_initialisms():
    assert normalise("Woolworths Group Limited").norm == "woolworths group"
    assert normalise("I.F.P. Holdings Pty Ltd").norm == "ifp holdings"
    assert normalise("Acme Pty. Ltd.").norm == normalise("ACME PROPRIETARY LIMITED").norm


def test_parse_person():
    p = parse_person("DANIEL, Zoe")
    assert p.surname == "daniel" and p.given == ("zoe",)
    p = parse_person("Dr Monique Ryan MP")
    assert p.surname == "ryan" and p.given == ("monique",)


# ------------------------------------------------------------------ person matching

def _p(given, surname):
    return {"given": {given}, "surname": surname}


def test_sole_trader_exact_scores_highest():
    s = _score_person(_p("zoe", "daniel"), "zoe daniel", ["zoe", "daniel"], True)
    assert s[0] == "sole_trader_exact"


def test_company_containing_full_name():
    s = _score_person(_p("zoe", "daniel"), "zoe daniel consulting", ["zoe", "daniel", "consulting"], False)
    assert s[0] == "exact_full"


def test_surname_only_does_not_match():
    assert _score_person(_p("zoe", "daniel"), "daniel holdings", ["daniel", "holdings"], False) is None


def test_common_surname_penalised():
    rare = _score_person(_p("zoe", "daniel"), "zoe daniel consulting", ["zoe", "daniel", "consulting"], False)[1]
    common = _score_person(_p("john", "smith"), "john smith consulting", ["john", "smith", "consulting"], False)[1]
    assert common < rare


# ------------------------------------------------------------------ parties

@pytest.mark.parametrize("name,group", [
    ("Australian Labor Party (ACT Branch)", "ALP"),
    ("Liberal National Party of Queensland", "COALITION"),
    ("National Party of Australia - N.S.W.", "COALITION"),
    ("Liberal Party of Australia, NSW Division", "COALITION"),
    ("The Greens NSW", "GRN"),
    ("Independent", "IND"),
    ("Democratic Labor Party", "OTHER"),
    ("Katter's Australian Party", "KAP"),
])
def test_party_groups(name, group):
    assert party_group(name) == group


# ------------------------------------------------------------------ timeline

@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    db.init_db(c)
    c.executemany("INSERT INTO parliaments(pid,name,election_date,dissolution_date,end_date) VALUES(?,?,?,?,?)", [
        (46, "46th", "2019-05-18", "2022-04-11", "2022-05-20"),
        (47, "47th", "2022-05-21", "2025-03-28", "2025-05-02"),
        (48, "48th", "2025-05-03", None, None)])
    c.executemany("INSERT INTO governments(start_date,end_date,prime_minister,government_group,opposition_group) VALUES(?,?,?,?,?)", [
        ("2018-08-24", "2022-05-23", "MORRISON", "COALITION", "ALP"),
        ("2022-05-23", None, "ALBANESE", "ALP", "COALITION")])
    return c


def test_parliament_and_caretaker(con):
    tl = Timeline(con)
    assert tl.parliament("2022-05-21") == (47, "sitting")      # election day starts new parliament
    assert tl.parliament("2022-04-20") == (46, "caretaker")    # after dissolution, before election
    assert tl.parliament("2021-01-01") == (46, "sitting")
    assert tl.parliament("2026-01-01") == (48, "sitting")


def test_alignment_flips_on_change_of_government(con):
    tl = Timeline(con)
    assert alignment("ALP", tl.government("2022-05-01")) == "opposition"
    assert alignment("ALP", tl.government("2022-06-01")) == "government"
    assert alignment("IND", tl.government("2022-06-01")) == "crossbench"


# ------------------------------------------------------------------ grants parsing

def test_export_header_mapping():
    csv = ("GA ID,Agency,Category,GO ID,Approval Date,Publish Date,Start Date,End Date,Value (AUD),"
           "Recipient Name,Recipient ABN,Recipient Suburb,Recipient Postcode,Recipient State,Purpose,Selection Process\n"
           "GA603649,Dept of X,Sport,GO1234,12-Mar-2024,15/03/2024,01-Apr-2024,30-Jun-2025,\"$1,234.50\","
           "Acme Pty Ltd,12 345 678 901,Bendigo,3550,VIC,Build a thing,Open Competitive\n")
    recs, hmap, _ = gp.read_export(csv.encode())
    r = recs[0]
    assert r["ga_id"] == "GA603649" and r["value"] == 1234.5 and r["recipient_abn"] == "12345678901"
    assert r["approval_date"] == "2024-03-12" and r["publish_date"] == "2024-03-15"
    assert r["recipient_postcode"] == "3550" and r["go_id"] == "GO1234"


def test_combined_location_column():
    csv = "GA ID,Recipient Location\nGA1,\"Bendigo, VIC, 3550\"\n"
    r = gp.read_export(csv.encode())[0][0]
    assert (r["recipient_suburb"], r["recipient_state"], r["recipient_postcode"]) == ("Bendigo", "VIC", "3550")


def test_show_page_label_values():
    html = """<div class="list-desc"><span>GA ID:</span><div class="list-desc-inner">GA603649</div></div>
              <div class="list-desc"><span>Recipient Name:</span><div class="list-desc-inner">Acme Pty Ltd</div></div>
              <div class="list-desc"><span>Value (AUD):</span><div class="list-desc-inner">$50,000.00</div></div>
              <a href="/Go/Show/019e7d62-6f82-40a0-9be3-19991c12c45d">GO</a>"""
    rec = gp.show_page_to_record(html)
    assert rec["ga_id"] == "GA603649" and rec["recipient_name"] == "Acme Pty Ltd" and rec["value"] == 50000
    assert gp.list_result_links(html) == [("Go", "019e7d62-6f82-40a0-9be3-19991c12c45d")]


# ------------------------------------------------------------------ OCDS

def test_ocds_release_mapping():
    rel = {"ocid": "prod-1", "id": "r1", "date": "2026-11-25T23:50:34Z", "tag": ["contract"],
           "parties": [{"id": "s1", "name": "ACME P/L", "additionalIdentifiers": [{"id": "98129885838", "scheme": "AU-ABN"}],
                        "address": {"locality": "CANBERRA", "region": "ACT", "postalCode": "2601"}, "roles": ["supplier"]},
                       {"id": "a1", "name": "Dept", "roles": ["procuringEntity"]}],
           "awards": [{"id": "CN1-x", "suppliers": [{"id": "s1", "name": "ACME P/L"}]}],
           "contracts": [{"id": "CN1", "awardID": "CN1-x", "dateSigned": "2026-11-25T23:50:34Z",
                          "period": {"startDate": "1900-01-01T00:00:00Z"}, "value": {"amount": "123.45"}}]}
    [(row, sups)] = release_to_rows(rel)
    assert row["cn_id"] == "CN1" and row["value"] == 123.45 and row["start_date"] is None and row["agency"] == "Dept"
    assert sups[0]["abn"] == "98129885838" and sups[0]["postcode"] == "2601"


# ------------------------------------------------------------------ grant variations are deltas

def test_variations_are_deltas_and_never_overwrite_original(con):
    from rortsnort.sources.grants import recompute_totals, upsert_award
    base = {"ga_id": "GA1", "value": 1000.0, "approval_date": "2020-01-01", "publish_date": "2020-01-05", "recipient_name": "X"}
    # variation arrives before its base row, then another after
    upsert_award(con, {"ga_id": "GA1-V1", "value": 500.0, "publish_date": "2020-06-01", "variation_reason": "more"}, {})
    upsert_award(con, base, {})
    upsert_award(con, {"ga_id": "GA1-V2", "value": -200.0, "publish_date": "2021-01-01", "approval_date": "2021-01-01"}, {})
    recompute_totals(con)
    r = con.execute("SELECT value, variation_value, total_value, approval_date FROM grant_awards WHERE ga_id='GA1'").fetchone()
    assert (r[0], r[1], r[2], r[3]) == (1000.0, 300.0, 1300.0, "2020-01-01")


# ------------------------------------------------------------------ party officials seed

def test_seed_keeps_repeat_terms_and_aec_upsert(tmp_path, monkeypatch):
    from rortsnort.sources import party_registry
    seed = tmp_path / "party_officials.csv"
    seed.write_text("party,branch,role,person_name,start_date,end_date,source_url,notes\n"
                    "Liberal Party of Australia (Victorian Division),VIC,parliamentary_leader,Jeff Kennett,1982-10-26,1989-05-23,,\n"
                    "Liberal Party of Australia (Victorian Division),VIC,parliamentary_leader,Jeff Kennett,1991-04-23,1999-10-26,,\n")
    monkeypatch.setattr(party_registry, "SEED_DIR", tmp_path)
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    db.init_db(c)
    assert party_registry.load_seed(c) == 2
    assert c.execute("SELECT count(*) FROM party_officials WHERE person_name='Jeff Kennett'").fetchone()[0] == 2
    party_registry._record(c, "Some Party", "registered_officer", "Jane", "Doe", "2026-01-01", "u")
    party_registry._record(c, "Some Party", "registered_officer", "Jane", "Doe", "2026-02-01", "u")
    assert c.execute("SELECT count(*), max(last_seen) FROM party_officials WHERE source='aec_register'").fetchone()[:] == (1, "2026-02-01")


def test_party_officials_unique_migration():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE party_officials (id INTEGER PRIMARY KEY, party_name TEXT NOT NULL, party_id INTEGER, branch TEXT, "
              "role TEXT NOT NULL, person_name TEXT NOT NULL, given_names TEXT, surname TEXT, start_date TEXT, end_date TEXT, "
              "source TEXT NOT NULL, source_url TEXT, first_seen TEXT, last_seen TEXT, UNIQUE (party_name, role, person_name, source))")
    c.execute("INSERT INTO party_officials(id,party_name,role,person_name,source) VALUES(7,'P','president','A B','seed_csv')")
    db.init_db(c)
    assert "UNIQUE" not in c.execute("SELECT sql FROM sqlite_master WHERE name='party_officials'").fetchone()[0]
    assert c.execute("SELECT id FROM party_officials").fetchone()[0] == 7
    c.execute("INSERT INTO party_officials(party_name,role,person_name,source,start_date) VALUES('P','president','A B','seed_csv','2000-01-01')")


# ------------------------------------------------------------------ grant delivery location

def test_export_delivery_columns():
    csv = ("GA ID,Recipient Suburb,Recipient Postcode,Recipient State/Territory,Delivery Postcode,Delivery State/Territory\n"
           "GA1,BLACKTOWN,2148,NSW,6036,WA\n")
    r = gp.read_export(csv.encode())[0][0]
    assert (r["recipient_postcode"], r["recipient_state"]) == ("2148", "NSW")
    assert (r["delivery_postcode"], r["delivery_state"], r["activity_location"]) == ("6036", "WA", "WA 6036")


def test_show_page_delivery_section_not_dropped():
    html = """<div class="list-desc"><span>GA ID:</span><div class="list-desc-inner">GA1</div></div>
      <div class="list-desc"><span><h2>Grant Recipient Location</h2></span></div>
      <div class="list-desc"><span>Suburb:</span><div class="list-desc-inner">HOME HILL</div></div>
      <div class="list-desc"><span>Postcode:</span><div class="list-desc-inner">4806</div></div>
      <div class="list-desc"><span>State/Territory:</span><div class="list-desc-inner">QLD</div></div>
      <div class="list-desc"><span>Country:</span><div class="list-desc-inner">AUSTRALIA</div></div>
      <div class="list-desc"><span><h2>Grant Delivery Location</h2></span></div>
      <div class="list-desc"><span>State/Territory:</span><div class="list-desc-inner">WA</div></div>
      <div class="list-desc"><span>Postcode:</span><div class="list-desc-inner">6036</div></div>
      <div class="list-desc"><span>Country:</span><div class="list-desc-inner">AUSTRALIA</div></div>"""
    r = gp.show_page_to_record(html)
    assert (r["recipient_suburb"], r["recipient_postcode"], r["recipient_state"]) == ("HOME HILL", "4806", "QLD")
    assert (r["delivery_postcode"], r["delivery_state"]) == ("6036", "WA")
    assert r["recipient_country"] == "AUSTRALIA"


class _FakeLocator:
    """Electorate = 'E<postcode>' (suburb ignored), so tests can see which address was used."""
    def locate(self, d, suburb, postcode, state):
        if not postcode or postcode == "0000":
            return None
        return {"boundary_set_id": "s", "electorate": f"E{postcode}", "method": "suburb_postcode" if suburb else "postcode",
                "confidence": 1.0, "alternatives_json": None}


@pytest.mark.parametrize("grant, electorate, method", [
    # delivered elsewhere: the delivery postcode wins
    (dict(recipient_suburb="BLACKTOWN", recipient_postcode="2148", recipient_state="NSW",
          delivery_postcode="6036", delivery_state="WA"), "E6036", "delivery_postcode"),
    # delivered at the recipient's postcode: use the recipient's fuller address
    (dict(recipient_suburb="BLACKTOWN", recipient_postcode="2148", recipient_state="NSW",
          delivery_postcode="2148", delivery_state="NSW"), "E2148", "suburb_postcode"),
    # older rows only have the free-text activity location
    (dict(recipient_postcode="2148", recipient_state="NSW", activity_location="WA 6036"), "E6036", "delivery_postcode"),
    # no delivery location: fall back to the recipient
    (dict(recipient_suburb="BLACKTOWN", recipient_postcode="2148", recipient_state="NSW"), "E2148", "recipient_suburb_postcode"),
    # delivery postcode that can't be placed: fall back to the recipient
    (dict(recipient_postcode="2148", recipient_state="NSW", delivery_postcode="0000", delivery_state="NSW"), "E2148", "recipient_postcode"),
    # delivered in another state with no postcode: the recipient's electorate would be wrong
    (dict(recipient_postcode="2148", recipient_state="NSW", delivery_state="WA"), None, None),
])
def test_locate_grant_prefers_delivery_location(grant, electorate, method):
    from rortsnort.link.context import locate_grant
    hit = locate_grant(_FakeLocator(), "2024-01-01", grant)
    assert (hit and hit["electorate"], hit and hit["method"]) == (electorate, method)
