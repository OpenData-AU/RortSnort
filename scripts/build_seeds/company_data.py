"""Company officers transcribed from the pages downloaded on 2026-12-03.
Row layout: (person_name, role, body, appointed, notes). body = board|executive|committee."""

COMPANIES = []  # dicts


def c(company, abn, url, people, notes="", acn=None):
    """acn defaults to the last 9 digits of the ABN (true for companies); pass acn="" for non-companies."""
    COMPANIES.append(dict(company=company, abn=abn, acn=abn[2:] if acn is None else acn, source_url=url, people=people, notes=notes))


WIKI_ONLY = ("Company page returned HTTP 403 to scripted fetches on 2026-12-03; only chair and CEO "
             "taken from the Wikipedia infobox. Board and executive team incomplete.")

c("BHP Group Limited", "49004028077", "https://en.wikipedia.org/wiki/BHP", [
    ("Ross McEwan", "Chair", "board", "", ""),
    ("Brandon Craig", "Chief Executive Officer", "executive", "", ""),
    ("Dion Weisler", "Non-Executive Director", "board", "June 2020", "From Qantas board page: NED of BHP since June 2020"),
], WIKI_ONLY + " https://www.bhp.com/about/board-and-management was blocked.")

c("Qantas Airways Limited", "16009661901", "https://www.qantas.com/corporate/about-us/our-leadership", [
    ("John Mullen", "Chair, Independent Non-Executive Director", "board", "April 2024", "Chair from September 2024"),
    ("Vanessa Hudson", "Chief Executive Officer and Managing Director", "board", "6 September 2023", ""),
    ("Belinda Hutchinson", "Independent Non-Executive Director", "board", "April 2018", "AC"),
    ("Doug Parker", "Independent Non-Executive Director", "board", "May 2023", ""),
    ("Heather Smith", "Independent Non-Executive Director", "board", "August 2023", "Dr; PSM"),
    ("Nora Scheinkestel", "Independent Non-Executive Director", "board", "March 2024", "Dr"),
    ("Antony Tyler", "Independent Non-Executive Director", "board", "October 2018", ""),
    ("Dion Weisler", "Independent Non-Executive Director", "board", "March 2025", ""),
    ("Alison Watkins", "Independent Non-Executive Director", "board", "March 2026", "AM"),
    ("Vanessa Hudson", "Chief Executive Officer and Managing Director", "executive", "6 September 2023", ""),
    ("Rob Marcolina", "Group Chief Financial Officer", "executive", "September 2023", ""),
    ("Markus Svensson", "Chief Executive Officer, Qantas Domestic", "executive", "October 2023", ""),
    ("Cam Wallace", "Chief Executive Officer, Qantas International and Freight", "executive", "", ""),
    ("Stephanie Tully", "Chief Executive Officer, Jetstar Group", "executive", "November 2022", ""),
    ("Andrew Glance", "Chief Executive Officer, Qantas Loyalty and Customer", "executive", "December 2025", ""),
    ("Danielle Keighery", "Group Chief Brand and Corporate Affairs Officer", "executive", "October 2025", ""),
    ("Fiona Messent", "Group Chief Sustainability Officer", "executive", "January 2025", ""),
    ("Andrew Monaghan", "Group Chief Risk Officer", "executive", "November 2023", ""),
    ("Kate Towey", "Group General Counsel", "executive", "", ""),
    ("Catherine Walsh", "Group Chief People Officer", "executive", "February 2024", ""),
    ("Rachel Yangoyan", "Group Chief Technology, AI and Transformation Officer", "executive", "", ""),
])

WES = "https://www.wesfarmers.com.au/who-we-are/leadership-team"
WESB = "https://www.wesfarmers.com.au/who-we-are/directors"
c("Wesfarmers Limited", "28008984049", WES, [
    ("Ken MacKenzie", "Chairman", "board", "June 2026", "Chairman from October 2026. Source: " + WESB),
    ("Rob Scott", "Managing Director and Chief Executive Officer", "board", "November 2017", "Source: " + WESB),
    ("Bill English", "Non-executive Director", "board", "April 2018", "The Rt Hon Sir Bill English KNZM. Source: " + WESB),
    ("Mike Roche", "Non-executive Director", "board", "February 2019", "Source: " + WESB),
    ("Sharon Warburton", "Non-executive Director", "board", "August 2019", "Source: " + WESB),
    ("Alison Watkins", "Non-executive Director", "board", "September 2021", "AM. Source: " + WESB),
    ("Alan Cransberg", "Non-executive Director", "board", "October 2021", "Source: " + WESB),
    ("Kate Munnings", "Non-executive Director", "board", "August 2024", "Source: " + WESB),
    ("Tom von Oertzen", "Non-executive Director", "board", "October 2024", "Source: " + WESB),
    ("Julie Coates", "Non-executive Director", "board", "May 2025", "Source: " + WESB),
    ("Rob Scott", "Managing Director and Chief Executive Officer", "executive", "November 2017", ""),
    ("Anthony Gianotti", "Chief Financial Officer", "executive", "November 2017", ""),
    ("Maya vanden Driesen", "Group General Counsel", "executive", "January 2015", ""),
    ("Michael Schneider", "Managing Director, Bunnings Group", "executive", "May 2017", ""),
    ("Aleksandra Spaseska", "Managing Director, Kmart Group", "executive", "1 April 2025", ""),
    ("John Gualtieri", "Managing Director, Officeworks", "executive", "August 2025", ""),
    ("Aaron Hood", "Managing Director, Wesfarmers Chemicals, Energy & Fertilisers", "executive", "1 November 2024", ""),
    ("Emily Amos", "Managing Director, Wesfarmers Health", "executive", "April 2022", ""),
    ("Naomi Flutter", "Executive General Manager, Corporate Affairs", "executive", "", ""),
    ("Jenny Bryant", "Chief Human Resources Officer", "executive", "", ""),
    ("Michael Britton", "Executive General Manager, Business Development", "executive", "March 2023", ""),
    ("Sheldon Renkema", "Executive General Manager, Company Secretariat", "executive", "October 2023", "Company Secretary"),
    ("Leah Balter", "Executive General Manager, OneDigital", "executive", "August 2025", ""),
])

WOW = "https://www.woolworthsgroup.com.au/au/en/who-we-are/our-leadership-team/management-board.html"
WOWB = "https://www.woolworthsgroup.com.au/au/en/who-we-are/our-leadership-team/board-of-directors.html"
c("Woolworths Group Limited", "88000014675", WOW, [
    ("Scott Perkins", "Chair and Non Executive Director", "board", "26 October 2022", "Date is appointment as Chair. Source: " + WOWB),
    ("Amanda Bardwell", "CEO", "board", "1 September 2024", "Source: " + WOWB),
    ("Jon Alferness", "Non Executive Director", "board", "1 March 2026", "Source: " + WOWB),
    ("Warwick Bray", "Non Executive Director", "board", "1 March 2023", "Source: " + WOWB),
    ("Maxine Brenner", "Non Executive Director", "board", "1 December 2020", "Source: " + WOWB),
    ("Jennifer Carr-Smith", "Non Executive Director", "board", "17 May 2019", "Source: " + WOWB),
    ("Philip Chronican", "Non Executive Director", "board", "1 October 2021", "Source: " + WOWB),
    ("Ken Meyer", "Non Executive Director", "board", "1 October 2025", "Source: " + WOWB),
    ("Kathee Tesija", "Non Executive Director", "board", "9 May 2016", "Source: " + WOWB),
    ("Terry Bowen", "Non Executive Director", "board", "1 October 2026", "Source: " + WOWB),
    ("Amanda Bardwell", "Chief Executive Officer and Managing Director", "executive", "", ""),
    ("Stephen Harrison", "Chief Financial Officer & Chief Value Officer", "executive", "", ""),
    ("Annette Karantoni", "Managing Director, Woolworths Retail", "executive", "", ""),
    ("Amitabh Mall", "Managing Director, Group eComX and Chief Digital Officer", "executive", "", ""),
    ("Sally Copland", "Managing Director, Woolworths New Zealand", "executive", "", ""),
    ("Rob McCartney", "Managing Director, Woolworths 360", "executive", "", ""),
    ("Dan Hake", "Managing Director, BIG W", "executive", "", ""),
    ("Alan Beacham", "Chief Supply Chain Officer and Managing Director, Primary Connect", "executive", "", "Profile URL spells it 'allan-beacham'"),
    ("Mike Tyquin", "Managing Director, Cartology", "executive", "", ""),
    ("Carly Richards", "Chief Risk Officer", "executive", "", ""),
    ("Simon Lowden", "Chief Officer, Group Affairs, Communications and Sustainability", "executive", "", ""),
    ("Jaimie Lovell", "Director, Reputation, Government & Industry Affairs", "executive", "", ""),
    ("Peter Atkin", "Chief Legal Officer", "executive", "", ""),
    ("Caroline Israel", "Chief Transformation & Strategy Officer", "executive", "", ""),
])

c("Whitehaven Coal Limited", "68124425396", "https://whitehavencoal.com.au/our-business/leadership/", [
    ("Mark Vaile", "Chairman and Non-Executive Director", "board", "", "The Hon. Mark Vaile AO"),
    ("Paul Flynn", "Managing Director", "board", "", ""),
    ("Nicole Brook", "Non-Executive Director", "board", "November 2022", ""),
    ("Wallis Graham", "Non-Executive Director", "board", "", ""),
    ("Tony Mason", "Non-Executive Director", "board", "", ""),
    ("Mick McCormack", "Non-Executive Director", "board", "", ""),
    ("Brendan Pearson", "Non-Executive Director", "board", "", ""),
    ("Fiona Robertson", "Non-Executive Director", "board", "", "AM"),
    ("Paul Flynn", "Managing Director and Chief Executive Officer", "executive", "", ""),
    ("Kevin Ball", "Chief Financial Officer", "executive", "", ""),
    ("Ian Humphris", "Chief Operating Officer", "executive", "", ""),
    ("Timothy Burt", "General Counsel and Company Secretary", "executive", "", ""),
    ("Daniel Cram", "Executive General Manager - People & Culture", "executive", "", ""),
    ("Michael van Maanen", "Executive General Manager - Corporate Affairs", "executive", "", ""),
    ("Jason Nunn", "Executive General Manager - Marketing & Logistics", "executive", "", ""),
    ("Sarah Withell", "Executive General Manager - Health, Safety & Environment", "executive", "", ""),
])

c("IGO Limited", "46092786304", "https://www.igo.com.au/site/our-business/leadership", [
    ("Ivan Vella", "Managing Director and Chief Executive Officer", "board", "December 2023", ""),
    ("Vanessa Guthrie", "Non-Executive Chair", "board", "", "Dr; AO"),
    ("Trace Arlaud", "Non-Executive Director", "board", "", ""),
    ("Marcelo Bastos", "Non-Executive Director", "board", "", ""),
    ("Anthea McKinnell", "Non-Executive Director", "board", "", ""),
    ("Dean Jenkins", "Non-Executive Director", "board", "", ""),
    ("Ivan Vella", "Managing Director and Chief Executive Officer", "executive", "December 2023", ""),
    ("Marie Bourgoin", "Chief Operating Officer", "executive", "", ""),
    ("Suzy Retallack", "Chief People and Sustainability Officer", "executive", "", ""),
    ("Brett Salt", "Chief Development Officer", "executive", "", ""),
    ("Ian Rowe", "Interim Chief Financial Officer", "executive", "", ""),
])

