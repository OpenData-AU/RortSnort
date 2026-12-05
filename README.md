# RortSnort

Australian federal grants (GrantConnect) and contracts (AusTender) in political context. For each award it records:
- which parliament and government were in office, and whether it fell in the caretaker period
- which electorate the recipient is in, and who the local member was, with their party and side (government, opposition or crossbench) on that date
- the recipient's ABN/ASIC records
- whether the recipient's name matches a sitting MP or a party official
- whether the recipient appears in AEC political donation disclosures, including matches through trusts
- whether the recipient appears as a donor in state and territory donation disclosures (NSW, Vic, Qld, WA, Tas, NT)

Everything lives in one SQLite database (`data/rortsnort.sqlite`). The website is read-only.

## Setup

```sh
brew install uv
uv sync
uv run playwright install chromium-headless-shell   # only needed for grants
uv run rortsnort init-db
```

## Quick start

```sh
./server.sh            # runs whichever importers are due, re-links, starts the site, opens your browser
./server.sh --no-sync  # just start the site
./server.sh --help     # other options (--force, --abr, --grants-web, --admin)
```

Drop new grant exports into `data/inbox/` and they're imported on the next run. Contracts sync daily, AEC, state donations and party data weekly, APH monthly, and boundaries twice a year. Stamp files live in `data/.stamps/`; delete one to force that step.

The Electorates index lists current and historical House divisions. Each page includes linked grants and contracts, MP service and official results. The Grant map totals linked grant values separately for each ABS boundary set.

`rortsnort sync-election-results` imports final House two-candidate-preferred results from the AEC Tally Room (general elections from 2004 and by-elections from 2005). It also loads every House and Senate candidate in those events (name, party, division or state, and whether they were elected) into `election_candidates`.

`rortsnort link candidates` (also part of `link names` and `link all`) matches company officers, Coal Australia supporters, registered lobbyists and lobbying-firm owners to those candidates by first name and surname. Nicknames count as the formal name, so Tony matches Anthony. People › Election candidates lists every match, with officers of grant recipients first. Officer tables show a "Former candidate?" flag. The `candidate_officer` grant flag marks grants of $100k or more approved after a recipient's listed director or executive first stood. Most of those grants go to universities whose councils include a matching staff or community member. Tick "Exclude universities" in the grant filters (`no_unis=1`) to hide recipients whose name contains "University". The filter works with every flag. The AEC lists only names, not dates of birth or addresses, so every match is a lead to check. Common surnames are shown in grey. An officer already reviewed as an MP's namesake in `officer_identity_reviews.jsonl` is treated as a namesake of the candidate too. `rortsnort link flags` refreshes the grant flags. Marginal means a final margin under 6 percentage points in the last result before approval for that division and state. Near election covers approvals 1–90 days before the next recorded poll in that seat. This uses recorded results by division name and state. Redistribution-adjusted margins require a separate calculation.

## Loading data

| Command | Source | Notes |
|---|---|---|
| `rortsnort sync-parliament` | APH Parliamentary Handbook API | parliaments, members, party history, ministries → governments. ~5 min |
| `rortsnort sync-boundaries` | ABS CED 2016/2018/2021/2025, SAL, POA | electorate polygons + suburb/postcode → electorate area shares |
| `rortsnort sync-parties` | AEC Register of Political Parties + curated JSON Lines | re-run regularly to build officer date ranges |
| `rortsnort sync-officers` | `data/public/curated/company_officers.jsonl` | hand-curated directors and executives (see below) |
| `rortsnort sync-aec` | AEC Transparency Register (all annual returns) | full snapshot, skipped if unchanged |
| `rortsnort sync-lobbyists [--offline]` | Australian Government Register of Lobbyists (open JSON API) | firms, lobbyists (incl. former government representatives), clients and owners; tags recipients/suppliers as "Lobbying firm" or "Lobbyist client" |
| `rortsnort sync-state-donations [--only qld,vic,...] [--nsw-crawl] [--offline]` | state and territory electoral commissions | see below |
| `rortsnort sync-tenders [--since 2005-01-01]` | AusTender OCDS API | first run backfills by publish date; later runs use last-modified dates, which also pick up amendments |
| `rortsnort sync-grants [--full] [--detail-limit N] [--headed]` | grants.gov.au via Playwright | see below |
| `rortsnort index-grants [--chrome] [--threads N] [--grants-per-second N] [--max-rate N] [--limit N]` | grants.gov.au Show pages via Playwright | detail pages for grants already loaded, newest first; resumable, no export download |
| `rortsnort import-grants [file.csv\|folder]` | manual export | imports a CSV or XLSX, a folder of `split-csv` parts, or everything in `data/inbox/` |
| `rortsnort split-csv FILE [--out DIR] [--max-mb 95]` | — | splits a large CSV into parts under GitHub's 100 MB limit (`join-csv DIR FILE` rebuilds it) |
| `rortsnort sync-abr [--all]` | ABN Bulk Extract + ASIC companies (+ ABN Lookup) | by default keeps only ABNs seen in grants and contracts. Set `ABR_GUID` for per-ABN history |
| `rortsnort link [all\|context\|names\|candidates\|donors\|flags\|facts]` | — | recomputes all derived tables (including `grant_facts` and `contract_facts`, the flat tables the overview and the grant and contract lists read). Review decisions are kept |
| `rortsnort stats` | — | row counts and coverage |
| `rortsnort build-static [--out site] [--api-base URL]` | — | static copy of the site for Cloudflare Pages or any static host (see below) |
| `rortsnort serve [--admin]` | — | website at http://127.0.0.1:8000. `--admin` turns on the confirm / false-positive review buttons |

