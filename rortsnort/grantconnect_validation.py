"""Validate the checked-in GrantConnect Detailed Export and its manifest."""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

from . import splitcsv
from .sources.grants_parse import build_header_map

MANIFEST = "manifest.json"
REQUIRED_HEADERS = {"ga_id", "agency", "recipient_name", "publish_date", "value"}
AWARD_ID = re.compile(r"GA[0-9]+(?:-V[0-9]+)?", re.IGNORECASE)


def inspect_export(folder: Path) -> dict:
    """Read every row, preserving the source's distinction between awards and revisions."""
    parts = splitcsv.parts_in(folder)
    if not parts or any(p.name != f"part-{i:03d}.csv" for i, p in enumerate(parts, 1)):
        raise ValueError(f"{folder}: expected contiguous parts beginning at part-001.csv")
    expected_header = None
    seen = set()
    part_counts = {}
    for path in parts:
        if path.stat().st_size > 100 * 1024**2:
            raise ValueError(f"{path}: exceeds GitHub's 100 MiB file limit")
        with path.open(encoding="utf-16", newline="") as file:
            reader = csv.reader(file, delimiter="\t", strict=True)
            try:
                header = [column.strip() for column in next(reader, [])]
                if expected_header is None:
                    fields = build_header_map(header)
                    missing = REQUIRED_HEADERS - fields.keys()
                    if missing:
                        raise ValueError(f"{path}: missing export columns {', '.join(sorted(missing))}")
                    if len(header) != len(set(header)):
                        raise ValueError(f"{path}: duplicate export header")
                    expected_header = header
                    id_index = header.index(fields["ga_id"])
                if header != expected_header:
                    raise ValueError(f"{path}: export header differs from the first part")
                count = 0
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError(f"{path}:{reader.line_num}: expected {len(header)} columns, got {len(row)}")
                    award_id = row[id_index].strip().upper()
                    if not AWARD_ID.fullmatch(award_id):
                        raise ValueError(f"{path}:{reader.line_num}: invalid Grant Award ID {award_id!r}")
                    if award_id in seen:
                        raise ValueError(f"{path}:{reader.line_num}: duplicate Grant Award ID {award_id}")
                    seen.add(award_id)
                    count += 1
            except (csv.Error, UnicodeError) as exc:
                raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc
        if not count:
            raise ValueError(f"{path}: contains no award records")
        part_counts[path.name] = count
    return {"rows": len(seen), "parts": part_counts, "source_sha256": splitcsv.joined_sha256(parts)}


def validate(folder: Path) -> dict:
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    actual = inspect_export(folder)
    if manifest != actual:
        raise ValueError(f"{folder / MANIFEST}: part counts, row count or original export SHA-256 do not match")
    return actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--source", type=Path, help="Compare to the original download and print a new manifest")
    args = parser.parse_args()
    try:
        if args.source is None:
            result = validate(args.folder)
        else:
            result = inspect_export(args.folder)
            if result["source_sha256"] != splitcsv.sha256(args.source):
                raise ValueError(f"{args.source}: the parts differ from the original download")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