c("PLS Group Limited", "95112425788", "https://en.wikipedia.org/wiki/Pilbara_Minerals", [
    ("Kathleen Conlon", "Chairman", "board", "", ""),
    ("Dale Henderson", "Chief Executive Officer", "executive", "", ""),
], WIKI_ONLY + " https://www.pls.com/about/leadership was blocked. Formerly Pilbara Minerals Limited.")

c("Northern Star Resources Ltd", "43092832892", "https://www.nsrltd.com/about-us/our-board-and-management/", [
    ("Michael Ashforth", "Chairman", "board", "2024", ""),
    ("Suresh Vadnagra", "Managing Director & CEO", "board", "2026", ""),
    ("Nick Cernotta", "Non-Executive Director", "board", "2019", "Nicholas (Nick) Cernotta"),
    ("Sally Langer", "Non-Executive Director", "board", "2021", ""),
    ("Sharon Warburton", "Non-Executive Director", "board", "2021", ""),
    ("Marnie Finlayson", "Non-Executive Director", "board", "2022", ""),
    ("Jeff Quartermaine", "Non-Executive Director", "board", "2026", ""),
    ("Terry Bowen", "Non-Executive Director", "board", "2026", ""),
    ("Mark Cutifani", "Non-Executive Director", "board", "2026", "CBE"),
    ("Peter Rozenauers", "Non-Executive Director", "board", "2026", ""),
    ("Suresh Vadnagra", "Managing Director & CEO", "executive", "2026", ""),
    ("Simon Jessop", "Chief Operating Officer", "executive", "2021", ""),
    ("Joanne McDonald", "Company Secretary", "executive", "2026", "Also responsible for Community and ESG Engagement"),
])

c("Mineral Resources Limited", "33118549910", "https://www.mineralresources.com.au/about-us/leadership/", [
    ("Mal Bundey", "Independent Non-Executive Chair", "board", "", ""),
    ("Chris Ellison", "Managing Director", "board", "", ""),
    ("Xi Xi", "Independent Non-Executive Director", "board", "", ""),
    ("Colleen Hayward", "Independent Non-Executive Director", "board", "", ""),
    ("Lawrie Tremaine", "Independent Non-Executive Director", "board", "", ""),
    ("Ross Carroll", "Independent Non-Executive Director", "board", "", ""),
    ("Susan Ferrier", "Independent Non-Executive Director", "board", "", ""),
    ("Colin Moorhead", "Independent Non-Executive Director", "board", "", ""),
    ("Chris Ellison", "Managing Director", "executive", "", ""),
    ("Mark Wilson", "Chief Financial Officer", "executive", "", "Retiring; Michael Ellis appointed CFO from 19 May 2027 (MinRes news, 20 Nov 2026)"),
    ("Darren Killeen", "Chief Operating Officer", "executive", "", ""),
    ("Mike Grey", "Chief Executive Mining Services", "executive", "", ""),
    ("Darren Hardy", "Chief Executive Commodities", "executive", "", ""),
    ("Andrea Chapman", "Director People", "executive", "", ""),
    ("Ivor Jezdik", "Director Technical Services", "executive", "", ""),
    ("Nick Rohr", "General Counsel and Head of Legal and Commercial", "executive", "", ""),
    ("Paul Everingham", "Director Strategy and Growth", "executive", "", ""),
    ("Yenna Ong", "Head of Marketing and Shipping", "executive", "", ""),
    ("Sarah Standish", "EGM Governance and Company Secretary", "executive", "", ""),
])

c("South32 Limited", "84093732597", "https://en.wikipedia.org/wiki/South32", [
    ("Stephen Pearce", "Chair", "board", "", ""),
    ("Matt Daley", "Chief Executive Officer", "executive", "", ""),
], WIKI_ONLY + " https://www.south32.net/about-us/our-board-and-lead-team was blocked.")

c("Fortescue Ltd", "57002594872", "https://www.fortescue.com/en/about-fortescue/board-and-leadership-team", [
    ("Andrew Forrest", "Executive Chairman and Founder", "board", "", "Dr; AO"),
    ("Mark Barnaba", "Deputy Chairman, Non-Executive Director", "board", "", "AM CitWA"),
    ("Larry Marshall", "Non-Executive Director and Lead Independent Director", "board", "", "Dr"),
    ("Jean Baderschneider", "Non-Executive Director", "board", "", "Dr"),
    ("Penny Bingham-Hall", "Non-Executive Director", "board", "", ""),
    ("Sebastian Coe", "Non-Executive Director", "board", "", "Lord Sebastian Coe CH, KBE"),
    ("Yifei Li", "Non-Executive Director", "board", "", ""),
    ("Noel Pearson", "Non-Executive Director", "board", "", ""),
    ("Usha Rao-Monari", "Non-Executive Director", "board", "", ""),
    ("Noel Quinn", "Non-Executive Director", "board", "", ""),
    ("Yasmin Broughton", "Non-Executive Director", "board", "", ""),
    ("Sigrid Kaag", "Non-Executive Director", "board", "", "Sigrid A.M. Kaag"),
    ("Dino Otranto", "Chief Executive Officer, Fortescue Metals", "executive", "", ""),
    ("Agustin Pichot", "Chief Executive Officer, Growth and Energy", "executive", "", "Agustin (Gus) Pichot"),
    ("Apple Paget", "Group Chief Financial Officer", "executive", "", ""),
])

RIOB = "https://www.riotinto.com/en/about/board-of-directors"
RIOE = "https://www.riotinto.com/en/about/executive-committee"
c("Rio Tinto Limited", "96004458404", RIOB, [
    ("Dominic Barton", "Chair", "board", "", "BBM"),
    ("Simon Trott", "Chief Executive", "board", "", ""),
    ("Peter Cunningham", "Chief Financial Officer", "board", "", ""),
    ("Dean Dalla Valle", "Independent Non-Executive Director", "board", "", ""),
    ("Susan Lloyd-Hurwitz", "Independent Non-Executive Director", "board", "", "AM"),
    ("Jennifer Nason", "Independent Non-Executive Director", "board", "", ""),
    ("Joc O'Rourke", "Independent Non-Executive Director", "board", "", ""),
    ("Sharon Thorne", "Independent Non-Executive Director", "board", "", ""),
    ("Ngaire Woods", "Independent Non-Executive Director", "board", "", "CBE"),
    ("Ben Wyatt", "Independent Non-Executive Director", "board", "", "AO"),
    ("Simon Trott", "Chief Executive", "executive", "", "Source: " + RIOE),
    ("Bold Baatar", "Chief Commercial Officer", "executive", "", "Source: " + RIOE),
    ("Georgie Bezette", "Chief People Officer", "executive", "", "Source: " + RIOE),
    ("Trudi Charles", "Chief Legal, Governance & Corporate Affairs Officer", "executive", "", "Source: " + RIOE),
    ("Peter Cunningham", "Chief Financial Officer", "executive", "", "Source: " + RIOE),
    ("Mark Davies", "Chief Safety & Technical Officer", "executive", "", "Source: " + RIOE),
    ("Matthew Holcz", "Chief Executive, Iron Ore", "executive", "", "Source: " + RIOE),
    ("Katie Jackson", "Chief Executive, Copper", "executive", "", "Source: " + RIOE),
    ("Jérôme Pécresse", "Chief Executive, Aluminium & Lithium", "executive", "", "Source: " + RIOE),
])

c("Hancock Prospecting Pty Limited", "69008676417", "https://www.hancockprospecting.com.au/meet-our-team/", [
    ("Gina Rinehart", "Executive Chairman", "board", "", "AO; Executive Committee"),
    ("Tad Watroba", "Executive Director", "board", "", "Executive Committee"),
    ("Jay Newby", "Executive Director", "board", "", "Executive Committee"),
    ("Garry Korte", "Chief Executive Officer", "executive", "", "Executive Committee"),
    ("Gerhard Veldsman", "CEO Operations", "executive", "", ""),
    ("Sanjiv Manchanda", "CEO Projects", "executive", "", ""),
    ("Jabez Huang", "Chief Financial Officer", "executive", "", ""),
    ("Stuart Johnston", "CEO Hancock Energy", "executive", "", ""),
    ("Adam Giles", "CEO Hancock Agriculture", "executive", "", ""),
], "Private company. Site lists an Executive Committee and a senior management team, not a separate board.")


# ================================================================ batch 2 (coal sector + AHA), retrieved 2026-12-03
c("Mineralogy Pty Ltd", "65010582680", "https://en.wikipedia.org/wiki/Clive_Palmer", [
    ("Clive Palmer", "Owner and founder", "board", "1985", "mineralogy.com.au/corporate/ lists no officers; ownership per Wikipedia"),
], "https://mineralogy.com.au/corporate/ names no board or executives. Wikipedia says Mineralogy was moved to NZ (2018) "
   "and Singapore (2019); the ABN shown is the Australian MINERALOGY PTY LTD entity.")

c("Coal Australia Limited", "76665557764", "https://www.coalaustralia.com/about_us", [
    ("Stuart Bocking", "Chief Executive Officer", "executive", "", ""),
    ("Rob Bishop", "Chairman", "board", "", "Also New Hope CEO. Source: https://www.coalaustralia.com/supporters"),
    ("Nick Jorss", "Founder", "board", "", "Source: https://www.coalaustralia.com/supporters"),
], "Industry advocacy body founded 2023. Members listed on the site: Idemitsu, Kestrel, New Hope, Peabody, QMetco, TerraCom, Whitehaven, Yancoal.")

NH = "https://newhopegroup.com.au/about/board-executive-team/"
c("New Hope Corporation Limited", "38010653844", NH, [
    ("Robert Millner", "Non-Executive Director and Chair", "board", "1 December 1995", "AO; Chair from 27 November 1998"),
    ("Jacqui McGill", "Independent Non-Executive Director and Lead Independent Director", "board", "", "AO"),
    ("Ian Williams", "Independent Non-Executive Director", "board", "1 November 2012", ""),
    ("Thomas Millner", "Non-Executive Director", "board", "", ""),
    ("Steven Boulton", "Independent Non-Executive Director", "board", "", ""),
    ("Lucia Stocker", "Independent Non-Executive Director", "board", "1 February 2023", "Lucia (Lucy) Stocker"),
    ("Brent Smith", "Non-Executive Director", "board", "", ""),
    ("Rob Bishop", "Chief Executive Officer", "executive", "", "Also Chairman of Coal Australia"),
    ("Rebecca Rinaldi", "Chief Financial Officer", "executive", "", ""),
    ("Dominic O'Brien", "Executive General Manager and Company Secretary", "executive", "1 December 2020", ""),
])

PB = "https://www.peabodyenergy.com/Investor-Info/Corporate-Governance/Board-of-Directors"
PL = "https://www.peabodyenergy.com/Investor-Info/Corporate-Governance/Leadership-Team"
c("Peabody Energy Australia Pty Ltd", "93096909410", PB, [
    ("Bob Malone", "Non-Executive Chairman", "board", "", ""),
    ("Jim Grech", "President and Chief Executive Officer", "board", "June 2021", ""),
    ("M. Katherine Banks", "Independent Director", "board", "October 2023", ""),
    ("Andrea Bertone", "Independent Director", "board", "February 2019", ""),
    ("Bill Champion", "Independent Director", "board", "July 2020", ""),
    ("Nicholas Chirekos", "Independent Director", "board", "April 2017", ""),
    ("Stephen Gorman", "Independent Director", "board", "April 2017", ""),
    ("Georganne Hodges", "Independent Director", "board", "November 2025", ""),
    ("Clayton Walker", "Independent Director", "board", "November 2025", ""),
    ("Jim Grech", "President and Chief Executive Officer", "executive", "", "Source: " + PL),
    ("Patrick Forkin III", "Executive Vice President, Global Strategy and Peabody Development", "executive", "", "Source: " + PL),
    ("Scott Jarboe", "Chief Administrative Officer and Corporate Secretary", "executive", "", "Source: " + PL),
    ("Bryan Quinn", "President - Global Operations", "executive", "", "Source: " + PL),
    ("Malcolm Roberts", "Executive Vice President and Chief Commercial Officer", "executive", "", "Source: " + PL),
    ("Mark Spurbeck", "Executive Vice President and Chief Financial Officer", "executive", "", "Source: " + PL),
    ("Darren Yeates", "Executive Vice President and Chief Operating Officer", "executive", "", "Source: " + PL),
], "Officers are of the US parent Peabody Energy, Inc. (NYSE: BTU), which has no ACN. Recorded against the main "
   "Australian subsidiary, PEABODY ENERGY AUSTRALIA PTY LTD, so they can be linked to Australian awards.")

