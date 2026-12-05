"""Grant Delivery Location from GrantConnect Show pages (index-grants) and the dashboard export."""
import sqlite3

import pytest

from rortsnort import db
from rortsnort.sources import grants_parse as gp
from rortsnort.sources.grants import apply_detail, upsert_award


def item(label, value):
    return f'<div class="list-desc"><span>{label}:</span> <div class="list-desc-inner">\n\t{value}\n\t</div></div>'


def show_page(delivery_state, delivery_postcode, delivery_country="AUSTRALIA"):
    return ("<html><body>"
            + item("GA ID", "GA1") + item("Agency", "Attorney-General's Department") + item("Value (AUD)", "$3,524.00")
            + '<div class="list-desc"><span><h2>Grant Recipient Location</h2></span></div>'
            + item("Suburb", "n/a") + item("Postcode", "2600") + item("State/Territory", "ACT") + item("Country", "AUSTRALIA")
            + '<div class="list-desc"><span><h2>Grant Delivery Location</h2></span></div>'
            + item("State/Territory", delivery_state) + item("Postcode", delivery_postcode) + item("Country", delivery_country)
            + "</body></html>")


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    db.init_db(c)
    return c


def award(con, ga="GA1"):
    return dict(con.execute("SELECT * FROM grant_awards WHERE ga_id=?", (ga,)).fetchone())


def test_show_page_reads_delivery_location_separately_from_recipient():
    rec = gp.show_page_to_record(show_page("WA", "6102"))
    assert (rec["delivery_state"], rec["delivery_postcode"], rec["delivery_country"]) == ("WA", "6102", "AUSTRALIA")
    assert (rec["recipient_state"], rec["recipient_postcode"]) == ("ACT", "2600")


def test_blank_delivery_postcode_clears_one_carried_over(con):
    # The export (or an older page) placed the grant at the recipient's address, ACT 2600.
    upsert_award(con, {"ga_id": "GA1", "activity_location": "ACT 2600", "delivery_state": "ACT", "delivery_postcode": "2600"}, {})
    con.commit()
    apply_detail(con, "GA1", None, show_page("VIC", ""))  # delivered in VIC, no postcode published
    a = award(con)
    assert (a["delivery_state"], a["delivery_postcode"], a["delivery_country"]) == ("VIC", None, "AUSTRALIA")
    assert a["activity_location"] == "VIC" and a["recipient_postcode"] == "2600"


def test_page_without_delivery_section_keeps_what_is_held(con):
    upsert_award(con, {"ga_id": "GA1", "delivery_state": "NSW", "delivery_postcode": "2148"}, {})
    con.commit()
    html = show_page("X", "0").split('<div class="list-desc"><span><h2>Grant Delivery')[0] + "</body></html>"
    apply_detail(con, "GA1", None, html)
    assert (award(con)["delivery_state"], award(con)["delivery_postcode"]) == ("NSW", "2148")


def test_export_columns_map_delivery_country():
    headers = ["03. Grant Award ID", "34. Recipient Country", "35. Delivery Postcode", "36. Delivery State/Territory",
               "37. Delivery Country"]
    hmap = gp.build_header_map(headers)
    rec = gp.map_row(dict(zip(headers, ["GA1", "AUSTRALIA", "", "VIC", "AUSTRALIA"])), hmap)
    assert (rec["delivery_state"], rec["delivery_postcode"], rec["delivery_country"]) == ("VIC", None, "AUSTRALIA")
    assert rec["recipient_country"] == "AUSTRALIA" and rec["_delivery_given"]
