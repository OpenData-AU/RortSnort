"""Party officials transcribed from the pages downloaded on 2026-12-03.
Tuple layout: (person_name, start, end, notes). Dates as written on the source; normalised by build script."""

W = "https://en.wikipedia.org/wiki/"
ALP = "Australian Labor Party"
LIB = "Liberal Party of Australia"
NSW = "Liberal Party of Australia, NSW Division"
VIC = "Liberal Party of Australia (Victorian Division)"
LNP = "Liberal National Party of Queensland"
WA = "Liberal Party (W.A. Division) Inc"
SA = "Liberal Party of Australia (S.A. Division)"

GROUPS = []  # (party, branch, role, source_url, rows)


def g(party, branch, role, url, rows):
    GROUPS.append((party, branch, role, url, rows))


# ---------------------------------------------------------------- ALP national
ALP_SITE = "https://www.alp.org.au/about/national-executive/"
ALP_WIKI = W + "Australian_Labor_Party_National_Executive"
g(ALP, "federal", "president", ALP_WIKI, [
    ("Thomas Givens", "1915", "1916", ""), ("Jack Holloway", "1916", "1922", ""),
    ("Richard Sumner", "1922", "30 April 1924", ""), ("Joseph Hannan", "30 April 1924", "1928", ""),
    ("James Kenneally", "1928", "1936", ""), ("Norman Makin", "1936", "1938", ""),
    ("Clarrie Fallon", "1938", "June 1944", ""), ("Fred Walsh", "14 February 1945", "29 November 1946", ""),
    ("Abner McAlpine", "29 November 1946", "1950", ""), ("John Ferguson", "1950", "1953", ""),
    ("Denis Lovegrove", "1953", "1 May 1955", ""), ("Joe Chamberlain", "1 May 1955", "1961", ""),
    ("Vic Stout", "February 1961", "July 1961", ""), ("Bill Colbourne", "July 1961", "July 1962", ""),
    ("Jim Keeffe", "July 1962", "August 1970", ""), ("Tom Burns", "August 1970", "7 June 1973", ""),
    ("Bob Hawke", "7 June 1973", "2 August 1978", ""), ("Neil Batt", "2 August 1978", "8 September 1980", ""),
    ("Neville Wran", "8 September 1980", "3 July 1986", ""), ("Mick Young", "3 July 1986", "7 April 1988", ""),
    ("John Bannon", "7 April 1988", "25 June 1991", ""), ("Stephen Loosley", "25 June 1991", "6 June 1992", ""),
    ("Barry Jones", "6 June 1992", "31 July 2000", ""), ("Greg Sword", "31 July 2000", "1 January 2004", ""),
    ("Carmen Lawrence", "1 January 2004", "1 January 2005", ""), ("Barry Jones", "1 January 2005", "28 January 2006", "second term"),
    ("Warren Mundine", "28 January 2006", "10 January 2007", ""), ("John Faulkner", "10 January 2007", "27 February 2008", ""),
    ("Mike Rann", "27 February 2008", "27 December 2008", ""), ("Linda Burney", "27 December 2008", "30 July 2009", ""),
    ("Michael Williamson", "30 July 2009", "August 2010", ""), ("Anna Bligh", "August 2010", "1 July 2011", ""),
    ("Jenny McAllister", "1 July 2011", "17 June 2015", ""), ("Mark Butler", "17 June 2015", "18 June 2018", ""),
    ("Wayne Swan", "18 June 2018", "23 July 2026", ""),
    ("Kate Ellis", "23 July 2026", "", "Current; also listed on alp.org.au National Executive page"),
])
g(ALP, "federal", "secretary", ALP_WIKI, [
    ("Arch Stewart", "1915", "1925", ""), ("Daniel McNamara", "1926", "1946", ""), ("Pat Kennelly", "1946", "1954", ""),
    ("Jack Schmella", "1954", "1960", ""), ("Joe Chamberlain", "1960", "1963", ""), ("Cyril Wyndham", "1963", "1969", ""),
    ("Mick Young", "1969", "1973", ""), ("David Combe", "1973", "1981", ""), ("Bob McMullan", "1981", "1988", ""),
    ("Bob Hogg", "1988", "1993", ""), ("Gary Gray", "1993", "2000", ""), ("Geoff Walsh", "2000", "2003", ""),
    ("Tim Gartrell", "2 September 2003", "20 September 2008", ""), ("Karl Bitar", "17 October 2008", "16 March 2011", ""),
    ("George Wright", "19 April 2011", "30 August 2016", ""), ("Noah Carroll", "26 September 2016", "26 July 2019", ""),
    ("Paul Erickson", "16 August 2019", "", "Current National Secretary"),
])
g(ALP, "federal", "vice_president", ALP_SITE, [
    ("Mich-Elle Myers", "", "", "Current National Vice President (non-voting)"),
    ("Rhiannyn Douglas", "", "", "Current National Vice President (non-voting)"),
])
_ne = [
    ("Anthony Albanese", "Leader, Federal Parliamentary Labor Party"),
    ("Chris Hancock", "Australian Young Labor President (non-voting)"),
    ("Nyat Mulugeta", "National Labor Women's Network co-convenor (non-voting)"),
    ("Emily McMillan", "National Labor Women's Network co-convenor (non-voting)"),
    ("Tim Ayres", "Senator for NSW"),
    ("Gary Bullock", "National Secretary, United Workers Union"),
    ("Raff Ciccone", "Senator for Victoria"),
    ("Julie Collins", "MP for Franklin"),
    ("Sandra Doumit", "National Vice-president, Australian Workers' Union"),
    ("Kate Doust", "MLC, Western Australia"),
    ("Gerard Dwyer", "National Secretary, SDA"),
    ("Emeline Gaske", "National Secretary, Australian Services Union"),
    ("Karen Grogan", "Senator for SA"),
    ("Jo Haylen", "NSW MP; on alp.org.au list but not on the Wikipedia list"),
    ("Gerard Hayes", "National President, Health Services Union"),
    ("Julian Hill", "MP for Bruce"),
    ("Graeme Kelly", "General Secretary, United Services Union"),
    ("Josh Peak", "Secretary, SDA SA-NT"),
    ("Sam Rae", "MP for Hawke"),
    ("Stacey Schinnerl", "Secretary, AWU Queensland"),
    ("Carolyn Smith", "Secretary, United Workers Union WA"),
    ("Wendy Streets", "National President, Finance Sector Union"),
    ("Shannon Threlfall-Clarke", "AWU Victoria"),
    ("Dylan Wight", "MLA for Tarneit (Vic)"),
]
g(ALP, "federal", "national_executive_member", ALP_SITE, [(n, "", "", note) for n, note in _ne])
g(ALP, "federal", "national_executive_member", ALP_WIKI, [
    ("Melissa Donnelly", "", "", "National Secretary, CPSU; on the Wikipedia list but not on alp.org.au (2026-12-03)"),
])