c("Idemitsu Australia Pty Ltd", "45010236272", "https://idemitsu.com.au/about-us/our-executive-team/", [
    ("Kenji Tomisawa", "Managing Director", "board", "", "Page heading says 'Manager Director'"),
    ("Kohei Akatsuka", "Director", "board", "", ""),
    ("Steve Kovac", "Director and Chief Executive Officer", "board", "", ""),
    ("Steve Kovac", "Director and Chief Executive Officer", "executive", "", ""),
    ("Marc Palmer", "Chief Commercial Officer", "executive", "", ""),
    ("Shane Wright", "Chief Operating Officer", "executive", "", ""),
])

c("TerraCom Limited", "35143533537", "https://terracom.au/company/", [
    ("Stephen Barber", "Non-Executive Director", "board", "", ""),
    ("Gerard Hutchinson", "Non-Executive Director", "board", "", ""),
    ("Stephen Nye", "Non-Executive Director", "board", "", "Listed in the page's corporate directory only, not the board profiles"),
    ("Chris Bourke", "Interim Chief Executive Officer and Chief Operating Officer", "executive", "", ""),
    ("Richard Clarke", "Chief Financial Officer", "executive", "", ""),
    ("Clare Matthews", "Company Secretary", "executive", "", ""),
], "No chair is listed. coalaustralia.com/supporters names Danny McCarthy as TerraCom Managing Director, but the company page does not list him.")

c("QMetco Pty Ltd", "98008124025", "https://qmetco.com.au/about-2/", [
    ("Gordon Galt", "Chairman", "board", "", ""),
    ("Andrew Boyd", "Managing Director and CEO", "board", "May 2024", ""),
    ("John Fisher-Stamp", "Group CFO, Company Secretary", "executive", "", ""),
    ("Michael Davies", "Non-Executive Director", "board", "", ""),
    ("Peter Briggs", "Non-Executive Director", "board", "", ""),
    ("Craig McGown", "Non-Executive Director", "board", "", ""),
])

KB = "https://kestrelcoal.com/board-of-directors/"
KL = "https://kestrelcoal.com/leadership-team/"
c("Kestrel Coal Resources Pty Ltd", "98624245325", KB, [
    ("Christian Ariano Rachmat", "Chairman", "board", "", ""),
    ("Owen Hegarty", "Director", "board", "", ""),
    ("Chia Ah Hoo", "Director", "board", "April 2018", ""),
    ("Ian Smith", "Director", "board", "April 2018", ""),
    ("M. Syah Indra Aman", "Director", "board", "April 2018", ""),
    ("Jason Chang", "Director", "board", "", ""),
    ("Mark Small", "Director", "board", "April 2018", ""),
    ("Tony Manini", "Director", "board", "February 2018", ""),
    ("Nine Handajani", "Director", "board", "June 2019", ""),
    ("Ralph Ferguson", "Director", "board", "March 2018", ""),
    ("Shane Hansen", "Chief Executive Officer", "executive", "", "Source: " + KL),
    ("Warren Bamford", "Chief Financial Officer", "executive", "", "Source: " + KL),
    ("Boyd Gittoes", "General Manager Sales and Marketing", "executive", "", "Source: " + KL),
    ("Jess Roberson", "General Manager People and Public Relations", "executive", "", "Source: " + KL),
    ("Peter Manton", "General Manager Planning and Strategy", "executive", "", "Source: " + KL),
], "Board page calls the company 'KCR'. coalaustralia.com/supporters names Phil Nobes as Kestrel CEO; Kestrel's own page lists Shane Hansen.")

YB = "https://www.yancoal.com.au/about-us/board/"
YE = "https://www.yancoal.com.au/about-us/executive-team/"
c("Yancoal Australia Ltd", "82111859119", YB, [
    ("Gang Ru", "Chairman and Non-Executive Director", "board", "", ""),
    ("Jiuhong Wang", "Non-Executive Director", "board", "", ""),
    ("Ning Yue", "Co-Vice Chairman, Chair of the Executive Committee and Executive Director", "board", "", ""),
    ("Gregory Fletcher", "Co-Vice Chairman and Independent Non-Executive Director", "board", "", ""),
    ("Xiaolong Huang", "Non-Executive Director", "board", "", ""),
    ("Zhiguo Zhao", "Non-Executive Director", "board", "", ""),
    ("Ping Nie", "Non-Executive Director", "board", "", ""),
    ("Debra Bakker", "Independent Non-Executive Director", "board", "", ""),
    ("Peter Smith", "Independent Non-Executive Director", "board", "", ""),
    ("Ning Yue", "Chair of the Executive Committee", "executive", "", "Source: " + YE),
    ("Sharif Burra", "Chief Executive Officer", "executive", "", "Source: " + YE),
    ("Kevin Su", "Chief Financial Officer", "executive", "", "Source: " + YE),
    ("David Bennett", "Executive General Manager - Operations", "executive", "", "Source: " + YE),
    ("Laura Zhang", "Company Secretary, Chief Legal, Compliance, and Corporate Affairs Officer", "executive", "", "Source: " + YE),
    ("Mark Salem", "Executive General Manager - Marketing", "executive", "March 2018", "Source: " + YE),
    ("Frank Fulham", "Chief Sustainability, Technology, Innovation & Development Officer", "executive", "", "Source: " + YE),
])

c("Australian Hotels Association", "78756030961", "https://aha.org.au/national-executive/", [
    ("David Basheer", "National President; President, AHA SA", "board", "", ""),
    ("Scott Leach", "Senior Vice President; President, NSW Branch", "board", "", ""),
    ("Paul Palmer", "National Vice President; President, NT Branch", "board", "", ""),
    ("Ben Carpenter", "National Secretary Treasurer; President, AHA TAS", "board", "", ""),
    ("David Canny", "President, AHA (Vic)", "board", "", ""),
    ("Neil Randall", "President, WA Branch", "board", "", ""),
    ("Richard Deery", "President, QHA", "board", "", ""),
    ("Peter Barclay", "President, ACT Branch", "board", "", ""),
    ("David Mansfield", "Chair, Accommodation Australia", "board", "", ""),
], "Industry association with an ABN.", acn="")

c('RSL Care RDNS Limited', '90010488454', 'https://www.boltonclarke.com.au/about-us/', [
    ('Tony Crawford', 'Chair', 'board', '', ''),
    ('Susan Emerson', 'Director', 'board', '', ''),
    ('Helen Lea', 'Director', 'board', '', ''),
    ('Stuart Lummis', 'Director', 'board', '', ''),
    ('Dean Matthews', 'Director', 'board', '', ''),
    ('Karen Orvad', 'Director', 'board', '', ''),
    ('Beverley Rowbotham', 'Director', 'board', '', ''),
    ('Olivier Chretien', 'Group Chief Executive Officer', 'executive', '', ''),
    ('Megan Millman', 'Chief Financial Officer', 'executive', '', ''),
    ('Mel Leahy', 'Chief People Officer', 'executive', '', ''),
    ('Glenn Hancock', 'Chief Operating Officer Residential Care', 'executive', '', ''),
    ('Deidre McGill', 'Chief Operating Officer Home & Community Support', 'executive', '', ''),
    ('Brett Rice', 'Chief Operating Officer Retirement Living', 'executive', '', ''),
    ('Kylie Crofts', 'Chief Customer and Transformation Officer', 'executive', '', ''),
    ('James Mantis', 'Chief Development and Property Officer', 'executive', '', ''),
    ('Grace Westdorp', 'Executive General Manager Care Quality and Safety', 'executive', '', ''),
    ('Tim Hicks', 'Executive General Manager Policy and External Relations', 'executive', '', ''),
    ('Susan Stewart', 'General Counsel & Company Secretary', 'executive', '', ''),
    ('Barry Mather', 'Chief Information and Technology Officer', 'executive', '', ''),
], 'Trading as Bolton Clarke. https://abr.business.gov.au/ABN/View/90010488454')

c('Healthy North Coast Ltd', '18154252132', 'https://hnc.org.au/about/our-organisation/our-people/', [
    ('Adrian Gilliland', 'Chair', 'board', '', ''),
    ('Geoffrey Norman', 'Director', 'board', '', ''),
    ('Rashmi Sharma', 'Director', 'board', '', ''),
    ('Myfanwy Maple', 'Director', 'board', '', ''),
    ('Luke Lindsay', 'Director', 'board', '', ''),
    ('Matthew West', 'Director', 'board', '', ''),
    ('Anne Bryce', 'Director', 'board', '', ''),
    ('Sam Hardjono', 'Director', 'board', '', ''),
    ('Kerry Stubbs', 'Deputy Chair', 'board', '', ''),
    ('Susan Parker Pavlovic', 'Director, Aboriginal Health Partnerships', 'executive', '', ''),
    ('Sigrid Patterson', 'Director, People, Planning and Performance', 'executive', '', ''),
    ('Aimee McNeill', 'Director, Integrated Community Wellbeing', 'executive', '', ''),
    ('Scott Bryant', 'Director, Finance, Operations and Digital Services', 'executive', '', ''),
    ('Luke Elias', 'Director, Primary Health Programs and Partnerships', 'executive', '', ''),
    ('Monika Wheeler', 'Chief Executive', 'executive', '', ''),
])

c("KU Children's Services", '89000006137', 'https://www.ku.com.au/about-us/leadership', [
    ('Helen Conway', 'Chair', 'board', '2024', ''),
    ('Elisa Holmes', 'Deputy Chair', 'board', '2023', ''),
    ('Lily Ajjoub', 'Director', 'board', '2026', ''),
    ('Patricia Eadie', 'Director', 'board', '2021', ''),
    ('Susan Kench', 'Director', 'board', '2025', ''),
    ('Alexandra Taylor', 'Director', 'board', '2024', ''),
    ('Alan Tilley', 'Director', 'board', '2026', ''),
    ('Christine Legg', 'Chief Executive Officer', 'executive', '', ''),
    ('Walter Galanti', 'Chief Financial Officer', 'executive', '', ''),
    ('Natalie Grenfell', 'General Manager, Early Childhood Education Inclusion', 'executive', '', ''),
    ('Jane Robinson', 'General Manager, People Services & IT', 'executive', '', ''),
    ('Cherylanne Williams', 'General Manager, Early Childhood Education', 'executive', '', ''),
])

c('Murchison Hydrogen Renewables Pty Ltd', '', 'https://www.murchisonrenewables.com.au/our-team/', [
    ('Shohan Seneviratne', 'Chief Executive Officer', 'executive', '', ''),
    ('Amanda Le Moine', 'Manager, Permitting & Approvals', 'executive', '', ''),
    ('Andy Gray', 'Technical Director, Engineering & Construction', 'executive', '', ''),
    ('Natalie Moir', 'Regional Engagement Officer', 'executive', '', ''),
], 'Murchison Green Hydrogen is the project name. Company ACN is published in its privacy policy: https://www.murchisonrenewables.com.au/wp-content/uploads/2025/04/Privacy-Policy-Murchison-Green-Hydrogen.pdf', acn='650922062')