`rortsnort sync-all` runs everything in order.

### State and territory donations

`sync-state-donations` loads itemised gifts into `state_donations`, one row per disclosed gift. Each source is replaced in full on every run. Raw downloads are kept in `data/raw/state/<jurisdiction>/`.

| | Source | Coverage | Method |
|---|---|---|---|
| NSW | efadisclosures.elections.nsw.gov.au | 2018-19 onward, state and local | crawl of each stakeholder's disclosure (see below) |
| Vic | disclosures.vec.vic.gov.au | donations before and since 2020 | portal list API |
| Qld | disclosures.ecq.qld.gov.au | Electronic Disclosure System, 2016 onward, state and local | CSV export |
| WA | disclosures.elections.wa.gov.au | gift disclosures since the July 2024 scheme | portal list API |
| Tas | disclosures.tec.tas.gov.au | donations since the July 2025 scheme | portal list API |
| NT | ntec.nt.gov.au | annual returns 2014-15 onward, election returns 2005 onward, 2025 local government | HTML tables, read with a browser because of the site's JavaScript challenge |

- `direction` is `received` for rows from a recipient's return and `made` for rows from a donor's own return (NSW major political donors, NT donor returns). A `made` row can repeat a `received` row, so sum one direction at a time.
- Disclosure thresholds and what counts as a gift differ between jurisdictions, so totals are not comparable across them. NT "Receipts of $1500 or more" (before 2020-21) include receipts that are not gifts; `gift_type` gives the receipt type.
- NSW has no bulk export. `--nsw-crawl` replays the site's own requests, one at a time: about 2,500 stakeholders per reporting period, nine periods. The first crawl takes several hours. Results are cached per stakeholder in `data/raw/state/nsw/`, so an interrupted crawl resumes. Later crawls refresh only the two newest periods, and only when the cache is over 7 days old. Without `--nsw-crawl`, the command loads whatever is cached. `./server.sh --nsw` runs the crawl.
- Not yet loaded: WA annual and election returns before July 2024, and NT returns before 2014-15. These are published as PDFs only. SA and the ACT are not covered.

`rortsnort link donors` matches state donor names to grant recipients and contract suppliers into `state_donor_matches`. It uses the same tiers as the AEC matching, and also matches by ABN where NSW or Tasmania publish the donor's ABN. Entity and grant pages show these matches in a separate card.

### Grants: primary source is the GrantConnect dashboard "Detailed Export"

The GrantConnect Tableau dashboard's **Detailed Export** (a UTF-16, tab-separated CSV of about 1 GB) holds every award with:
- recipient ABN, suburb, postcode and state
- approval date, selection process, purpose and program
- delivery location, GO ID and GO title

The repo holds it in `data/grantconnect/detailed-export/` as `part-001.csv`, `part-002.csv` and so on, each under GitHub's 100 MB file limit. Import the folder, and the parts load in order as one export:

```sh
uv run rortsnort import-grants data/grantconnect/detailed-export
```