# ---------------------------------------------------------------- Liberal federal
LIB_SITE = "https://www.liberal.org.au/about/our-structure"
LIB_WIKI = W + "President_of_the_Liberal_Party_of_Australia"
g(LIB, "federal", "president", LIB_WIKI, [
    ("Malcolm Ritchie", "1945", "2 September 1947", "Federal provisional chairman from July-September 1945"),
    ("Richard Casey", "2 September 1947", "10 December 1949", ""),
    ("Malcolm Ritchie", "27 January 1950", "19 November 1951", "second term"),
    ("W. H. Anderson", "19 November 1951", "13 November 1956", ""),
    ("Lyle Moore", "13 November 1956", "14 November 1960", "handover 14-17 November 1960"),
    ("Philip McBride", "14 November 1960", "9 November 1965", ""),
    ("Jock Pagan", "9 November 1965", "9 June 1970", ""),
    ("Robert Southey", "9 June 1970", "11 October 1975", ""),
    ("John Atwill", "11 October 1975", "15 May 1982", ""),
    ("A. J. Forbes", "15 May 1982", "18 July 1985", ""),
    ("John Valder", "18 July 1985", "30 October 1987", ""),
    ("John Elliott", "30 October 1987", "23 October 1990", ""),
    ("Ashley Goldsworthy", "23 October 1990", "28 August 1993", ""),
    ("Tony Staley", "28 August 1993", "2 July 1999", ""),
    ("Shane Stone", "2 July 1999", "25 June 2005", ""),
    ("Chris McDiven", "25 June 2005", "19 February 2008", ""),
    ("Alan Stockdale", "19 February 2008", "25 June 2014", ""),
    ("Richard Alston", "27 June 2014", "24 June 2017", ""),
    ("Nick Greiner", "24 June 2017", "7 August 2020", ""),
    ("John Olsen", "7 August 2020", "29 May 2026", ""),
    ("Tony Abbott", "29 May 2026", "", "Current; liberal.org.au says elected May 2026"),
])
g(LIB, "federal", "treasurer", LIB_SITE, [
    ("Charlie Taylor", "", "", "Current Honorary Federal Treasurer"),
    ("Andrew Burnes", "2015", "2019", ""), ("Philip Higginson", "2011", "2015", ""),
    ("Michael Yabsley", "2008", "2011", ""), ("Mark Bethwaite", "2006", "2008", ""),
    ("John Calvert-Jones", "2003", "2006", ""), ("Malcolm Turnbull", "2002", "2003", ""),
    ("Ronald Walker", "1989", "2002", ""), ("David Clarke", "1987", "1989", ""),
    ("John Elliott", "1985", "1987", "spelt 'John Elliot' on liberal.org.au"),
    ("Robert Crichton-Brown", "1974", "1985", "Sir"), ("Charles McGrath", "1968", "1974", "Sir"),
    ("William Anderson", "1962", "1968", "Sir"), ("F. Utz", "1956", "1962", ""), ("F. Dargan", "1949", "1956", ""),
])
g(LIB, "federal", "state_director", LIB_SITE, [
    ("Lincoln Folo", "2026", "", "Current Federal Director"),
    ("Andrew Hirst", "2017", "2026", "Federal Director"), ("Tony Nutt", "2015", "2017", "Federal Director"),
    ("Brian Loughnane", "2003", "2015", "Federal Director"), ("Lynton Crosby", "1997", "2002", "Federal Director; Sir"),
    ("Andrew Robb", "1990", "1997", "Federal Director"), ("Tony Eggleton", "1975", "1990", "Federal Director"),
    ("Timothy Pascoe", "1974", "1975", "Federal Director; Dr"), ("Bede Hartcher", "1969", "1974", "Federal Director"),
    ("Robert Willoughby", "1951", "1969", "Federal Director"), ("Donald Cleland", "1945", "1951", "Federal Director"),
])