c('Uniting (Victoria & Tasmania) Limited', '81098317125', 'https://www.unitingvictas.org.au/about-uniting/leadership/', [
    ('Alistair Macrae', 'Chair', 'board', '', ''),
    ('David Cant', 'Director', 'board', '', ''),
    ('Anne Garrow', 'Director', 'board', '', ''),
    ('Maxine Loynd', 'Director', 'board', '', ''),
    ('Jo-Anne Moorfoot', 'Director', 'board', '', ''),
    ('Meg Morris', 'Director', 'board', '', ''),
    ('Yvonne Rundle', 'Director', 'board', '', ''),
    ('Meena Singh', 'Director', 'board', '', ''),
    ('Sarah Slattery', 'Director', 'board', '', ''),
    ('Carol Jeffs', 'Chief Executive Officer', 'executive', '', ''),
    ('Jessica Hateley-Browne', 'Executive Director, Mission & Equity (Director of Mission)', 'executive', '', ''),
    ('Adrian Webber', 'Executive Director, Community Wellbeing and Support Services', 'executive', '', ''),
    ('Aileen Muldoon', 'Executive Director, Community & External Relations', 'executive', '', ''),
    ('Fiona Balsillie', 'Executive Director, Early Learning', 'executive', '', ''),
    ('Jennifer Gale', 'Executive Director, Enabling Services', 'executive', '', ''),
    ('Kristie Looney', 'Executive Director, Housing and Property', 'executive', '', ''),
    ('Michelle Vanzuyden', 'Executive Director, Child Youth and Families', 'executive', '', ''),
])

c('WISE Employment Ltd', '68093718766', 'https://wise.org.au/about-us/team/', [
    ('Patsy Toop', 'Chair', 'board', '', ''),
    ('Ernestine Rozario', 'Treasurer', 'board', '', ''),
    ('Zane Duff', 'Director', 'board', '', ''),
    ('Sally Karandrews', 'Director', 'board', '', ''),
    ('Will Harvey', 'Director', 'board', '', ''),
    ('Matthew Lambelle', 'Chief Executive Officer, WISE Group', 'executive', '', ''),
    ('Claes Agin', 'Chief Information Officer', 'executive', '', ''),
    ('Stephen Andrew', 'Chief Operating Officer, Inclusive Employment Australia and NDIS', 'executive', '', ''),
    ('Kay Clancy', 'Group Chief People Officer', 'executive', '', ''),
    ('Jaison Hoernel', 'Chief Strategy, Brand and Growth Officer', 'executive', '', ''),
    ('Ary Laufer', 'Chief Executive Officer, Asia', 'executive', '', ''),
    ('Leesa Miller', 'Group Chief Financial Officer', 'executive', '', ''),
    ('Olga Merryfull', 'Chief Operating Officer, Workforce Australia and Allied Services', 'executive', '', ''),
])

c('WISE Global Foundation', '33643107082', 'https://wise.org.au/about-us/team/', [
    ('Patsy Toop', 'Chair', 'board', '', ''),
    ('Ernestine Rozario', 'Treasurer', 'board', '', ''),
    ('Zane Duff', 'Director', 'board', '', ''),
    ('John Bateup', 'Director', 'board', '', ''),
])

c('Australian Unity Limited', '23087648888', 'https://www.australianunity.com.au/investor-centre/who-we-are/leadership', [
    ('Kelly Bayer Rosmarin', 'Group Managing Director & CEO', 'executive', '', ''),
    ('Darren Mann', 'Group Executive - Finance & Strategy, Chief Financial Officer', 'executive', '', ''),
    ('Melinda Honig', 'Group Executive - Governance, General Counsel, Company Secretary and Chief Risk Officer', 'executive', '', ''),
    ('Rebecca Harwood', 'Group Executive - Health Insurance', 'executive', '', ''),
    ('Balaji Gopal', 'Group Executive - Wealth & Capital Markets', 'executive', '', ''),
    ('Arthur Zouras', 'Interim Group Executive – Home Health', 'executive', '', ''),
    ('Mark Potter', 'Group Executive - Technology', 'executive', '', ''),
    ('Jee Moon', 'Group Executive - Customer & Marketing', 'executive', '', ''),
    ('Dean Chesterman', 'Group Executive - People & Culture', 'executive', '', ''),
    ('Ant Strong', 'Chief of Staff and General Manager - Strategy & Alignment', 'executive', '', ''),
])

c('Great Barrier Reef Foundation', '82090616443', 'https://www.barrierreef.org/what-we-do/partners/our-board', [
    ('David Thodey', 'Co-Chair', 'board', '', ''),
    ('Martin Parkinson', 'Co-Chair', 'board', '', ''),
    ('Hayley Baillie', 'Director', 'board', '', ''),
    ('Paul Greenfield', 'Director', 'board', '', ''),
    ('Larissa Hale', 'Director', 'board', '', ''),
    ('Cindy Hook', 'Director', 'board', '', ''),
    ('Grant King', 'Director', 'board', '', ''),
    ('Anna Marsden', 'Managing Director', 'board', '', ''),
    ('Larry Marshall', 'Director', 'board', '', ''),
    ('Russell Reichelt', 'Director', 'board', '', ''),
    ('Phillip Strachan', 'Director', 'board', '', ''),
    ('Anthony Sweetman', 'Director', 'board', '', ''),
    ('Jane Wilson', 'Director', 'board', '', ''),
    ('Olivia Wirth', 'Director', 'board', '', ''),
    ('Katherine Woodthorpe', 'Director', 'board', '', ''),
    ('Rob Marcolina', 'Director', 'board', '', ''),
])

c('Serco Australia Pty Limited', '44003677352', 'https://www.serco.com/aspac/about/executive-leadership-team', [
    ('Andrew Head', 'Chief Executive Officer', 'executive', '', ''),
    ('Tiffany Slater', 'Chief of Staff and Strategy & Communications', 'executive', '', ''),
    ('Jaymes Boland-Rudder', 'Managing Director, Middle East and Government Relations', 'executive', '', ''),
    ('Michelle Japp', 'Chief Financial Officer', 'executive', '', ''),
    ('Jennifer Turner', 'General Counsel', 'executive', '', ''),
    ('Heath Chapple', 'Chief Operating Officer', 'executive', '', ''),
    ('Rachel Owens', 'General Manager, Justice', 'executive', '', ''),
    ('Dominique Hardy', 'General Manager, Operations Hub', 'executive', '', ''),
    ('Will Quigley', 'Chief People Officer', 'executive', '', ''),
    ('Jason Richardson', 'Chief Digital Officer', 'executive', '', ''),
], 'The source lists regional Asia Pacific leadership roles.')

c('Medibank Private Limited', '47080890259', 'https://www.medibank.com.au/about/company/board/', [
    ('Mike Wilkins', 'Chair and Independent Non-Executive Director', 'board', '', ''),
    ('Gerard Dalbosco', 'Independent Non-Executive Director', 'board', '', ''),
    ('Peter Everingham', 'Independent Non-Executive Director', 'board', '', ''),
    ('Kathryn Fagg', 'Independent Non-Executive Director', 'board', '', ''),
    ('Jacqueline Hey', 'Independent Non-Executive Director', 'board', '', ''),
    ('Lisa McIntyre', 'Independent Non-Executive Director', 'board', '', ''),
    ('David Koczkar', 'Chief Executive Officer', 'executive', 'May 2021', ''),
    ('Kylie Bishop', 'Group Lead – People, Spaces & Sustainability', 'executive', '', ''),
    ('Milosh Milisavljevic', 'Group Lead – Chief Customer Officer', 'executive', '', ''),
    ('Mei Ramsay', 'Group Lead – Trust, Legal & Company Secretariat and Company Secretary', 'executive', '', ''),
    ('Robert Read', 'Group Lead – Amplar Health', 'executive', '', ''),
    ('Mark Rogers', 'Group Lead – Chief Financial Officer & Group Strategy', 'executive', '', ''),
    ('Rachel Stock', 'Group Lead – Chief Risk Officer', 'executive', 'September 2026', ''),
    ('Meaghan Telford', 'Group Lead – Policy, Advocacy & Reputation', 'executive', '', ''),
    ('Felicia Trewin', 'Group Lead – Data & Technology', 'executive', '', ''),
])

c('Airbus SE', '', 'https://www.airbus.com/en/about-us/our-governance/board-and-board-committees', [
    ('Amparo Moraleda', 'Chair of the Board of Directors of Airbus SE', 'board', '', ''),
    ('Guillaume Faury', 'Chief Executive Officer of Airbus SE', 'board', '', ''),
    ('Jean-Pierre Clamadieu', 'Non-Executive Director', 'board', '',
     'Chairs Ethics, Compliance & Sustainability. Member of Remuneration, Nomination and Governance.'),
    ('Mark Dunkerley', 'Non-Executive Director', 'board', '',
     'Chairs Remuneration, Nomination and Governance. Member of Audit and Ethics, Compliance & Sustainability.'),
    ('Christophe Fouquet', 'Non-Executive Director', 'board', '', ''),
    ('Stephan Gemkow', 'Non-Executive Director', 'board', '',
     'Chairs Audit. Member of Ethics, Compliance & Sustainability.'),
    ('Catherine Guillouard', 'Non-Executive Director', 'board', '',
     'Member of Audit and Ethics, Compliance & Sustainability.'),
    ('Doris Höpke', 'Non-Executive Director', 'board', '',
     'Member of Audit and Remuneration, Nomination and Governance.'),
    ('Irene Rummelhoff', 'Non-Executive Director', 'board', '',
     'Member of Remuneration, Nomination and Governance and Ethics, Compliance & Sustainability.'),
    ('Henriette Hallberg Thygesen', 'Non-Executive Director', 'board', '', 'Member of Audit.'),
    ('Antony Wood', 'Non-Executive Director', 'board', '', 'Member of Ethics, Compliance & Sustainability.'),
    ('Oliver Zipse', 'Non-Executive Director', 'board', '', 'Member of Audit.'),
], 'Dutch Commercial Register 24288945. https://www.afm.nl/nl-nl/sector/registers/meldingenregisters/geplaatst-kapitaal/details?id=2901', acn='')

