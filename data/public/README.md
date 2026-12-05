# Public data

GitHub holds the [curated transcriptions](curated/) and [cited corrections](corrections/). Each line is a complete UTF-8 JSON object that can be reviewed independently in a pull request. See the [contribution guide](../../CONTRIBUTING.md) for examples and validation.

The project loads bulk public records from the following sources. Use `rortsnort export-public list` to see the table names, available fields and source identifiers.

- GrantConnect for grant awards, revisions and opportunities.
- AusTender OCDS for Commonwealth contracts and suppliers.
- ABN Bulk Extract, ABN Lookup and the ASIC company register for entities and names.
- AEC Transparency Register and state and territory disclosure registers for political donations.
- Australian Government Register of Lobbyists for firms, lobbyists, clients and owners.
- APH Parliamentary Handbook and the AEC Register of Political Parties for parliaments, parliamentary service and party officers.
- AEC Tally Room and ABS digital boundaries for election results, electorate boundaries and place data.

The [loading guide](../../README.md#loading-data) documents how to obtain and import those records. Use `rortsnort export-public TABLE` to stream a plain-text copy of any supported table from that database. Filter by source ID with `--where` or sample with `--limit`. To generate a distributable archive of all public tables, run `rortsnort export-public all --out data/exports/public-data.zip`. The archive has one JSON Lines file per table and a manifest with row counts.

The tracked GrantConnect Detailed Export is split into parts with a manifest. Review updates using the [GrantConnect checklist and commands](../../CONTRIBUTING.md#grantconnect-export-updates). Keep other bulk downloads, SQLite, generated site data and generated exports outside the tracked contribution files. The CSV and JSON outputs produced by `scripts/build_seeds/build.py` are compatibility exports. The app reads `curated/*.jsonl` directly.

Use [one YAML file per grant](grants/) to contribute award or revision changes. The same guide describes how to export every imported grant as an individual YAML file.

## Ranked recipient leadership

The [recipient leadership research snapshot](research/recipient-leadership-ranks-25-100.jsonl) logs ranks 25–100 inclusive in each worklist, with one row per rank. It uses the local GrantConnect and AusTender imports available on 5 December 2026. Grant totals use published award values. Contract totals use published non-cancelled notice values counted once per supplier ABN. These figures are award and notice values in AUD.

Search the recipient ABN in [company officers](curated/company_officers.jsonl) for names, roles, dates where published and source links. The snapshot records earlier coverage, additions and ABN Lookup links. A sourced row means at least one position was verified. Dated reports and appointment notices can establish historical coverage. Related-entity-only rows link to material about a parent, affiliate or joint-venture participant. Those rows identify leads for further research into the named recipient.

The [top 500 contract suppliers snapshot](research/contract-leadership-top-500.jsonl) ranks ABNs by their total disclosed contract notice value in the 5 December 2026 import. Each row includes its notice count, ABN Lookup link and research outcome. The search used public registers, company leadership pages, annual reports and modern slavery statements. Coverage includes dated appointments. Candidate links are leads that still need verification against the recipient's legal entity. Existing public disclosures and earlier research are carried forward by ABN.

The home page ranks recipient ABNs separately by award count and disclosed value for each dataset. It reports coverage of all imported awards with a recorded ABN, excluding withdrawn contract notices. Value shares use awards with a disclosed value. A multi-supplier contract contributes to each listed ABN's rank and counts once in the combined share. The figures describe published award and notice values in AUD.
