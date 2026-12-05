"""Offline tests for the state and territory disclosure parsers and loader."""
import sqlite3

from rortsnort import db
from rortsnort.link import matching
from rortsnort.sources import nsw_efa, state_disclosures as sd
from rortsnort.sources.powerpages import value


def _con():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    db.init_db(con)
    return con


# ------------------------------------------------------------------ Power Pages values

def test_powerpages_dates_follow_portal_display_format():
    wa = {"Type": "System.DateTime", "Value": "/Date(1795708800000)/", "DisplayValue": "11/26/2026"}
    vic = {"Type": "System.DateTime", "Value": "/Date(1796900000000)/", "DisplayValue": "11/12/2026"}
    assert value(wa, "%m/%d/%Y") == "2026-11-26"
    assert value(vic, "%d/%m/%Y") == "2026-12-11"


def test_powerpages_money_lookup_and_option_values():
    assert value({"Type": "Microsoft.Xrm.Sdk.Money", "Value": {"Value": 5000.0, "ExtensionData": None}}) == 5000.0
    assert value({"Type": "Microsoft.Xrm.Sdk.EntityReference", "Value": {"Id": "x", "LogicalName": "account", "Name": "Liberal Party WA"},
                  "DisplayValue": "Liberal Party WA"}) == "Liberal Party WA"
    assert value({"Type": "Microsoft.Xrm.Sdk.OptionSetValue", "Value": {"Value": 5648, "ExtensionData": None},
                  "DisplayValue": "Gift"}) == "Gift"


# ------------------------------------------------------------------ NSW

NSW_TAB = """<span><table id="reportingDonationsReceivedTbl"><thead><tr><th>Date</th><th>Donation From</th>
<th>Entity Business Number</th><th>Amount/Value</th><th>Disclosure Id</th></tr></thead><tbody>
<tr><td>15/09/2023</td><td>Acme Pty Ltd</td><td>12 345 678 901</td><td>1,500</td><td>134748</td></tr>
</tbody></table></span>"""


def test_nsw_parse_tab_and_rows(tmp_path, monkeypatch):
    rows = nsw_efa.parse_tab(NSW_TAB, nsw_efa.TAB_RECEIVED)
    assert rows == [{"Date": "15/09/2023", "Donation From": "Acme Pty Ltd", "Entity Business Number": "12 345 678 901",
                     "Amount/Value": "1,500", "Disclosure Id": "134748"}]
    monkeypatch.setattr(nsw_efa, "CACHE", tmp_path)
    (tmp_path / "2023-2024").mkdir()
    st = {"do_id": "a0Tx", "name": "Jane Citizen", "type": "Elected Member", "event": "Coolamon Shire Council 2021 Local Government Election",
          "electorate": "Coolamon Council", "party": ""}
    import json
    (tmp_path / "2023-2024" / "a0Tx.json").write_text(json.dumps({"stakeholder": st, "tab": nsw_efa.TAB_RECEIVED, "rows": rows}))
    (r,) = nsw_efa.rows()
    assert r["donor_abn"] == "12345678901" and r["amount"] == 1500.0 and r["date_made"] == "2023-09-15"
    assert r["level"] == "local" and r["recipient_name"] == "Jane Citizen" and r["period"] == "2023-2024"


# ------------------------------------------------------------------ NT

NT_PAGE = """<!-- https://ntec.nt.gov.au/financial-disclosure/published-annual-returns/2024-2025-annual-returns-gifts -->
<html><body><main><h1>2024-2025 annual returns - gifts</h1>
<h2>Political Parties</h2>
<h3>Political Parties - Return summaries</h3>
<table><tr><th>Name</th><th>Total value of donations received</th><th>Number of donors</th></tr>
<tr><td>Country Liberal Party</td><td>$556,970</td><td>118</td></tr></table>
<h3>Political Parties - Gifts received over the threshold in the disclosure period</h3>
<h4>Country Liberal Party of the Northern Territory - Gifts received over the threshold in the disclosure period</h4>
<table><tbody><tr><td>Received from</td><td>Address</td><td>Amount</td></tr>
<tr><td>Barden Investments Pty Ltd</td><td>170 Doris Rd<br>BERRY SPRINGS NT 0838</td><td>$2,500.00</td></tr>
<tr><td>Totals</td><td></td><td>$2,500.00</td></tr></tbody></table>
<h2>Donors (Organisation)</h2>
<h3>Donors (Organisation) - Donations made to political parties</h3>
<h4>NT Airports - Donations made to political parties</h4>
<table><thead><tr><th>Name</th><th>Date</th><th>Amount</th></tr></thead>
<tbody><tr><td>Australian Labor Party NT Branch</td><td>12/08/2024</td><td>$3,000.00</td></tr></tbody></table>
</main></body></html>"""


def test_nt_rows(tmp_path):
    p = tmp_path / "page.html"
    p.write_text(NT_PAGE)
    rows = list(sd.nt_rows([p]))
    assert len(rows) == 2
    rec, made = rows
    assert rec["direction"] == "received" and rec["donor_name"] == "Barden Investments Pty Ltd"
    assert rec["recipient_name"] == "Country Liberal Party of the Northern Territory"
    assert rec["donor_address"] == "170 Doris Rd BERRY SPRINGS NT 0838" and rec["amount"] == 2500.0 and rec["period"] == "2024-25"
    assert made["direction"] == "made" and made["donor_name"] == "NT Airports" and made["date_made"] == "2024-08-12"


# ------------------------------------------------------------------ loader + matching

def test_replace_source_resolves_parties_and_matches_donors(tmp_path):
    con = _con()
    qld = tmp_path / "q.csv"
    qld.write_text('Donor,Recipient,Election,Date Gift Made,Gift value,Political donation,Electoral committee,Name of electoral committee\n'
                   '"Acme Pty Ltd","Australian Labor Party (State of Queensland)","",01-12-2025,3000.00,"Yes",No,\n')
    assert sd.replace_source(con, "qld_eds", sd.qld_rows({"state": qld})) == 1
    r = con.execute("SELECT d.period, d.date_made, p.coalition_group FROM state_donations d "
                    "JOIN parties p ON p.party_id=d.recipient_party_id").fetchone()
    assert tuple(r) == ("2025-26", "2025-12-01", "ALP")
    assert sd.replace_source(con, "qld_eds", sd.qld_rows({"state": qld})) == 1  # reload replaces, not appends
    assert con.execute("SELECT count(*) FROM state_donations").fetchone()[0] == 1

    assert sd.build_names(con) == 1
    con.execute("INSERT INTO entity_names(abn,raw_name,norm_name,origin) VALUES('11111111111','ACME PTY. LTD.','acme','grant_recipient')")
    con.commit()
    assert matching.link_state_donors(con) == 1
    m = con.execute("SELECT donor_name, abn, tier, matched_on FROM state_donor_matches").fetchone()
    assert tuple(m) == ("Acme Pty Ltd", "11111111111", "high", "exact_name")