c('General Dynamics Corporation', '', 'https://www.gd.com/about-gd/leadership/', [
    ('Phebe N. Novakovic', 'Chairman and Chief Executive Officer', 'executive', '', ''),
    ('Danny Deep', 'President, General Dynamics', 'executive', '', ''),
    ('Jason W. Aiken', 'Executive Vice President, Combat and Mission Systems', 'executive', '', ''),
    ('Mark L. Burns', 'Executive Vice President and President, Gulfstream', 'executive', '', ''),
    ('Robert E. Smith', 'Executive Vice President, Marine Systems', 'executive', '', ''),
    ('Shane A. Berg', 'Senior Vice President, External Affairs', 'executive', '', ''),
    ('Gregory S. Gallopoulos', 'Senior Vice President, General Counsel and Secretary', 'executive', '', ''),
    ('Kimberly A. Kuryea', 'Senior Vice President, Chief Financial Officer', 'executive', '', ''),
    ('Christopher J. Brady', 'Vice President and President, Mission Systems', 'executive', '', ''),
    ('Antonio Bueno', 'Vice President and President, European Land Systems', 'executive', '', ''),
    ('Jeremie Caillet', 'Vice President and President, Jet Aviation', 'executive', '', ''),
    ('David J. Carver', 'Vice President and President, NASSCO', 'executive', '', ''),
    ('Amy E. Johnson', 'Vice President and President, GDIT', 'executive', '', ''),
    ('Charles Krugh', 'Vice President and President, Bath Iron Works', 'executive', '', ''),
    ('Dave Paddock', 'Vice President and President, Land Systems', 'executive', '', ''),
    ('Mark Rayha', 'Vice President and President, Electric Boat', 'executive', '', ''),
    ('Josh Thompson', 'Vice President and President, Ordnance and Tactical Systems', 'executive', '', ''),
    ('Nicholas R. Barnaby', 'Vice President, Deputy General Counsel', 'executive', '', ''),
    ('Andy Chen', 'Vice President, Treasurer', 'executive', '', ''),
    ('Kenneth R. Hayduk', 'Vice President, Tax', 'executive', '', ''),
    ('Dana O. Maisano', 'Vice President, Controller', 'executive', '', ''),
    ('Douglas D. Ritter', 'Vice President, Government Relations', 'executive', '', ''),
    ('Nicole M. Shelton', 'Vice President, Investor Relations', 'executive', '', ''),
    ('Erica A. Striebel', 'Vice President, Government Relations', 'executive', '', ''),
], 'US SEC CIK 0000040533. https://www.sec.gov/edgar/browse/?CIK=40533', acn='')

c('Transfield Pty Ltd', '80000305813', 'https://transfield.com.au/management/', [
    ('Luca Belgiorno-Nettis', 'Managing Director', 'executive', '', ''),
    ('Guido Belgiorno-Nettis', 'Managing Director', 'executive', '', ''),
])

c('Raytheon Australia Pty Ltd', '35063709295', 'https://www.raytheonaustralia.com.au/who-we-are/leadership', [
    ('Ohad Katz', 'Managing Director', 'executive', '', ''),
    ('Jim Gardener', 'Chief Operating Officer', 'executive', '', ''),
    ('Andrew Vlass', 'Chief of Requirements & Capabilities', 'executive', '', ''),
    ('Anita Vardanega', 'Chief Financial Officer', 'executive', '', ''),
    ('Michael Edwards', 'Chief Technology Officer', 'executive', '', ''),
    ('Peter Daniel', 'Chief of People & Culture', 'executive', '', ''),
    ('Danielle DeSantis', 'Head of Government Relations', 'executive', '', ''),
    ('Amanda Selway', 'General Manager, Multi Domain Effects', 'executive', '', ''),
    ('Warren Latham', 'General Manager, Maritime Systems', 'executive', '', ''),
    ('Jake Jacobsen', 'General Manager, Defence Support Systems', 'executive', '', ''),
])

c('Downer EDI Limited', '97003872848', 'https://downergroup.com/board-of-directors/', [
    ('Mark Menhinnitt', 'Chair, Independent Non-executive Director', 'board', '', ''),
    ('Peter Tompkins', 'Managing Director & Chief Executive Officer', 'board', '', ''),
    ('Peter Barker', 'Independent Non-executive Director', 'board', '', ''),
    ('Sheridan Broadbent', 'Independent Non-executive Director', 'board', '', ''),
    ('Kerry Gleeson', 'Independent Non-executive Director', 'board', '', ''),
    ('Adelle Howse', 'Independent Non-Executive Director', 'board', '', ''),
    ('Steven MacDonald', 'Independent Non-executive Director', 'board', '', ''),
])

c('Abacus Group Holdings Limited', '31080604619', 'https://abacusgroup.com.au/about-abacus/our-people/', [
    ('Mark Haberlin', 'Chair', 'board', '', ''),
    ('Steven Sewell', 'Managing Director', 'board', '', ''),
    ('Trent Alston', 'Non-Executive Director', 'board', '', ''),
    ('Jingmin Qian', 'Non-Executive Director', 'board', '', ''),
    ('Philip Lewis', 'Non-Executive Director', 'board', '', ''),
    ('Steven Sewell', 'Managing Director', 'executive', '', ''),
    ('Paula Bauchinger', 'Executive General Manager, People & Culture', 'executive', '', ''),
    ('John Courtney', 'Group General Manager, Development', 'executive', '', ''),
    ('Kevin George', 'Group General Manager, Commercial & Fund Manager ABG', 'executive', '', ''),
    ('Cynthia Rouse', 'Executive General Manager, Investor Relations & Communications', 'executive', '', ''),
    ('Gavin Lechem', 'Chief Investment Officer & General Counsel', 'executive', '', ''),
    ('Lawrence Wong', 'Chief Financial Officer', 'executive', 'August 2026', ''),
], 'The source lists the board and executive team for the stapled Abacus Group.')

c('Thales Australia Limited', '66008642751', 'https://www.thalesgroup.com/sites/default/files/2026-05/board-of-directors-and-executive-leadership_thales-australia.pdf', [
    ('Duncan Lewis', 'Chair and Non-Executive Director', 'board', '2020', 'Became Chair on 1 June 2023.'),
    ('Belinda Hutchinson', 'Deputy Chair and Non-Executive Director', 'board', '2015', 'Deputy Chair from January 2026.'),
    ('Jeff Connolly', 'Chief Executive Officer and Director', 'board', '', ''),
    ('Millar Crawford', 'Non-Executive Director', 'board', '', ''),
    ('Alex Cresswell', 'Non-Executive Director', 'board', '', ''),
    ('Chris Jenkins', 'Non-Executive Director', 'board', '', ''),
    ('Warwick Strachan', 'Chief Financial Officer', 'board', '', 'Listed in the board section with his CFO title.'),
    ('Melinda Conrad', 'Deputy Chair and Non-Executive Director', 'board', '', ''),
    ('Jeff Connolly', 'Chief Executive Officer', 'executive', '', ''),
    ('Christine Baker', 'Chief Operating Officer and Acting Managing Director, Australian Munitions', 'executive', '', ''),
    ('Warwick Strachan', 'Chief Financial Officer', 'executive', '', ''),
    ('John Best', 'Chief Technical Officer and Vice President, Technical & Engineering', 'executive', '', ''),
    ('Sean Berry', 'Vice President, Communications', 'executive', '', ''),
    ('Mitch O’Dwyer', 'Vice President, Strategy & Growth', 'executive', '', ''),
    ('Andrew Bartlett', 'Vice President, Above Water Systems', 'executive', '', ''),
    ('Andrew Downes', 'Vice President, Land', 'executive', '', ''),
    ('Troy Stephen', 'Vice President, UWS, SIX and AVS', 'executive', '', ''),
    ('Sarah-Louise Donovan', 'Vice President, Health, Safety & Environment', 'executive', '', ''),
    ('Ronán Carolan', 'Vice President, Human Resources', 'executive', '', ''),
    ('James Couche', 'Vice President, Legal, Contracts & Compliance', 'executive', '', ''),
], 'May 2026 Thales Australia directory. The board section includes Warwick Strachan under his CFO title.')

c('Serendipity (WA) Pty Ltd', '64062160614', 'https://apm.net.au/apm-group/leadership-and-governance', [
    ('Michael Lee Anghie', 'Director', 'board', '', 'Serendipity directorship supplied by the user. The public APM source confirms his group CEO role and reports his name as Michael Anghie.'),
    ('Michael Lee Anghie', 'Group Chief Executive Officer, APM', 'executive', '', ''),
    ('Megan Wynne', 'Founder and Executive Chair, APM', 'executive', '', 'Role is with the broader APM Group.'),
], 'Serendipity (WA) Pty Ltd trades as APM. https://abr.business.gov.au/ABN/View/64062160614')

c("Breakthrough T1D", "40002286553", "https://breakthrought1d.org.au/about-us/leadership-team/", [
    ("Ian Narev", "Chair", "board", "2021", ""),
    ("Matt Rady", "Vice Chair", "board", "2021", ""),
    ("Jonathan Salmon", "Director", "board", "2012", ""),
    ("Tanya Branwhite", "Director", "board", "2020", ""),
    ("Fabienne Mackay", "Director", "board", "2021", ""),
    ("Jacqui Lennon", "Director", "board", "2023", ""),
    ("Philip Gardner", "Director", "board", "2023", ""),
    ("Dion Werbeloff", "Director", "board", "2023", ""),
    ("James Bracey", "Director", "board", "2026", ""),
    ("Sydney Yovic", "Chief Executive Officer", "executive", "", ""),
    ("Dorota Pawlak", "Chief Scientific Officer & Director, T1DCRN", "executive", "",
     "The leadership heading spells her name Dorata. The headshot caption and official summit bio use Dorota. "
     "https://breakthrought1d.org.au/hcp-summit/our-speakers/"),
    ("Suzanne Culph", "Chief Advocacy Officer", "executive", "", ""),
    ("Claire McCarthy", "Chief Development Officer", "executive", "", ""),
    ("David Mutthumani", "Chief Financial Officer", "executive", "", ""),
    ("Mirella Donaldson", "Head of Community Program", "executive", "", ""),
    ("Emma Shipley", "Head of Marketing & Communications", "executive", "", ""),
    ("Anna Pank", "Strategic Advisor", "executive", "", ""),
], "Formerly JDRF Australia. https://abr.business.gov.au/ABN/View/40002286553")

c("Partnerships for Local Action and Community Empowerment Ltd", "33680831234",
  "https://www.placeaustralia.org/who-we-are/our-board/", [
    ("Vanessa Elliott", "Chair", "board", "", ""),
    ("Jane Halton", "Director", "board", "", ""),
    ("Tom Calma", "Director", "board", "", ""),
    ("Natalie Siegel-Brown", "Director", "board", "", ""),
    ("Emily Roper", "Director", "board", "", ""),
], "Known as PLACE.")

c("Volt Group Limited", "62009423189", "https://voltgroup.com.au/board-of-directors/", [
    ("Adam Boyd", "Executive Chairman", "board", "", ""),
    ("Bill Johnston", "Non-Executive Director", "board", "", ""),
    ("Peter Torre", "Non-Executive Director and Company Secretary", "board", "", ""),
    ("Simon Higgins", "Non-Executive Director", "board", "", ""),
    ("James Garwood", "Non-Executive Director", "board", "", ""),
])

c("Science in Australia Gender Equity Ltd", "81637720873",
  "https://sciencegenderequity.org.au/about/our-people-and-governance/", [
    ("Rebecca Murray", "Chair", "board", "", ""),
    ("Heather Watson", "Director", "board", "", ""),
    ("James Johnson", "Director", "board", "", ""),
    ("Katherine Belov", "Director", "board", "", ""),
    ("Julie Tickle", "Director", "board", "", ""),
    ("Kit McMahon", "Director", "board", "", ""),
    ("Khaled Chakli", "Director", "board", "", ""),
    ("Janin Bredehoeft", "Chief Executive Officer", "executive", "December 2022", ""),
    ("Tamzen Armer", "Director, Programs", "executive", "", ""),
    ("Isabelle Kingsley", "Director, Program and Sector Development", "executive", "", ""),
    ("Gail Crimmins", "Chair, Athena Swan Australia Advisory Committee", "committee", "", ""),
    *((name, "Member, Athena Swan Australia Advisory Committee", "committee", "", "") for name in [
        "Andrew J Deeks", "Kumi De Silva", "Melanie Fuller", "Andrew Heap", "Kate Huppatz", "Kay Latham",
        "Sandy O’Sullivan", "Cobie Rudd", "Zlatko Skrbis", "Fiona Stapleton",
    ]),
    *((name, "Member, MRI National Advisory Committee", "committee", "", "") for name in [
        "Saraid Billiards", "Alan Cass", "Ann-Marie Heinrich", "Caroline Homer", "Shane Huntington", "Anushka Patel",
        "Allison Pettit", "Moira Clay", "Helena Teede", "Prue Torrance", "Dena Lyras",
    ]),
    *((name, "Member, TAFE Advisory Committee", "committee", "", "") for name in [
        "Paula Dewhurst", "Mary Faraone", "Vanessa Kissane", "Adam Kilvert", "Chris Koutoulas", "Megan Lilly",
        "Renee Long", "Michelle Hoad", "Saxon Rice", "Craig Robertson",
    ]),
])

