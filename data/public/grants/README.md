# GrantConnect award contributions

Add one YAML file per award using its GrantConnect ID as the filename, for example `GA12345.yaml`. Include an `award` correction, a `revisions` mapping or both. The award ID comes from the filename. Each revision key must have that award's ID followed by its published revision suffix.

This fictional example belongs in `GA12345.yaml`.

```yaml
award:
  before:
    recipient_name: Old published name
  after:
    recipient_name: Corrected legal name
  source_url: https://example.com/official-award-correction
  reason: The issuing agency corrected the legal recipient.
revisions:
  GA12345-V2:
    before:
      value: 2000
    after:
      value: 2500
    source_url: https://example.com/official-revision
    reason: The revision notice records a change of $2,500.
```

Use `before: null` to add a cited record. Otherwise, `before` and `after` must name the same fields and change at least one value. Quote dates and identifiers that consist only of digits so YAML preserves them as strings. Each revision value is the published change in value. The application recalculates totals after applying contributions.

GitHub's **Validate public datasets** check validates these files along with [other public contributions](../README.md). A grant can have only one correction per award or revision, including any existing JSON Lines corrections.

To inspect one normalized award with its revisions or export all imported awards, run the following commands.

```sh
uv run rortsnort export-grants-yaml GA12345 > GA12345.yaml
uv run rortsnort export-grants-yaml --out data/exports/grants-yaml.zip
```

Use the exported values to prepare the cited `before` and `after` fields in your PR. The ZIP groups the individual award files by publication month and then ID range.