To replace it with a newer export, split the downloaded file into the same folder. `split-csv` breaks only between records (quoted fields can span lines), repeats the header in every part, and checks that the parts join back into the original byte for byte. `join-csv` rebuilds the original:

```sh
uv run rortsnort split-csv "Export_Detailed Export_data.csv" --out data/grantconnect/detailed-export
uv run rortsnort join-csv data/grantconnect/detailed-export rebuilt.csv
```

The Grant Award List export (`.xlsx`) is much thinner: no ABN, no address, no approval date. It is also capped at 50,000 rows per search, so an unfiltered export is an arbitrary incomplete subset. `import-grants` accepts it and warns when it was truncated.

### Grants via the browser (fallback / detail pages)

grants.gov.au sits behind a CloudFront firewall that rejects scripted HTTP. `sync-grants` drives a real Chromium browser:
- slowly, at one page every 3–5 seconds
- with an honest user agent and no anti-detection measures
- stopping if it is served a block page

`index-grants --threads N` opens N browser windows that share one page-load limit. The default is 0.5 page loads per second, or about one grant every four seconds. Use `--grants-per-second 4` to target four grants per second across all workers, budgeted at eight page loads per second. An explicit `--max-rate` caps that budget. The per-browser delay, page load times, retries and site blocks can reduce throughput. At two page loads per second, GrantConnect previously blocked this machine within about three minutes. Use `--retry-after 0` to stop on a block.

`index-grants` fetches only the Show pages, for grants already in the database, newest first. Each grant takes two page loads, because the Show URL uses an internal UUID rather than the GA ID. Pages are cached in `data/raw/grants/show/`, so an interrupted run picks up where it stopped. GrantConnect requests get a random request ID in the User-Agent header alongside the browser and RortSnort identifiers.

**From your own Chrome instead:** run `rortsnort grants-todo` to write `data/browser/ga_ids.txt`. Then open https://www.grants.gov.au, paste `scripts/grantconnect_console.js` into the DevTools console, and choose that file.
- It works on 4 grants at once (`WORKERS`), sharing one limit of 0.5 requests a second (`RATE`). It checks the GA ID on each page and downloads `grants_show_NNNN.csv` every 250 grants.
- It stops on any block and resumes where it left off when pasted again.
- Load the files with `rortsnort import-grant-pages ~/Downloads/grants_show_*.csv`.

**Check the site's terms of use before a full backfill.** If the browser is blocked, download the export by hand from grants.gov.au, save it as CSV in `data/inbox/`, and run `rortsnort import-grants`.

The export columns and page layout could not be inspected while this was written, so columns are matched by alias. After the first real export, run `rortsnort grants-inspect <file.csv>` (or `<GA…html>`) to see how columns mapped. Then adjust `ALIASES` in `rortsnort/sources/grants_parse.py` if needed, and run `rortsnort grants-reparse`.

### Public data contributions

Edit the plain-text [public data files](data/public/README.md) in a GitHub pull request. Company officers, party officials and public endorsements are curated directly in JSON Lines. For grants, contracts, donations and other official records, keep the cited addition or correction in the appropriate file under `data/public/corrections/`. The [contribution guide](CONTRIBUTING.md) includes examples and validation steps.

`rortsnort export-public list` lists available datasets and fields. `rortsnort export-public TABLE` streams the selected normalized dataset as JSON Lines. Source imports, curated records and corrections are brought together when `rortsnort link all` rebuilds the links.

`rortsnort research-worklist --top 25` writes the ranked grant and contract worklists to `data/research/director_worklist_grants.csv` and `data/research/director_worklist_contracts.csv`. Both group by recipient ABN. Grant totals use the published award values, and contract totals count each non-cancelled notice once per supplier. The board coverage in the seed comes from annual reports, appointment announcements and public registers for the specific recipient entity. University council and senate members and trustees are recorded under their published titles.

Open **People → Relationships** on the live site to browse or search by name across federal parliamentary service, election candidates, party offices, lobbying registrations, donation disclosures and curated organisation roles. Filter for lobbyists with former government roles to see the previous positions published in the register. A name search returns independent source records for identity review.

### Register of Lobbyists

`sync-lobbyists` reads the public API behind https://lobbyists.ag.gov.au/register. It needs no key and makes about 1,400 requests, one every 0.3 seconds, saving progress as it goes. It downloads:
- every firm, current and deregistered
- each firm's profile: current lobbyists, clients and owners
- each firm's history: relationships that have ended, with the date they ended