c("Village Roadshow Pty Ltd", "43010672054", "https://villageroadshow.com.au/about-us/leadership", [
    ("Peter West", "Executive Chairman & Group Co-CEO", "board", "", ""),
    ("Robert Kirby", "Co-Chairman", "board", "", ""),
    ("Clark Kirby", "Group Co-CEO", "executive", "", ""),
    ("Alistair Bennallack", "Group Chief Operating Officer & Group Chief Financial Officer", "executive", "", ""),
    ("Melissa Hennessy", "General Counsel, Company Secretary & ESG", "executive", "", ""),
    ("Lynne Benzie", "President, Village Roadshow Studios", "executive", "", ""),
    ("David Hill", "Managing Director, Village Cinemas & Intencity", "executive", "", ""),
    ("Carole Brownlee", "Chief Operating Officer, Film Distribution", "executive", "", ""),
    ("Dan Meader", "Chief Executive Officer, Opia", "executive", "", ""),
], "The source lists group and divisional leadership.")

c("Australian Computer Society Incorporated", "53156305487",
  "https://www.acs.org.au/governance/management-committee.html", [
    ("Beau Tydd", "President", "committee", "", ""),
    ("Rod Dilnutt", "Vice-President, Academic (Technical) Boards", "committee", "", ""),
    ("Jerome Chiew", "Vice-President, Community Boards", "committee", "", ""),
    ("Roger Clarke", "Vice-President, Membership Boards", "committee", "", ""),
    ("Nick Brant", "National Treasurer", "committee", "", ""),
    ("Damien Charles", "National Congressional Representative", "committee", "", ""),
    ("Cindy Chung", "National Congressional Representative", "committee", "", ""),
    ("Jacky Hartnett", "National Congressional Representative", "committee", "", ""),
    ("Prins Ralston", "Chief Executive Officer", "executive", "", ""),
], "The source lists ACS Management Committee members and the CEO.", acn="")

# AusTender's largest recipients by total non-cancelled notice value, grouped by ABN.
# Sources checked on 2026-12-05. Where a filing names one director, it is a partial roster.
c("Australian Red Cross Society", "50169561394", "https://www.redcross.org.au/publications/annual-report-FY26/#governance-and-risk", [
    ("Claire Rogers", "Board Chair", "board", "July 2025", "Chair from December 2025."),
    ("Annette Ruhotas Morgan", "Deputy Board Chair", "board", "December 2023", "Deputy Chair from July 2025."),
    ("Mike Ferraro", "Board Member", "board", "July 2025", ""),
    ("Kul Kargil", "Board Member", "board", "July 2025", "Previously known as Kuldeep Singh."),
    ("Chris Kwong", "Board Member", "board", "July 2025", ""),
    ("Louise McCosker", "Board Member", "board", "December 2025", ""),
    ("Brendan Murphy", "Board Member and Lifeblood Chair", "board", "February 2025", ""),
    ("Garry Nolan", "Board Member", "board", "October 2020", ""),
    ("Elizabeth Smith", "Board Member", "board", "April 2023", ""),
    ("Andrea Sutton", "Board Member", "board", "July 2025", ""),
], "FY2026 annual report, governance section, pages 41–43.", acn="")

c("Boeing Defence Australia Ltd", "64006678119", "https://www.boeing.com.au/news/2024/boeing-names-amy-list-as-boeing-defence-australia-leader", [
    ("Amy List", "Managing Director", "board", "February 2024", "Boeing's appointment announcement. The full roster is unverified."),
])

c("Defence Housing Australia", "72968504934", "https://www.directory.gov.au/portfolios/defence/defence-housing-australia/defence-housing-australia-board", [
    ("Robert Lang", "Chair", "board", "October 2023", "Chair from 13 November 2024. Source: https://www.dha.gov.au/about-us/governance/board-of-directors"),
    ("Andrew Jaggers", "Managing Director", "board", "4 February 2025", ""),
    ("Frank Marra", "Non-Executive Director", "board", "22 January 2026", ""),
    ("Andrea Galloway", "Non-Executive Director", "board", "9 February 2026", "Start of the term shown in the Australian Government Directory."),
    ("Leigh Wilton", "Non-Executive Director", "board", "5 December 2025", ""),
    ("Graeme Ross", "Non-Executive Director", "board", "22 January 2026", "Source: https://www.dha.gov.au/about-us/governance/board-of-directors"),
    ("Gai Brodtmann", "Non-Executive Director", "board", "12 February 2024", ""),
], acn="")

c("Australian Postal Corporation", "28864970579", "https://auspost.com.au/about-us/corporate-information/board-of-directors", [
    ("Siobhan McKenna", "Non-Executive Chair", "board", "15 December 2025", ""),
    ("Paul Graham", "Group Chief Executive Officer and Managing Director", "board", "24 September 2021", ""),
    ("Jodie Auster", "Non-Executive Director", "board", "20 August 2026", ""),
    ("Robyn Clubb", "Non-Executive Director", "board", "4 December 2025", ""),
    ("Richard Dammery", "Non-Executive Director", "board", "30 September 2024", ""),
    ("Annastacia Palaszczuk", "Non-Executive Director", "board", "15 August 2024", ""),
    ("Brendon Riley", "Non-Executive Director", "board", "20 August 2026", ""),
], "Roster from Australia Post. Appointment dates checked against the Australian Government Directory.", acn="")

c("BAE Systems Australia Limited", "29008423005", "https://www.baesystems.com/en/sustainability/sustainability-reporting/australian-modern-slavery-statement", [
    ("Craig Lockhart", "Chief Executive Officer and Director", "board", "", "Named as a director in the modern slavery statement signed on 19 June 2026."),
], "The Australian statement identifies its signatory. The full roster is unverified.")