# ---------------------------------------------------------------- NSW
NSW_URL = W + "New_South_Wales_Liberal_Party"
g(NSW, "NSW", "parliamentary_leader", NSW_URL, [
    ("Reginald Weaver", "20 April 1945", "12 November 1945", ""), ("Alexander Mair", "13 November 1945", "20 March 1946", ""),
    ("Vernon Treatt", "20 March 1946", "10 August 1954", ""), ("Murray Robson", "17 August 1954", "20 September 1955", ""),
    ("Pat Morton", "20 September 1955", "17 July 1959", ""), ("Robert Askin", "17 July 1959", "3 January 1975", ""),
    ("Tom Lewis", "3 January 1975", "23 January 1976", ""), ("Eric Willis", "23 January 1976", "16 December 1977", ""),
    ("Peter Coleman", "16 December 1977", "7 October 1978", ""), ("John Mason", "24 October 1978", "29 May 1981", ""),
    ("Bruce McDonald", "1 June 1981", "12 October 1981", ""), ("John Dowd", "20 October 1981", "15 March 1983", ""),
    ("Nick Greiner", "15 March 1983", "24 June 1992", ""), ("John Fahey", "24 June 1992", "4 April 1995", ""),
    ("Peter Collins", "4 April 1995", "7 December 1998", ""), ("Kerry Chikarovski", "7 December 1998", "28 March 2002", ""),
    ("John Brogden", "28 March 2002", "29 August 2005", ""), ("Peter Debnam", "1 September 2005", "4 April 2007", ""),
    ("Barry O'Farrell", "4 April 2007", "16 April 2014", ""), ("Mike Baird", "17 April 2014", "23 January 2017", ""),
    ("Gladys Berejiklian", "23 January 2017", "5 October 2021", ""), ("Dominic Perrottet", "5 October 2021", "25 March 2023", ""),
    ("Mark Speakman", "21 April 2023", "20 November 2025", ""), ("Kellie Sloane", "21 November 2025", "", "Current"),
])
g(NSW, "NSW", "deputy_leader", NSW_URL, [
    ("Athol Richardson", "1945", "1945", ""), ("Vernon Treatt", "1946", "1946", ""), ("Walter Howarth", "1946", "1954", ""),
    ("Robert Askin", "1954", "1959", ""), ("Eric Willis", "1959", "1975", ""), ("John Maddison", "1975", "1977", ""),
    ("John Mason", "1977", "1978", ""), ("Bruce McDonald", "1978", "1981", ""), ("Jim Cameron", "1981", "1981", ""),
    ("Kevin Rozzoli", "1981", "1983", ""), ("Rosemary Foot", "1983", "1986", ""), ("Peter Collins", "1986", "1992", ""),
    ("Bruce Baird", "1992", "1994", ""), ("Kerry Chikarovski", "1994", "1995", ""), ("Ron Phillips", "1995", "1999", ""),
    ("Barry O'Farrell", "1999", "2002", ""), ("Chris Hartcher", "2002", "2003", ""),
    ("Barry O'Farrell", "2003", "2007", "second term"), ("Jillian Skinner", "2007", "2014", ""),
    ("Gladys Berejiklian", "2014", "2017", ""), ("Dominic Perrottet", "2017", "2021", ""), ("Stuart Ayres", "2021", "2022", ""),
    ("Matt Kean", "2022", "2023", ""), ("Natalie Ward", "2023", "", "Current"),
])

