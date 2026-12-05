"""Regenerate the optional CSV and JSON seed exports from the public transcriptions."""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rortsnort import curated, db, officer_flags  # noqa: E402
from rortsnort.db import SEED_DIR  # noqa: E402
from rortsnort.names import normalise  # noqa: E402

RETRIEVED = "2026-12-03"
party_rows = curated.read("party_officials")
officers = curated.read("company_officers")
supporters = curated.read("coal_australia_supporters")
COMPANIES = curated.read("organisations")
con = db.connect()
db.init_db(con)
officer_flags.annotate(con, officers + supporters)
SEED_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------------ company-level donations
ALIASES = {
    "Breakthrough T1D": ["Breakthrough T1D Australia", "JDRF Australia"],
    "RSL Care RDNS Limited": ["Bolton Clarke", "RSL Care Limited"],
    "Serendipity (WA) Pty Ltd": ["Advanced Personnel Management"],
    "BHP Group Limited": ["BHP Billiton Limited", "BHP Billiton Ltd", "BHP Limited", "BHP Group"],
    "Woolworths Group Limited": ["Woolworths Limited", "Woolworths Ltd"],
    "Fortescue Ltd": ["Fortescue Metals Group Ltd", "Fortescue Metals Group Limited", "Fortescue Metals Group"],
    "IGO Limited": ["Independence Group NL"],
    "PLS Group Limited": ["Pilbara Minerals Limited", "Pilbara Minerals Ltd"],
    "Hancock Prospecting Pty Limited": ["Hancock Prospecting Pty Ltd", "Hancock Prospecting"],
    "Northern Star Resources Ltd": ["Northern Star Resources Limited"],
}
norm_rows = defaultdict(list)
for r in con.execute("SELECT raw_name, norm_name FROM aec_names"):
    norm_rows[r[1]].append(r[0])
for co in COMPANIES:
    norms = {normalise(n).norm for n in [co["company"], *ALIASES.get(co["company"], [])]}
    raws = sorted({raw for n in norms for raw in norm_rows.get(n, [])})
    q = ",".join("?" * len(raws))
    by_party = defaultdict(float)
    fys = set()
    if raws:
        for r in con.execute(f"SELECT donation_to, fy, value FROM aec_donations_made WHERE donor_name IN ({q})", raws):
            by_party[r[0]] += r[2] or 0; fys.add(r[1])
        for r in con.execute(f"SELECT recipient_name, fy, value FROM aec_receipts WHERE received_from IN ({q}) "
                             "AND receipt_type IN ('Donation Received','Unspecified','')", raws):
            by_party[r[0]] += r[2] or 0; fys.add(r[1])
    co["aec_company_donations"] = dict(
        names_matched=raws, total=round(sum(by_party.values()), 2),
        years=f"{min(fys)} to {max(fys)}" if fys else "",
        top_recipients={k: round(v, 2) for k, v in sorted(by_party.items(), key=lambda x: -x[1])[:8]},
        note="Donor-return totals and party-reported donation receipts are added together, so one gift can be counted twice."
             + (" Includes every AEC name that normalises to the same name, e.g. state branches."
                if len({re.sub(r"\s*\(.*", "", x).lower() for x in raws}) < len(raws) else ""))

# ------------------------------------------------------------------ write
for name, rows, cols, meta in [
    ("coal_australia_supporters", supporters, curated.FIELDS["coal_australia_supporters"] + curated.FLAG_FIELDS, dict(
        description="Industry leaders, politicians and associate members shown endorsing Coal Australia.",
        retrieved=RETRIEVED,
        note="'company' is the organisation the page links the person to.")),
    ("party_officials", party_rows, curated.FIELDS["party_officials"], dict(
        description="Party office-holders and parliamentary leaders not in the AEC Register of Political Parties.",
        retrieved=RETRIEVED, date_rule="Year- or month-only dates widen to the whole period (start = first day, end = last day).")),
    ("company_officers", officers, curated.FIELDS["company_officers"] + curated.FLAG_FIELDS, dict(
        description="Board members and executives of selected organisations, with source links.",
        retrieved="2026-12-05",
        companies=COMPANIES,
        flags=dict(
            former_mp="yes = federal MP/senator in the APH Parliamentary Handbook, or a state/territory/foreign "
                      "parliamentarian confirmed from the company page or Wikipedia. name_match_only = same name as a "
                      "federal MP but probably a different person.",
            aec_donor="possible = an individual with the same first name and surname appears as a donor in AEC "
                      "disclosures (donor returns, or donation receipts in party/associated-entity returns). "
                      "Name matches only: a lead for review, not a finding.")))]:
    (SEED_DIR / f"{name}.json").write_text(json.dumps(dict(meta, records=rows), indent=2, ensure_ascii=False) + "\n")
    with open(SEED_DIR / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))