c("Airbus Australia Pacific Limited", "68003035470", "https://ols.oir.qld.gov.au/licence-register/details/?id=2b74bf41-3111-ef11-9f8a-002248933af1", [
    ("Christian Venzal", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("Sharlene Lake", "Director", "board", "", "Listed on the Queensland labour hire licence."),
])

c("Raytheon Australia Pty Ltd", "35063709295", "https://modernslaveryregister.gov.au/statements/3fA62AZNEVE0o3E/pdf/#page=13", [
    ("Ohad Katz", "Managing Director", "board", "", "Signed the 2024 statement in May 2025. RTX still named him in this role in September 2026."),
], "The full roster is unverified.")

c("Serco Australia Pty Limited", "44003677352", "https://ols.oir.qld.gov.au/licence-register/details/?id=05aed7bd-3018-ea11-a811-000d3a6a9918", [
    ("Andrew Head", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("William Quigley", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("Michelle Japp", "Director", "board", "", "Listed on the Queensland labour hire licence."),
])

c("IBM Australia Ltd", "79000024733", "https://ols.oir.qld.gov.au/licence-register/details/?id=750e80a6-eda6-e811-a87e-000d3ad07e6c", [
    ("Stephen Braim", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("Jason Codespoti", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("Nicholas Flood", "Director", "board", "", "Listed on the Queensland labour hire licence."),
    ("Belinda Lewis", "Director", "board", "", "Listed on the Queensland labour hire licence."),
])

c("ASC Pty Ltd", "64008605034", "https://www.asc.com.au/about-asc/our-board/", [
    ("Jim McDowell", "Chair", "board", "September 2025", "Chair from 1 January 2026."),
    ("Geoff Rohrsheim", "Non-Executive Director", "board", "March 2019", ""),
    ("Janis Cocking", "Non-Executive Director", "board", "January 2023", ""),
    ("Alice Williams", "Non-Executive Director", "board", "April 2023", ""),
    ("Jonathan Simcock", "Non-Executive Director", "board", "November 2025", ""),
    ("Debra Counsell", "Non-Executive Director", "board", "March 2026", ""),
])

c("Lendlease Construction Pty Limited", "97000098162", "https://www.businesscheck.co.nz/ltd/9429039804006/", [
    ("Antonio Mark Costantino", "Director", "board", "19 December 2005", "Listed on the New Zealand overseas-company register mirror."),
    ("Bill Alexandrakis", "Director", "board", "7 November 2019", "Listed on the New Zealand overseas-company register mirror."),
    ("Christopher Sofatzis", "Director", "board", "22 December 2021", "Listed on the New Zealand overseas-company register mirror."),
    ("Lavendra Selvamaheswaran", "Director", "board", "22 December 2021", "Listed on the New Zealand overseas-company register mirror."),
    ("Stephanie Anne Graham", "Director", "board", "10 February 2025", "Listed on the New Zealand overseas-company register mirror."),
], "Formerly Lend Lease Building Pty Ltd. New Zealand overseas registration 285174.")

c("Data#3 Limited", "31010545267", "https://investor.data3.com/investor-centre/?page=Board-Profiles", [
    ("Mark Gray", "Non-Executive Chair", "board", "2017", "Chair from 31 October 2023."),
    ("Brad Colledge", "Chief Executive Officer and Managing Director", "board", "1 March 2024", ""),
    ("Laurence Baynham", "Non-Executive Director", "board", "1 July 2025", "Rejoined the board as a non-executive director."),
    ("Diana Eilert", "Non-Executive Director", "board", "1 July 2025", ""),
    ("Mark Esler", "Non-Executive Director", "board", "2019", "Rejoined the board in 2019."),
    ("Bronwyn Morris", "Non-Executive Director", "board", "1 December 2024", ""),
])

c("Leidos Australia Pty Limited", "79612590155", "https://www.leidos.com/sites/leidos/files/2024-07/Leidos%20Australia%20Modern%20Slavery%20Statement%20_FY%202024_0.pdf#page=10", [
    ("Paul Chase", "Chief Executive and Director", "board", "", "Named as a director in the FY2024 statement. Leidos continues to list him as Australian Chief Executive."),
], "The full roster is unverified.")

c("DT Global Asia Pacific Pty Ltd", "23006170869", "https://modernslaveryregister.gov.au/statements/O8J8c8hoSGSrJgt/pdf/#page=7", [
    ("Joanne Choe", "Managing Director", "board", "", "Named in the FY2023–24 statement and on the current Asia Pacific leadership page."),
    ("Gerome Rich", "Director", "board", "", "Named in the FY2023–24 statement. Continued tenure is unverified."),
], "Formerly Cardno Emerging Markets (Australia) Pty Ltd. The joint statement lists officeholders for the Australian reporting entities.")

c("Rheinmetall Defence Australia Pty Ltd", "62137668092", "https://www.rheinmetall.com/en/media/news-watch/news/2026/10/2026-10-06-rheinmetall-integrates-human-machine-teaming-into-armoured-vehicles", [
    ("Nathan Poyner", "Managing Director", "board", "", "Named as managing director in October 2026. Also signed the entity's 2023 modern slavery statement."),
], "The full roster is unverified.")

c("Telstra Corporation Limited", "33051775556", "https://links.sgx.com/FileOpen/SGX24_36%20InfraCo%20full%20year%20results.ashx?App=Announcement&FileID=819235#page=3", [
    ("Brendon Riley", "Chair and Director (FY2024)", "board", "1 January 2023", "The FY2024 directors' report names him as chair. He retired as InfraCo CEO in September 2025."),
    ("Douglas Rogerson", "Director (FY2024)", "board", "1 January 2023", "Current tenure is unverified."),
    ("Kathryn Jones", "Director (FY2024)", "board", "1 January 2023", "Current tenure is unverified."),
    ("Rachel Johnson-Kelly", "Former Director", "board", "1 January 2023", "Ceased on 29 September 2023."),
], "Historical FY2024 directors' report for this legal entity. The current board is unverified.")

c("Hanwha Defense Australia Pty Ltd", "76630335616", "https://hanwha-defence.com.au/news/hanwha-defence-australia-appoints-ben-hudson-as-managing-director", [
    ("Ben Hudson", "Former Managing Director", "board", "2 June 2025", "Donghyeon Kim succeeded Hudson as CEO in May 2026. The announcement identifies Kim as CEO."),
], "The current board is unverified.")

c("Lockheed Martin Australia Pty Limited", "30008425509", "https://lockheedmartinau.mediaroom.com/2016-06-09-the-hon-kim-beazley-ac-joins-lockheed-martin-australia-board", [
    ("Kim Beazley", "Former Board Member", "board", "June 2016", "Kim Christian Beazley, former federal deputy prime minister."),
    ("Amanda Vanstone", "Former Board Member", "board", "December 2018", "Source: https://lockheedmartinau.mediaroom.com/20181205-The-Hon-Amanda-Vanstone-Joins-Lockheed-Martin-Australia-Board"),
    ("Geoff Brown", "Former Director", "board", "", "Listed as a Lockheed Martin Australia director in the 2020 Quickstep directors' report. Source: https://announcements.asx.com.au/asxpdf/20210415/pdf/44vkwb7dppf0xz.pdf#page=8"),
], "Historical appointments. The current board is unverified.")

c("Bupa Health Services Pty Ltd", "50003098655", "https://www.vsk.org.au/wp-content/uploads/2014/06/VSK_AnnualReport_2015-v9SCREEN_Singles.pdf#page=42", [
    ("Hisham El-Ansary", "Former Managing Director", "board", "", "His biography in the Very Special Kids 2015 annual report names him as Managing Director of Bupa Health Services."),
], "Historical appointment. The current board is unverified.")

c("Ventia Australia Pty Ltd", "11093114553", "https://files.dcu.nsw.gov.au/homes-nsw/class-3-contracts/ventia-rapm-contract-consolidated-redacted.pdf#page=12", [
    ("Rebecca Tweedie", "Director and Company Secretary (2024)", "board", "", "Named on the execution page of the Homes NSW maintenance contract. Current tenure is unverified."),
], "Historical contract signatory. The current board is unverified.")

c("Spotless Facility Services Pty Ltd", "83072293880", "https://files.dcu.nsw.gov.au/homes-nsw/class-3-contracts/spotless-rapm-contract-consolidated-redacted.pdf#page=12", [
    ("Malcolm Ashcroft", "Director (2024)", "board", "", "Named on the execution page of the June 2024 Homes NSW maintenance contract. Current tenure is unverified."),
    ("Robert Regan", "Director and Company Secretary (2024)", "board", "", "Named on the execution page of the June 2024 Homes NSW maintenance contract. Current tenure is unverified."),
], "Historical contract signatories. The current board is unverified.")

c("Austal Defence Shipbuilding Australia Pty Ltd", "86689561797", "https://announcements.asx.com.au/asxpdf/20260831/pdf/073gjldf7xv019.pdf#page=179", [],
  "The FY2026 Austal Limited annual report identifies this subsidiary. Its directors could not be verified from the public sources reviewed.")

c("Jones Lang LaSalle (ACT) Pty Limited", "69008585260", "https://modernslaveryregister.gov.au/statements/28550/", [],
  "The 2025 joint modern slavery filing names this entity. It does not identify its directors.")

c("CSL Behring (Australia) Pty Ltd", "48160734761", "https://modernslaveryregister.gov.au/statements/21LvEVk3Yf2fPpY/pdf/#page=11", [],
  "The FY2025 modern slavery statement gives the approving board and signatory for CSL Limited. Directors of this subsidiary could not be verified.")

# Top GrantConnect recipients by total reported award value, grouped by ABN.
def governing_body(company, abn, url, members, notes="", acn=None):
    def member(name, role, appointed="", detail=""):
        return name, role, "board", appointed, detail

    c(company, abn, url, [member(*entry) for entry in members], notes, acn)


governing_body("WA Primary Health Alliance Limited", "11602416697", "https://www.wapha.org.au/our-board/", [
    ("Richard Choong", "Chair"),
    ("Tony Ahern", "Director"),
    ("Rod Astbury", "Director"),
    ("Jane den Hollander", "Director"),
    ("Diana Forsyth", "Director"),
    ("Melanie Robinson", "Director"),
    ("Stephen Wragg", "Director"),
    ("Damien Zilm", "Director"),
    ("Liza Houghton", "Director"),
    ("Brian Roche", "Director"),
])

governing_body("University of Melbourne", "84002705224", "https://about.unimelb.edu.au/leadership/chancellor/university-council", [
    ("Jane Hansen", "Chancellor"),
    ("Carolyn Evans", "Vice-Chancellor"),
    ("David Shallcross", "President of the Academic Board"),
    ("Helen Szoke", "Deputy Chancellor"),
    ("Raphael Arndt", "Council Member"),
    ("Tim Goodwin", "Council Member"),
    ("Iain Ross", "Council Member"),
    ("Nadia Carlin", "Council Member"),
    ("Andrew Cuthbertson", "Deputy Chancellor"),
    ("Andrew Sisson", "Council Member"),
    ("Matthew Harrison", "Staff-Elected Council Member"),
    ("Kevin Li", "Student-Elected Council Member"),
    ("Daniel Motika", "Student-Elected Council Member"),
], "The University Council is the statutory governing body.", acn="")

governing_body("Royal Flying Doctor Service of Australia", "74438059643", "https://www.flyingdoctor.org.au/about-the-rfds/governance/", [
    ("Tracey Hayes", "Federation Board Chair and Independent Director"),
    ("John O’Donnell", "Deputy Federation Chair and Independent Director"),
    ("Kieran Chilcott", "Independent Director"),
    ("Peter de Cure", "Federation Board Member, SA and NT Nominee"),
    ("Brendan Richards", "Federation Board Member, Victoria Nominee"),
    ("Saranne Cooke", "Federation Board Member, South Eastern Nominee"),
    ("Caroline Wells", "Federation Board Member, Tasmania Nominee"),
    ("Georgie Somerset", "Federation Board Member, Queensland Nominee"),
    ("Tim Shackleton", "Federation Board Member, Western Operations Nominee"),
], "National federation board. RFDS sections are separate legal entities.", acn="004213067")

governing_body("Australian Rail Track Corporation Limited", "75081455754", "https://www.directory.gov.au/portfolios/infrastructure-transport-regional-development-communications-sport-arts/australian-rail-track-corporation-limited/australian-rail-track-corporation-limited-board", [
    ("Peter Duncan", "Chair", "31 January 2023", "Reappointed for a new term from 31 January 2026. Source: https://www.artc.com.au/about/directors/"),
    ("Ingilby Dickson", "Non-Executive Director", "30 March 2025"),
    ("Janet Finlay", "Non-Executive Director", "17 March 2025"),
    ("Michael Carter", "Non-Executive Director", "17 March 2025"),
    ("Jill Rossouw", "Non-Executive Director", "30 March 2025"),
    ("Collette Burke", "Non-Executive Director", "30 January 2026"),
    ("Marlene Kanga", "Non-Executive Director", "30 March 2025"),
    ("Wayne Johnson", "Chief Executive Officer and Managing Director", "13 December 2023"),
], "Dates refer to the listed government appointment terms.")

governing_body("The University of Sydney", "15211513464", "https://www.sydney.edu.au/about-us/leadership-and-governance/governance/senate/our-senate-fellows.html", [
    ("David Thodey", "Chancellor and Chair of Senate", "1 July 2024"),
    ("Mark Scott", "Vice-Chancellor and President", "July 2021"),
    ("Jane Hanrahan", "Chair of the Academic Board"),
    ("Tom Calma", "External Fellow of Senate"),
    ("Shirley Chowdhary", "Pro-Chancellor and External Fellow of Senate"),
    ("Jason Yat-sen Li", "Pro-Chancellor and External Fellow of Senate"),
    ("Susan Lloyd-Hurwitz", "External Fellow of Senate"),
    ("Robin Low", "External Fellow of Senate", "1 December 2026"),
    ("Karen Moses", "External Fellow of Senate"),
    ("Alan Pettigrew", "Deputy Chancellor and External Fellow of Senate"),
    ("Edwina Grose", "Staff-Elected Fellow of Senate"),
    ("Joel Negin", "Staff-Elected Fellow of Senate"),
    ("Ben Saul", "Staff-Elected Fellow of Senate"),
    ("Weihong Liang", "Student-Elected Fellow of Senate"),
    ("Benjamin Dennis", "Student-Elected Fellow of Senate"),
], "The Senate is the University's statutory governing body.", acn="")

governing_body("Healthdirect Australia Ltd", "28118291044", "https://about.healthdirect.gov.au/who-we-are/board", [
    ("Christine Kilpatrick", "Chair"),
    ("Stephen Duckett", "Director"),
    ("Emily Kirkpatrick", "Director"),
    ("Peter Lewinsky", "Director"),
    ("Liz MacLeod", "Director"),
    ("Sabrina Walsh", "Director"),
    ("Jo Willoughby", "Director", "1 February 2026", "Source: https://about.healthdirect.gov.au/resources/news/new-director-appointed-to-healthdirect-australia"),
])

governing_body("Adelaide Primary Health Network Limited", "18155472067", "https://adelaidephn.com.au/about/our-team", [
    ("Melanie Smith", "Chair"),
    ("Linda Abrams-South", "Director"),
    ("Claudia Goldsmith", "Director"),
    ("Scott Williams", "Director"),
    ("Peter Del Fante", "Director"),
    ("Shane Mohor", "Director"),
    ("Olga Polikina", "Director"),
    ("Mary Patetsos", "Director"),
    ("Lorraine Sheppard", "Director"),
])

governing_body("University of New South Wales", "57195873179", "https://www.unsw.edu.au/governance/council-committees/council-committees-membership", [
    ("Warwick Negus", "Chancellor"),
    ("Attila Brungs", "Vice-Chancellor and President"),
    ("Alex Steel", "President of the Academic Board"),
    ("Elizabeth Cheeseman", "Council Member"),
    ("Maxine Ryan", "Council Member"),
    ("Luan Atkinson", "Council Member"),
    ("Glyn Davis", "Council Member"),
    ("James Hooke", "Council Member"),
    ("Mark Johnson", "Deputy Chancellor"),
    ("Lana Tatour", "Academic Staff Council Member"),
    ("Ntina Tzouvala", "Academic Staff Council Member"),
    ("Tomas Kaiser", "Professional Staff Council Member"),
    ("Thomas Johnston", "Undergraduate Council Member"),
    ("Suhail Rashid Bhat", "Postgraduate Council Member"),
], "The University Council is the statutory governing body. Roster published as at 3 December 2026.", acn="")

governing_body("The University of Queensland", "63942912684", "https://senate.uq.edu.au/composition-36th-senate-2026-2029", [
    ("Mary O’Kane", "Chancellor"),
    ("Deborah Terry", "Vice-Chancellor and President"),
    ("Lydia Kavanagh", "President of the Academic Board"),
    ("Julieanne Alroe", "Senate Member"),
    ("Charmaine Chalmers", "Senate Member"),
    ("Rob Jones", "Senate Member"),
    ("Jason Titman", "Senate Member"),
    ("Ryan Haddrick", "Senate Member"),
    ("Rachael Cronin", "Senate Member"),
    ("Carol Dickenson", "Senate Member"),
    ("Ian Walker", "Senate Member"),
    ("Greg Hainge", "Academic Board Representative on Senate"),
    ("Kristen Lyons", "Academic Staff Representative on Senate"),
    ("Dino Willox", "Professional Staff Representative on Senate"),
    ("Richard Liu", "Postgraduate Representative on Senate"),
    ("Eric Jiwoo Yun", "Undergraduate Representative on Senate"),
    ("Sallyanne Atkinson", "Graduate Representative on Senate"),
    ("Lee Richard Duffield", "Graduate Representative on Senate"),
    ("Annastacia Palaszczuk", "Graduate Representative on Senate"),
    ("Anne Cross", "Senate Member"),
    ("Tonianne Dwyer", "Deputy Chancellor"),
    ("Nathan Jarro", "Senate Member"),
], "The Senate is the University's statutory governing body. Roster for the 36th Senate, 2026–2029.", acn="")

governing_body("Health Network Northern Territory Ltd", "17158970480", "https://ntphn.org.au/about-us/who-we-are/our-board/", [
    ("David Blair", "Chair"),
    ("Sue Korner", "Deputy Chair"),
    ("Kylie Stothers", "Director"),
    ("Simone Raye", "Director"),
    ("Helen Bowden", "Director"),
    ("Sean Taylor", "Director"),
    ("Leeanne Caton", "Director"),
    ("Allison Grierson", "Director"),
    ("Steve Rossingh", "Director"),
])

governing_body("Melbourne Primary Care Network Limited", "93153323436", "https://nwmphn.org.au/about-nwmphn/governance-and-leadership/board/", [
    ("Damian Ferrie", "Chair"),
    ("Elizabeth Kennedy", "Deputy Chair"),
    ("Abiola Akinbiyi", "Non-Executive Director"),
    ("Kathy Alexander", "Non-Executive Director"),
    ("Chien Ho", "Non-Executive Director"),
    ("Nancy Huang", "Non-Executive Director"),
    ("Genevieve Overell", "Non-Executive Director"),
    ("Lena Sanci", "Non-Executive Director"),
    ("Andrew Way", "Non-Executive Director"),
], "Trades as North Western Melbourne Primary Health Network.")

governing_body("HammondCare Limited", "48000026219", "https://www.hammond.com.au/our-board", [
    ("Peter Bailey", "Chair"),
    ("Linda Justin", "Deputy Chair"),
    ("Kate Thomas", "Director"),
    ("Adrian Blake", "Director"),
    ("Joanne Lewis", "Director"),
    ("Carl Gunther", "Director"),
    ("Kathryn Hinde", "Director"),
    ("Richard Jamieson", "Director"),
    ("Seamus van der Westhuizen", "Director"),
])

governing_body("North Queensland Primary Healthcare Network Limited", "35605757640", "https://nqphn.com.au/about-us/board-and-governance/board-directors/", [
    ("Jeff Stewart-Harris", "Chair", "16 November 2023"),
    ("Sharon Kelly", "Deputy Chair", "16 November 2023"),
    ("Suzanne Andrews", "Director (Departing)", "10 October 2017", "Departure at the end of her final term was announced on 1 December 2026. Source: https://nqphn.com.au/news/director-suzanne-andrews-farewells-the-nqphn-board/"),
    ("Tara Diversi", "Director", "12 November 2020"),
    ("Michelle Hardy", "Director", "28 November 2024"),
    ("Konrad Kangru", "Director", "25 November 2022"),
    ("Tanika Parker", "Director", "28 November 2024"),
    ("Toni Weller", "Director", "28 November 2024"),
    ("Gerard Wyvill", "Director", "28 November 2024"),
    ("Joy Savage", "Director"),
], "The board page was checked alongside the December 2026 farewell announcement.")

governing_body("SA Rural Health Network Limited", "27152430914", "https://www.countrysaphn.com.au/about-us/board/", [
    ("Simon Lockwood", "Chair"),
    ("Kirsten Sargeson", "Director"),
    ("Lee Martinez", "Director"),
    ("Jill Coombe", "Director"),
    ("David Lam", "Director"),
    ("Svetlana Bogomolova", "Director"),
    ("Antoinette Liddell", "Director"),
], "Trades as Country SA PHN.")

governing_body("National Aerial Firefighting Centre", "96105736392", "https://nafc.org.au/wp-content/uploads/2018/01/NAFC-AR-2017-final-ebook.pdf#page=46", [
    ("Greg Nettleton", "Chair (FY2017)"),
    ("Gavin Freeman", "Director (FY2017)"),
    ("Steven Warrington", "Director (FY2017)", "25 November 2016"),
    ("Shane Fitzsimmons", "Director (FY2017)"),
    ("Stephen Fewster", "Director (FY2017)"),
    ("Collene Bremner", "Director (FY2017)", "25 May 2017"),
    ("Dominic Lane", "Director (FY2017)"),
    ("Michael Wassing", "Director (FY2017)"),
], "Directors as at 30 June 2017. The centre merged into AFAC in 2018 and the grant recipient's ABN was cancelled in November 2022.")

governing_body("The Uniting Church in Australia Property Trust (Q.)", "25548385225", "https://ucaqld.com.au/synod-in-session/day-3-39th-queensland-synod-confirms-key-appointments-and-assembly-representatives/", [
    ("Allan Hanson", "Property Trust Chair"),
    ("Thea Madigan", "Property Trust Secretary and Member"),
    ("Elaine Rae", "Property Trust Member"),
    ("Paul O’Donohue", "Property Trust Member"),
    ("Reg Gulley", "Property Trust Member"),
    ("Dale Ham", "Property Trust Member"),
    ("Bruce Moore", "Ex Officio Property Trust Member, Moderator", "", "Source: https://ucaqld.com.au/about/"),
    ("Adam McIntosh", "Ex Officio Property Trust Member, General Secretary", "", "Source: https://ucaqld.com.au/about/"),
], "Elections from the 39th Queensland Synod in October 2026. The 38th Synod property report identifies the ex officio offices.", acn="")

governing_body("Sunshine Coast Health Network Ltd.", "21156526706", "https://c2coast.org.au/about/our-people/", [
    ("Shea Spierings", "Chair", "October 2020"),
    ("Anna Vanderstaay", "Director", "November 2026"),
    ("Megan Daniels", "Director", "November 2025"),
    ("Michael Walsh", "Director", "July 2025"),
    ("Paul White", "Director", "May 2023"),
    ("Karen Murphy", "Director", "November 2023"),
    ("David Conry", "Director", "July 2012"),
], "Trades as Country to Coast Queensland.")

governing_body("The Royal Australian College of General Practitioners Limited", "34000223807", "https://medtree.com.au/news/dr-ramya-raman-takes-over-as-racgp-president", [
    ("Ramya Raman", "President and Director", "", "Became President at the 69th AGM on 19 November 2026."),
    ("Rebekah Hoffman", "Vice-President and Director"),
    ("Siân Goodson", "Board Chair and South Australia Faculty Chair"),
    ("Rebecca Loveridge", "Deputy Board Chair and GPs in Training Faculty Chair"),
    ("Rodney Omond", "Director and Rural Faculty Chair"),
    ("Karen Nicholls", "Director and Aboriginal and Torres Strait Islander Health Faculty Chair"),
    ("Cath Hester", "Director and Queensland Faculty Chair"),
    ("Julia Rawlinson", "Director and Western Australia Faculty Chair"),
    ("Emmanuel Anthony", "Director and Victoria Faculty Chair"),
    ("Toby Gardner", "Director and Tasmania Faculty Chair"),
    ("Sam Heard", "Director and Northern Territory Faculty Chair"),
    ("Jeremy Hudson", "Director and Specific Interests Faculty Chair"),
    ("Scott King", "Co-opted Independent Director"),
    ("Greg Booker", "Co-opted Independent Director"),
], "69th RACGP Board following the November 2026 AGM.")

governing_body("Monash University", "12377614012", "https://www.monash.edu/__data/assets/pdf_file/0011/4478843/Membership-of-Council-Committees-2026_1-November-2026.pdf", [
    ("Megan Clark", "Chancellor"),
    ("Sharon Pickering", "Vice-Chancellor and President"),
    ("Carla Wilkin", "President of the Academic Board"),
    ("Geraldine Johns-Putra", "Deputy Chancellor"),
    ("Peter Marriott", "Deputy Chancellor"),
    ("Jenny Samms", "Deputy Chancellor"),
    ("Pitsa Binnion", "Council Member"),
    ("Gillian Sparkes", "Council Member"),
    ("Steven Skala", "Council Member"),
    ("Edwina Cornish", "Council Member"),
    ("Tony Johnson", "Council Member"),
    ("Rochelle Hine", "Staff-Elected Council Member", "", "Announced in the 2026 election results. Term start was unverified. Source: https://www.monash.edu/execserv/council/university-council-elections"),
    ("Leroy Van Schellebeck", "Student-Elected Council Member", "", "Announced in the 2026 election results. Term start was unverified. Source: https://www.monash.edu/execserv/council/university-council-elections"),
], "The University Council is the statutory governing body. November 2026 committee schedule and 2026 election results.", acn="")

governing_body("South Eastern Melbourne Primary Health Network Ltd.", "65603858751", "https://annualreport2025.semphn.org.au/about-this-report", [
    ("Sue Renkin", "Chair (FY2025)"),
    ("Tony Clarkson", "Board Member (FY2025)"),
    ("Julie Thompson", "Board Member (FY2025)"),
    ("Sue Banks", "Board Member (FY2025)"),
    ("Udani Reets", "Board Member (FY2025)"),
    ("Katerina Karanikolopoulos", "Board Member (FY2025)"),
    ("Cris Massis", "Board Member (FY2025)", "20 November 2024"),
    ("Kirstan Corben", "Board Member (FY2025)", "20 November 2024"),
    ("Tim Ross", "Board Member (FY2025)", "20 November 2024"),
], "FY2025 annual report roster. The full December 2026 roster is unverified.")

c("Australian Unity Home Care Service Pty Ltd", "73609694475",
  "https://www.australianunity.com.au/-/media/rebrandcorporate/documents/boards-and-charters/australian-unity-modern-slavery-statement-2025.pdf#page=11", [],
  "The joint statement identifies the Home Care Service as a reporting entity and names the parent board that approved it. The subsidiary's directors could not be verified.")

governing_body("HNECC Limited", "51604341362", "https://d34ae0kamx009d.cloudfront.net/assets/src/uploads/images/HNECC-PHN-Reconciliation-Action-Plan-July-2025.pdf#page=22", [
    ("Wendy Machin", "Chair (2025)"),
    ("Anita Watts", "Board Member (2025)"),
    ("Trent Watson", "Board Member (2025)"),
    ("Elizabeth Ward", "Board Member (2025)"),
    ("Bradley Twynham", "Board Member (2025)"),
    ("Edwina Sharrock", "Board Member (2025)"),
    ("Tracey McCosker", "Board Member (2025)"),
    ("Jude Constable", "Board Member (2025)"),
    ("Stephanie Short", "Board Member (2025)"),
    ("Rohana Wanasinghe", "Board Member (2025)"),
], "Board as identified in the July 2025 reconciliation action plan. The full December 2026 roster is unverified.")