# ---------------------------------------------------------------- Victoria
VIC_URL = W + "Victorian_Liberal_Party"
g(VIC, "VIC", "parliamentary_leader", VIC_URL, [
    ("Thomas Hollway", "5 March 1945", "4 December 1951", ""), ("Les Norman", "4 December 1951", "19 December 1952", ""),
    ("Trevor Oldham", "19 December 1952", "2 May 1953", ""), ("Henry Bolte", "3 June 1953", "23 August 1972", "Sir"),
    ("Dick Hamer", "23 August 1972", "5 June 1981", ""), ("Lindsay Thompson", "5 June 1981", "26 October 1982", ""),
    ("Jeff Kennett", "26 October 1982", "23 May 1989", ""), ("Alan Brown", "23 May 1989", "23 April 1991", ""),
    ("Jeff Kennett", "23 April 1991", "26 October 1999", "second term"), ("Denis Napthine", "26 October 1999", "20 August 2002", ""),
    ("Robert Doyle", "20 August 2002", "8 May 2006", ""), ("Ted Baillieu", "8 May 2006", "6 March 2013", ""),
    ("Denis Napthine", "6 March 2013", "4 December 2014", "second term"), ("Matthew Guy", "4 December 2014", "6 December 2018", ""),
    ("Michael O'Brien", "6 December 2018", "7 September 2021", ""), ("Matthew Guy", "7 September 2021", "8 December 2022", "second term"),
    ("John Pesutto", "8 December 2022", "27 December 2024", ""), ("Brad Battin", "27 December 2024", "18 November 2025", ""),
    ("Jess Wilson", "18 November 2025", "", "Current"),
])
g(VIC, "VIC", "deputy_leader", VIC_URL, [
    ("Ian Macfarlan", "5 March 1945", "2 October 1945", ""), ("Trevor Oldham", "22 November 1945", "14 November 1947", ""),
    ("Wilfrid Kent Hughes", "14 November 1947", "28 October 1949", ""), ("Trevor Oldham", "8 November 1949", "4 December 1951", "second term"),
    ("Henry Bolte", "4 December 1951", "3 June 1953", ""), ("Arthur Rylah", "3 June 1953", "21 April 1971", ""),
    ("Dick Hamer", "21 April 1971", "23 August 1972", ""), ("Lindsay Thompson", "23 August 1972", "5 June 1981", ""),
    ("Bill Borthwick", "5 June 1981", "7 April 1982", ""), ("Rob Maclellan", "7 April 1982", "5 March 1985", ""),
    ("Tom Austin", "5 March 1985", "6 October 1987", ""), ("Alan Brown", "6 October 1987", "23 May 1989", ""),
    ("Roger Pescott", "23 May 1989", "24 July 1990", ""), ("Alan Stockdale", "24 July 1990", "23 April 1991", ""),
    ("Phil Gude", "23 April 1991", "23 September 1999", ""), ("Denis Napthine", "23 September 1999", "26 October 1999", ""),
    ("Louise Asher", "26 October 1999", "20 August 2002", ""), ("Phil Honeywood", "20 August 2002", "28 March 2006", ""),
    ("Louise Asher", "28 March 2006", "4 December 2014", "second term"), ("David Hodgett", "4 December 2014", "6 December 2018", ""),
    ("Cindy McLeish", "6 December 2018", "7 September 2021", ""), ("David Southwick", "7 September 2021", "27 December 2024", ""),
    ("Sam Groth", "27 December 2024", "28 January 2026", ""), ("David Southwick", "28 January 2026", "", "Current; second term"),
])

