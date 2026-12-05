# Contributing public data

Use a pull request to add or correct public records. You can edit the files directly in GitHub. Include the source in the record and add a page or section reference in the notes when it helps reviewers find the evidence.

## Directors, executives and other curated people

Edit one line per position in [company_officers.jsonl](data/public/curated/company_officers.jsonl). Use the legal organisation name and its ABN or ACN when available. Use the title published by the source, including for trustees and university council or senate members. Use a separate record for each distinct role or term. Enter appointment and departure dates as `YYYY-MM-DD` when supported by the source, and leave uncertain dates blank or omit them.

```json
{"company":"Example Public Ltd","abn":"12345678901","person_name":"Example Person","role":"Non-Executive Director","body":"board","appointed":"2026-01-15","source_url":"https://example.com/annual-report","notes":"Directors’ report, page 12."}
```

The example is fictional. Use the values `board`, `executive` or `committee` for `body`. Keep identifiers as strings so leading zeroes survive. Every line must have its own source URL. Edit [organisation notes](data/public/curated/organisations.jsonl) for an organisation-wide source or a gap in board coverage.

The same format is used for [party officials](data/public/curated/party_officials.jsonl), [public endorsements](data/public/curated/coal_australia_supporters.jsonl) and [reviewed officer identities](data/public/curated/officer_identity_reviews.jsonl). The app calculates officer name matches using the parliamentary and disclosure tables. Use the identity review file to document a namesake or confirmed identity with a source.

## Grants, contracts and other official records

Use [one YAML file per grant](data/public/grants/README.md) to add or correct an award and its revisions. Use a cited [JSON Lines correction file](data/public/corrections/README.md) for other upstream records, including contracts, suppliers, grant opportunities, ABR and ASIC entities, donations, lobbyists, parliamentary and party records, elections and electorates. The original imports remain reproducible from their sources.

Export an existing public record to find its field names and current values.

```sh
uv run rortsnort export-public list
uv run rortsnort export-public grant_awards --where '{"ga_id":"GA12345"}'
uv run rortsnort export-public contracts --limit 20
```

Exports are UTF-8 JSON Lines. Redirect a complete export to a file for analysis or distribution. Use the table name and source identifiers in the correction so it works across clean imports. The app recomputes generated links and aggregates from the corrected inputs. Exported records omit raw payloads, donor street addresses and private review notes.

## Validate and apply

```sh
uv run rortsnort validate-public-data
```

The **Validate public datasets** check runs on pull requests and merge queues. It checks the curated records and corrections against their schemas, validates every row of the GrantConnect export against its manifest, and runs the test suite.

Reviewers complete the [pull request checklist](.github/pull_request_template.md) before approving data changes. Open the cited publication and check its claims against the changed records. For changes to upstream records, run the following commands on a disposable copy of the database with the relevant source data imported. Check the correction results for unmatched records and confirm the resulting values with `export-public TABLE --where '{...}'` using the same database.

```sh
export RORTSNORT_DB=/path/to/review-copy.sqlite
uv run rortsnort link all
```

`link all` applies the contribution set, including company officers and endorsements, before rebuilding links. The regular `server.sh` sync detects contribution changes, including removed files. The [data guide](data/public/README.md) describes what to commit and where the official data comes from.

### GrantConnect export updates

After splitting a new Detailed Export, generate the manifest against the original download and commit it with the parts.

```sh
uv run python -m rortsnort.grantconnect_validation data/grantconnect/detailed-export \
  --source "Export_Detailed Export_data.csv" > data/grantconnect/detailed-export/manifest.json
```

Include the source link, export date and any changed filters or coverage in the PR. Report the reason for any major row count change. A reviewer can repeat the same check using the original download. Omit `--source` and output redirection to validate the checked-in parts against their manifest.

### Merge requirements

In the GitHub ruleset for the default branch, require a pull request, one approving review and the **Validate public datasets** status check from GitHub Actions. Enable dismissal of stale approvals so changes pushed after source review receive a fresh review. [GitHub ruleset options](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
