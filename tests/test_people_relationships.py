import sqlite3

from rortsnort.db import init_db
from rortsnort.people import relationships


def test_relationship_search_keeps_source_records_and_former_role():
    with sqlite3.connect(":memory:") as con:
        init_db(con)
        con.execute("INSERT INTO people VALUES ('123', 'MURPHY, Alex John', 'Alex John', 'Murphy', NULL)")
        con.execute("""
            INSERT INTO member_service (phid, chamber, electorate, start_date, end_date)
            VALUES ('123', 'HoR', 'Example', '2010-01-01', '2013-01-01')
        """)
        con.execute("""
            INSERT INTO party_membership (phid, party_name, start_date) VALUES ('123', 'Example Party', '2010-01-01')
        """)
        con.execute("INSERT INTO lobby_firms (org_id, name) VALUES ('firm', 'Example Lobbying')")
        con.execute("""
            INSERT INTO lobby_lobbyists (org_id, name, former_rep, previous_position, cessation_date)
            VALUES ('firm', 'Alex Murphy', 1, 'Ministerial adviser', '2018-05-01')
        """)
        con.execute("""
            INSERT INTO company_officers (acn, person_name, company, body, role, source_url)
            VALUES ('123456789', 'Alex Murphy', 'Example Limited', 'board', 'Director', 'https://example.org/board')
        """)
        con.execute("""
            INSERT INTO aec_donations_made (fy, donor_name, donation_to, value)
            VALUES ('2020-21', 'MURPHY, Alex', 'Example Party', 2000),
                   ('2020-21', 'Alex Murphy Pty Ltd', 'Example Party', 5000)
        """)
        con.execute("""
            INSERT INTO state_donations (jurisdiction, source, donor_name, donor_address, recipient_name, source_url)
            VALUES ('QLD', 'qld_eds', 'Alex Murphy', 'Private address', 'Another Party', 'https://example.org/return')
        """)

        items, more = relationships(con, "Alex Murphy")
        assert not more
        assert sorted(row["kind"] for row in items) == ["board", "donor", "donor", "lobbyist", "mp", "political"]
        assert not any("Private address" in str(row) for row in items)
        assert any(row["source_url"] == "https://example.org/return" for row in items)
        assert any(row["source_url"].endswith("/Parliamentarian/123") for row in items)
        former, _ = relationships(con, kind="former_rep")
        assert len(former) == 1
        assert "Ministerial adviser" in former[0]["evidence"]
        assert "2018-05-01" in former[0]["evidence"]
        assert former[0]["end"] is None
        page, more = relationships(con, kind="donor", limit=1)
        assert len(page) == 1 and more


def test_empty_and_punctuation_only_queries_do_not_list_everyone():
    with sqlite3.connect(":memory:") as con:
        init_db(con)
        for query in ("", "???"):
            assert relationships(con, query) == ([], False)