# ---------------------------------------------------------------- Queensland LNP
LNP_URL = W + "Liberal_National_Party_of_Queensland"
g(LNP, "QLD", "parliamentary_leader", LNP_URL, [
    ("Lawrence Springborg", "27 July 2008", "2 April 2009", ""),
    ("John-Paul Langbroek", "2 April 2009", "22 March 2011", "Jeff Seeney acting leader until 2 April 2011"),
    ("Campbell Newman", "2 April 2011", "7 February 2015", "Led from outside parliament until elected for Ashgrove in 2012"),
    ("Lawrence Springborg", "7 February 2015", "6 May 2016", "second term"),
    ("Tim Nicholls", "6 May 2016", "12 December 2017", ""), ("Deb Frecklington", "12 December 2017", "12 November 2020", ""),
    ("David Crisafulli", "12 November 2020", "", "Current"),
])
g(LNP, "QLD", "deputy_leader", LNP_URL, [
    ("Mark McArdle", "27 July 2008", "2 April 2009", ""), ("Lawrence Springborg", "2 April 2009", "11 April 2011", ""),
    ("Jeff Seeney", "2 April 2011", "7 February 2015", ""),
    ("John-Paul Langbroek", "7 February 2015", "6 May 2016", "Wikipedia table shows 2 April 2011 as start, which overlaps Seeney; deputy to Springborg, so dated from Springborg's 2015 return"),
    ("Deb Frecklington", "6 May 2016", "12 December 2017", ""), ("Tim Mander", "12 December 2017", "12 November 2020", ""),
    ("David Janetzki", "12 November 2020", "14 March 2022", ""), ("Jarrod Bleijie", "14 March 2022", "", "Current"),
])
g(LNP, "QLD", "president", LNP_URL, [
    ("Bruce McIver", "26 July 2008", "25 September 2015", ""), ("Gary Spence", "22 November 2015", "21 December 2018", ""),
    ("David Hutchinson", "December 2018", "3 August 2020", ""), ("Cynthia Hardy", "3 August 2020", "24 July 2021", ""),
    ("Lawrence Springborg", "24 July 2021", "", "Current"),
])