Raw responses are kept in `data/raw/lobbyists/`. `rortsnort link lobbying` then builds `entity_lobbying`:
- **Lobbying firm:** a grant recipient or contract supplier whose ABN is a registered firm.
- **Lobbyist client:** an entity listed as a firm's client. It matches by ABN when the register gives one, otherwise by exact normalised name, which is shown as "exact name (check)".

Entity and grant pages list the firms representing the organisation and their lobbyists. Lobbyists who are former government representatives (ministers, MPs, ministerial or electorate staff, senior officials) are flagged.

## Static site (Cloudflare Pages)

```sh
uv run rortsnort build-static --out site                                   # fully static: filter forms hidden
uv run rortsnort build-static --out site --api-base https://api.example.org # filters, search and paging via the API
npx wrangler pages deploy site                                               # or connect the folder to Pages
```

- **Pre-rendered:** the overview (one page per parliament), the default grant, contract, donor, ROI and name-match lists, unusual-grant pages, electorates, the map and the people pages.
- **Client-side from JSON shards:** grant, contract and entity detail pages (`/g/#GA…`, `/c/#CN…`, `/e/#ABN`) and recipient search. Entity pages include matched state and territory donations.
- **Via the API (`--api-base`):** anything with arbitrary filters, full-text search, sorting or paging. Column headers on the paged or truncated lists (grants, contracts, donors, ROI, name matches) sort on the server with `?sort=<column>&dir=asc|desc`, so a sort covers every matching row, not just the page on screen. Electorate award lists load their full JSON and sort it in the browser. Without an API, headers sort the pre-rendered rows only. Filter forms submit to the same static page (e.g. `/grants/?agency=…&page=2`), and `static/api.js` fetches `/api/grants`, `/api/tenders`, `/api/overview`, `/api/roi`, `/api/donors` or `/api/matches` and redraws. CSV links go to the API too.
  - The API is `rortsnort serve` (FastAPI). It answers CORS for any origin unless `RORTSNORT_CORS` lists allowed origins.
  - Responses are plain JSON rows from SQLite queries, so a Worker over D1 could serve the same contract later.
- **Limits:** the build checks Cloudflare Pages' limits (20,000 files, 25 MiB per file) and reports them in its output. Detail data is sharded to about 12,000 files.
- **Extras:** a `_headers` file sets cache and CORS headers for `/data/*`, and `404.html` is written.

## Method notes
- **Basis date:** grant approval date → start → publish date. For contracts: signed → start → publish.
- **Contract values:** each contract holds its newest version, by amendment number and then release date. AusTender republished about 100,000 contract histories in April 2023 with one shared timestamp, so dates alone don't order versions. Every version's value is kept in `contract_versions`. A few cancellation amendments publish the two previous values with their digits run together (CN3497785-A3: $121,149 and $136,502 became $121,149,136,502). Such a value is replaced by the last sound one, and the contract page explains the correction. `rortsnort repair-contracts` re-checks the database against AusTender's version histories.
- **Cancelled contracts:** a cancelled original notice was withdrawn by the agency, and AusTender drops it from its website. It is kept, with its published value, but counts for nothing (its `value` is empty). A cancelled amendment withdraws only that amendment, so the contract stands at the newest earlier version that wasn't cancelled.
- **Saved API responses:** every AusTender API response is saved, gzipped, under `data/raw/austender/` (`<kind>/<start>_<end>/<fetched at>/` for date windows, `findById/<CN>/` for histories), and a re-fetch never overwrites an earlier one. After an importer fix, `rortsnort replay-tenders` re-imports them all without calling the API.
- **Parliament:** the one elected at the latest general election on or before the date. Dates after dissolution and before the next election are flagged `caretaker`.
- **Side:** the local member's party at that date (Liberal, National, LNP and CLP count as one Coalition), compared with the government of the day.
- **Electorate:** the boundary set in force on that date (redistributions apply from the next election). The recipient's suburb, state and postcode are placed by area share. Postcodes spanning several divisions get reduced confidence, with alternatives listed.
- **Matches** (names and donors) are leads for human review, never findings.
- **Directors:** no free bulk source exists. `company_officers` holds only the hand-curated seed.

## Tests
```sh
uv run pytest
```
