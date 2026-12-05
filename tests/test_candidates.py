import sqlite3

from rortsnort import db
from rortsnort.link import candidates, flags
from rortsnort.sources.aec_results import parse_candidates, parse_first_prefs_candidates

HOUSE_2004 = b"""2004 Federal Election House of Representatives Candidates [12246 8/11/2005 11:07:14 PM]
StateAb,DivisionID,DivisionNm,PartyAb,PartyNm,CandidateID,Surname,GivenNm,SittingMemberFl
NSW,151,Warringah,LP,Liberal,14833,ABBOTT,Tony,#
"""
SENATE_2025 = b"""2025 Federal Election Senate Candidates [Event:31496 Phase:FinalResults]
StateAb,PartyAb,PartyNm,CandidateID,Surname,GivenNm,Elected,HistoricElected
VIC,IND,Independent,40998,ABEYSINGHE,Susantha,N,N
"""
WERRIWA = b"""<html><body><h1>NSW DIVISION - WERRIWA</h1>
<table class="results"><caption>First Preferences Enrolment: 90,726</caption>
<tr><th>Candidate</th><th>Party</th><th>Votes</th></tr>
<tr><td>HAYES, Chris</td><td>Australian Labor Party</td><td>37,286</td></tr>
<tr><td>HEAD, Mike</td><td></td><td>458</td></tr>
<tr><td>......</td><td>Australian Democrats</td><td>0</td></tr>
<tr><td>FORMAL</td><td></td><td>67,129</td></tr>
</table></body></html>"""


def test_candidate_downloads_in_each_format():
    house, = parse_candidates(HOUSE_2004, 12246, "2004-10-09", "general", "House", "u")
    assert (house["division"], house["surname"], house["given_names"], house["elected"]) == ("Warringah", "ABBOTT", "Tony", None)
    senate, = parse_candidates(SENATE_2025, 31496, "2025-05-03", "general", "Senate", "u")
    assert (senate["division"], senate["party_name"], senate["elected"]) == (None, "Independent", 0)
    rows = parse_first_prefs_candidates(WERRIWA, 12426, "2005-03-19", "u")
    assert [(r["division"], r["surname"], r["party_name"]) for r in rows] == [
        ("Werriwa", "HAYES", "Australian Labor Party"), ("Werriwa", "HEAD", None)]


def _db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    db.init_db(con)
    con.executemany(
        "INSERT INTO election_candidates VALUES (1,?, 'general','House','NSW','Seat',?,?,?,NULL,?,0,'u')",
        [("2013-09-07", 1, "WALSH", "Mike", "Party A"), ("2019-05-18", 2, "SMITH", "Jane", "Party B"),
         ("2022-05-21", 3, "ELLISON", "Chris", "Party C")])
    return con


def test_officers_and_lobbyists_match_candidates_by_first_name_and_surname():
    con = _db()
    con.executemany("INSERT INTO company_officers(acn,person_name,role,abn,company,body,former_mp) VALUES ('',?,?,?,?,'board',?)",
                    [("Dr Michael Walsh AM", "Director", "11111111111", "Board Co", ""),
                     ("Chris Ellison", "Director", "22222222222", "Namesake Co", "name_match_only"),
                     ("Michael Walshe", "Director", "33333333333", "Other Co", "")])
    con.execute("INSERT INTO lobby_firms(org_id, name) VALUES ('f','Firm')")
    con.execute("INSERT INTO lobby_lobbyists(org_id, name) VALUES ('f','SMITH, Jane')")
    con.commit()
    assert candidates.link(con) == 3
    matches = {r["name"]: r for r in con.execute("SELECT * FROM candidate_name_matches")}
    assert matches.keys() == {"Dr Michael Walsh AM", "Chris Ellison", "SMITH, Jane"}
    assert matches["SMITH, Jane"]["confidence"] == "possible_weak"
    assert "Mike WALSH: Party A, House Seat NSW, 2013-09-07 general" in matches["Dr Michael Walsh AM"]["detail"]

    con.executemany("INSERT INTO grant_awards(ga_id, recipient_abn, approval_date, total_value, raw_json) VALUES (?,?,?,?,'{}')",
                    [("before", "11111111111", "2012-01-01", 500_000), ("after", "11111111111", "2014-01-01", 500_000),
                     ("small", "11111111111", "2014-01-01", 5_000), ("namesake", "22222222222", "2024-01-01", 500_000)])
    con.commit()
    flags.compute(con)
    flagged = {r[0]: r[1] for r in con.execute("SELECT ga_id, detail FROM grant_flags WHERE flag='candidate_officer'")}
    assert flagged == {"after": "Dr Michael Walsh AM (Director): Party A candidate 2013"}


def test_exclude_universities_filter_applies_to_both_grant_tables():
    from rortsnort.web.app import grant_where
    for facts in (False, True):
        where, args = grant_where({"no_unis": "1"}, facts=facts)
        assert "NOT LIKE '%universit%'" in where and args == []