# ---------------------------------------------------------------- WA
WA_URL = W + "Western_Australian_Liberal_Party"
g(WA, "WA", "parliamentary_leader", WA_URL, [
    ("Ross McDonald", "1945", "14 December 1946", ""), ("Ross McLarty", "14 December 1946", "1 March 1957", ""),
    ("David Brand", "1 March 1957", "5 June 1972", ""), ("Charles Court", "5 June 1972", "25 January 1982", ""),
    ("Ray O'Connor", "25 January 1982", "15 February 1984", ""), ("Bill Hassell", "15 February 1984", "25 November 1986", ""),
    ("Barry MacKinnon", "25 November 1986", "12 May 1992", ""), ("Richard Court", "12 May 1992", "26 February 2001", ""),
    ("Colin Barnett", "26 February 2001", "9 March 2005", ""), ("Matt Birney", "9 March 2005", "24 March 2006", ""),
    ("Paul Omodei", "24 March 2006", "17 January 2008", ""), ("Troy Buswell", "17 January 2008", "4 August 2008", ""),
    ("Colin Barnett", "4 August 2008", "21 March 2017", "second term"), ("Mike Nahan", "21 March 2017", "12 June 2019", ""),
    ("Liza Harvey", "13 June 2019", "24 November 2020", ""), ("Zak Kirkup", "24 November 2020", "13 March 2021", ""),
    ("David Honey", "23 March 2021", "30 January 2023", ""), ("Libby Mettam", "30 January 2023", "25 March 2025", ""),
    ("Basil Zempilas", "25 March 2025", "", "Current"),
])

# ---------------------------------------------------------------- SA
SA_URL = W + "South_Australian_Liberal_Party"
g(SA, "SA", "parliamentary_leader", SA_URL, [
    ("Richard Layton Butler", "9 June 1932", "3 November 1938", "Liberal and Country League"),
    ("Tom Playford", "3 November 1938", "13 July 1966", "Sir; Liberal and Country League"),
    ("Steele Hall", "13 July 1966", "15 March 1972", ""), ("Bruce Eastick", "15 March 1972", "24 July 1975", ""),
    ("David Tonkin", "24 July 1975", "10 November 1982", ""), ("John Olsen", "10 November 1982", "12 January 1990", ""),
    ("Dale Baker", "12 January 1990", "11 May 1992", ""), ("Dean Brown", "11 May 1992", "28 November 1996", ""),
    ("John Olsen", "28 November 1996", "22 October 2001", "second term"), ("Rob Kerin", "22 October 2001", "29 March 2006", ""),
    ("Iain Evans", "29 March 2006", "12 April 2007", ""), ("Martin Hamilton-Smith", "12 April 2007", "8 July 2009", ""),
    ("Isobel Redmond", "8 July 2009", "31 January 2013", ""), ("Steven Marshall", "4 February 2013", "19 April 2022", ""),
    ("David Speirs", "19 April 2022", "8 August 2024", ""), ("Vincent Tarzia", "12 August 2024", "5 December 2025", ""),
    ("Ashton Hurn", "8 December 2025", "", "Current"),
])
g(SA, "SA", "deputy_leader", SA_URL, [
    ("Glen Pearson", "15 March 1965", "2 June 1970", "Sir"), ("Robin Millhouse", "2 June 1970", "19 March 1973", ""),
    ("John Coumbe", "19 March 1973", "24 July 1975", ""), ("Roger Goldsworthy", "24 July 1975", "12 January 1990", ""),
    ("Stephen Baker", "12 January 1990", "28 November 1996", ""), ("Graham Ingerson", "28 November 1996", "7 July 1998", ""),
    ("Rob Kerin", "7 July 1998", "22 October 2001", ""), ("Dean Brown", "22 October 2001", "21 November 2005", ""),
    ("Iain Evans", "21 November 2005", "30 March 2006", ""), ("Vickie Chapman", "30 March 2006", "4 July 2009", ""),
    ("Isobel Redmond", "4 July 2009", "8 July 2009", ""), ("Steven Griffiths", "8 July 2009", "30 March 2010", ""),
    ("Martin Hamilton-Smith", "30 March 2010", "6 April 2010", ""), ("Mitch Williams", "6 April 2010", "23 October 2012", ""),
    ("Steven Marshall", "23 October 2012", "4 February 2013", ""), ("Vickie Chapman", "4 February 2013", "25 November 2021", "second term"),
    ("Dan van Holst Pellekaan", "25 November 2021", "19 April 2022", ""), ("John Gardner", "19 April 2022", "18 December 2024", ""),
    ("Josh Teague", "18 December 2024", "", "Current"),
])
