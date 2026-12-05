# Cited source corrections

Create or edit `TABLE.jsonl` here, with one correction per line. Ask `rortsnort export-public list` for the supported table names, match fields and editable columns. Use `--where` to export the specific source record.

For new grant award and revision contributions, use the [per-award YAML files](../grants/README.md). Existing JSON Lines corrections still load.

Each correction contains a `match` object with all the source identifiers, a `before` object with the published values being corrected, and an `after` object with the replacement values. Include a public `source_url` and a short `reason`. For additions, use `"before":null` and provide the new fields in `after`. The identifiers in `match` are included in the new record.

A fictional line for `grant_awards.jsonl`:

```json
{"match":{"ga_id":"GA12345"},"before":{"recipient_name":"Old published name"},"after":{"recipient_name":"Corrected legal name"},"source_url":"https://example.com/official-award-correction","reason":"The agency's correction identifies the award and recipient."}
```

- `before` and `after` use the same field names for corrections. Use `null` for a missing value, and preserve strings for identifiers and dates.
- If more than one record shares a source identifier, include other published fields in `match` to select one row. The loader rejects ambiguous matches.
- Party references use the party's public name through the `party_reference`, `parent_party_reference` or `recipient_party_reference` field. Geometry uses a GeoJSON geometry object. Include the corresponding bounding coordinates or representative point if those change.
- For a grant amount correction, change the original `value` or the relevant variation in `grant_award_versions`. The app recalculates the reported total.
- If the source has moved on, the loader reports an unmatched record and preserves the current source values. Removing a correction reverses its applied change when the expected values are still present.
