# AusTender contract notices

Each `CN<ID>.yaml` contains one imported Commonwealth contract notice with its public procurement metadata, supplier records and available version history. The [snapshot manifest](snapshot.json) gives the record counts. The first folder is the notice's publication month in `YYYY-MM` format. The next folder groups notice IDs in ranges of 1,000. Any amendment suffix in a published notice ID is preserved.

Amounts are in Australian dollars. The contract's `published_value` is the amount reported for its held version, and `value` is the site's normalized amount. Where those differ, `value_note` explains the adjustment. The `versions` section retains the published amounts and statuses. Version `0` represents the original notice. Cancelled notices and amendments remain in the data.

The snapshot covers the contracts already imported into RortSnort. It includes tender metadata associated with those notices. Standalone Approach to Market listings are a separate AusTender publication.

AusTender materials are released by the Australian Government Department of Finance. This snapshot reformats and normalizes data retrieved from the [AusTender OCDS API](https://github.com/austender/austender-ocds-api). AusTender contract data is licensed under [Creative Commons Attribution 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).

Include the source notice or release and its identifier when proposing a correction. To reproduce the snapshot from a populated RortSnort database, run the exporter with a new output directory.

```sh
uv run --with pyyaml python scripts/export_contract_yaml.py data/rortsnort.sqlite data/exports/contract-yaml
```
