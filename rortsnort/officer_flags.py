"""Derive parliamentary and AEC name-match flags for curated people."""
from collections import defaultdict
import sqlite3

from .curated import read
from .names import basic
from .link.matching import COMMON_SURNAMES

TITLE = set("mr mrs ms miss dr hon the honourable sir dame prof professor mp ao am ac oam psm cbe kbe".split())


def person_tokens(raw: str) -> list[str]:
    return [t for t in basic(raw).split() if t not in TITLE]


ALT_FIRST = {  # nickname -> formal names (APH records formal given names)
    "nick": ["nicholas"], "mick": ["michael"], "mike": ["michael"], "rob": ["robert"], "bob": ["robert"],
    "tom": ["thomas"], "jeff": ["jeffrey", "geoffrey"], "tony": ["anthony"], "bill": ["william"], "dan": ["daniel"],
    "danny": ["daniel"], "cam": ["cameron"], "ken": ["kenneth"], "mal": ["malcolm"], "matt": ["matthew"],
    "rick": ["richard"], "dick": ["richard"], "chris": ["christopher", "christian"], "steve": ["steven", "stephen"],
    "greg": ["gregory"], "phil": ["philip", "phillip"], "dave": ["david"], "sam": ["samuel"], "andy": ["andrew"],
    "jim": ["james"], "jack": ["john"], "pete": ["peter"], "ben": ["benjamin"], "alex": ["alexander"],
}



def annotate(con: sqlite3.Connection, records: list[dict[str, str]]) -> None:
    """Fill in derived flags using the locally imported disclosures and parliamentary service."""
    if not records:
        return
    decisions = defaultdict(dict)
    for record in read("officer_identity_reviews"):
        decisions[record["decision"]][(record["company"], record["person_name"])] = record["detail"]
    former_mp = decisions["former_mp"]
    namesakes = decisions["namesake"]
    confirmed_aph = decisions["aph_id"]
    donor_notes = decisions["donor_note"]

    # Federal MPs/senators (APH handbook): every person ever in member_service.
    mps = defaultdict(list)
    for r in con.execute(
            "SELECT p.phid, p.display_name, p.given_names, p.surname, p.preferred_name, "
            "group_concat(DISTINCT ms.chamber) ch, min(ms.start_date) s, max(COALESCE(ms.end_date,'sitting')) e, "
            "group_concat(DISTINCT COALESCE(ms.electorate, ms.state)) seats "
            "FROM people p JOIN member_service ms USING(phid) GROUP BY p.phid"):
        firsts = set(basic(r["given_names"] or "").split()[:1])
        if r["preferred_name"]:
            firsts.update(basic(r["preferred_name"]).split()[:1])
        mps[basic(r["surname"] or "")].append((firsts, r))

    # AEC disclosures: anyone who donated (donor returns) or is listed as a donor/payer in party/entity returns.
    aec = defaultdict(list)  # (first, surname) -> rows


    def add_aec(name, to, fy, value, kind):
        toks = person_tokens(name or "")
        if 2 <= len(toks) <= 4:
            aec[(toks[0], toks[-1])].append(dict(aec_name=name, to=to, fy=fy, value=value or 0, kind=kind))
            if "," in (name or ""):  # 'SMITH, John'
                aec[(toks[1] if len(toks) > 1 else "", toks[0])].append(dict(aec_name=name, to=to, fy=fy, value=value or 0, kind=kind))


    for r in con.execute("SELECT donor_name, donation_to, fy, value FROM aec_donations_made"):
        add_aec(r[0], r[1], r[2], r[3], "donor return")
    for r in con.execute("SELECT received_from, recipient_name, fy, value, receipt_type FROM aec_receipts "
                         "WHERE receipt_type IN ('Donation Received','Unspecified','') OR receipt_type IS NULL"):
        add_aec(r[0], r[1], r[2], r[3], "receipt (" + (r[4] or "?") + ")")

    cache = {}
    for o in records:
        key = (o["company"], o["person_name"])
        if o["person_name"] not in cache:
            toks = person_tokens(o["person_name"])
            first, sur = (toks[0], toks[-1]) if toks else ("", "")
            firsts = {first, *ALT_FIRST.get(first, [])}
            # federal MP
            fed = [r for f, r in mps.get(sur, []) if f & firsts]
            # donors
            hits = [h for fn in firsts for h in aec.get((fn, sur), [])]
            cache[o["person_name"]] = (fed, hits)
        fed, hits = cache[o["person_name"]]
        if key in confirmed_aph:
            fed = [r for r in fed if r["phid"] == confirmed_aph[key]]
        mp_detail = []
        if key in namesakes:
            o["former_mp"] = "name_match_only"
            mp_detail.append(namesakes[key])
        elif fed:
            o["former_mp"] = "yes" if key in confirmed_aph else "possible"
            for r in fed:
                ch = "Senator" if r["ch"] == "Senate" else "MP" if r["ch"] == "HoR" else r["ch"]
                mp_detail.append(f"Federal {ch} ({r['seats']}) {r['s'][:4]}-{r['e'][:4] if r['e'] != 'sitting' else 'sitting'} [APH {r['phid']}]")
        else:
            o["former_mp"] = ""
        if key in former_mp:
            o["former_mp"] = "yes"
            mp_detail.append(former_mp[key])
        o["former_mp_detail"] = " | ".join(mp_detail)
        if hits and key in namesakes:
            o["aec_donor"] = "name_match_only"
            o["aec_donor_detail"] = ("Donor name matches the politician named above, not this officer: " + "; ".join(
                sorted({f"'{h['aec_name']}' -> {h['to']} ({h['fy']})" for h in hits})))
        elif hits:
            by = defaultdict(lambda: [0.0, 0, set()])
            for h in hits:
                b = by[(h["aec_name"], h["to"])]
                b[0] += h["value"]; b[1] += 1; b[2].add(h["fy"])
            o["aec_donor"] = "possible_weak" if person_tokens(o["person_name"])[-1] in COMMON_SURNAMES else "possible"
            o["aec_donor_detail"] = " | ".join(
                f"'{n}' -> {to}: ${v:,.0f} over {c} disclosure(s), {min(fys)} to {max(fys)}"
                for (n, to), (v, c, fys) in sorted(by.items(), key=lambda x: -x[1][0]))
            if key in donor_notes:
                o["aec_donor_detail"] += " | NOTE: " + donor_notes[key]
            if any("parakeelia" in (h["to"] or "").lower() for h in hits):
                o["aec_donor_detail"] += (" | NOTE: Parakeelia Pty Ltd is the Liberal Party's software company; these are "
                                          "payments disclosed while the person was a sitting Liberal/National MP, not a personal party donation.")
        else:
            o["aec_donor"] = ""
            o["aec_donor_detail"] = ""

        if o.get("category") == "politician" and not o["former_mp"]:
            o["former_mp"] = "yes"
            o["former_mp_detail"] = "Per the supporters page: " + o["title_on_page"]
