"""Write one YAML file per AusTender contract notice from a RortSnort database."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from itertools import groupby
from pathlib import Path
from urllib.parse import quote

import yaml

NOTICE_ID = re.compile(r"CN([0-9]+)(?:-A[0-9]+)?")
TENDER_FIELDS = {
    "id", "procurementMethod", "procurementMethodDetails", "exemption", "exemptionCode",
    "limitedTenderExempt", "limitedTenderReason", "limitedTenderReasonCode",
}
DUMPER = getattr(yaml, "CSafeDumper", yaml.SafeDumper)


def grouped_rows(con, query):
    for cn_id, rows in groupby(con.execute(query), key=lambda row: row["cn_id"]):
        yield cn_id, [{k: row[k] for k in row.keys() if k != "cn_id"} for row in rows]


def notice_files(con):
    """Yield (relative path, YAML bytes) from one consistent database snapshot."""
    suppliers = grouped_rows(con, """
        SELECT cn_id, name, abn, locality, region, postcode, country
        FROM contract_suppliers ORDER BY cn_id, name
    """)
    versions = grouped_rows(con, """
        SELECT cn_id, version, release_id, release_date, value, status
        FROM contract_versions ORDER BY cn_id, version
    """)
    supplier_id, supplier_rows = next(suppliers, (None, []))
    version_id, version_rows = next(versions, (None, []))
    for row in con.execute("""
        SELECT cn_id, parent_cn, ocid, agency, agency_abn, title, description, unspsc, procurement_method,
               value, amendment_value, date_signed, publish_date, start_date, end_date, status,
               version, published_value, value_note, json_extract(raw_json, '$.tender') AS tender_json
        FROM contracts ORDER BY cn_id
    """):
        contract = dict(row)
        cn_id = contract["cn_id"]
        match = NOTICE_ID.fullmatch(cn_id)
        if not match:
            raise ValueError(f"Invalid AusTender notice ID {cn_id!r}")
        published = contract["publish_date"]
        month = date.fromisoformat(published).isoformat()[:7] if published else "undated"
        bucket = int(match[1]) // 1000
        tender = json.loads(contract.pop("tender_json") or "{}")
        source = "https://www.tenders.gov.au/Search/KeywordSearch?keyword=" + quote(cn_id, safe="")
        record = {
            "source_url": source,
            "contract": contract,
            "tender": {key: value for key, value in sorted(tender.items()) if key in TENDER_FIELDS},
            "suppliers": [],
            "versions": [],
        }
        if supplier_id == cn_id:
            record["suppliers"] = supplier_rows
            supplier_id, supplier_rows = next(suppliers, (None, []))
        if version_id == cn_id:
            record["versions"] = version_rows
            version_id, version_rows = next(versions, (None, []))
        if (supplier_id and supplier_id < cn_id) or (version_id and version_id < cn_id):
            raise ValueError(f"Found a supplier or version without a contract before {cn_id}")
        document = yaml.dump(record, Dumper=DUMPER, sort_keys=False, allow_unicode=True)
        yield f"{month}/{bucket}/{cn_id}.yaml", document.encode("utf-8")
    if supplier_id or version_id:
        raise ValueError(f"Found a supplier or version without a contract: {supplier_id or version_id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path, help="New directory for the exported YAML files")
    args = parser.parse_args()
    count = 0
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN")
        args.output.mkdir(parents=True)
        for filename, content in notice_files(con):
            output = args.output / filename
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(content)
            count += 1
    print(f"Exported {count:,} notices to {args.output}")


if __name__ == "__main__":
    main()
