"""Checked-in public transcriptions, with a CSV fallback for older data directories."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from .db import SEED_DIR

PUBLIC_DIR = SEED_DIR.parent / "public"
FIELDS = {
    "company_officers": (
        "company", "abn", "acn", "person_name", "role", "body", "appointed", "ceased", "source_url", "notes",
    ),
    "party_officials": ("party", "branch", "role", "person_name", "start_date", "end_date", "source_url", "notes"),
    "coal_australia_supporters": ("person_name", "title_on_page", "company", "category", "source_url", "notes"),
    "organisations": ("company", "abn", "acn", "source_url", "notes"),
    "officer_identity_reviews": ("company", "person_name", "decision", "detail", "source_url"),
}
REQUIRED = {
    "company_officers": ("company", "person_name", "role", "body"),
    "party_officials": ("party", "role", "person_name"),
    "coal_australia_supporters": ("person_name", "category"),
    "organisations": ("company",),
    "officer_identity_reviews": ("company", "person_name", "decision", "detail"),
}
FLAG_FIELDS = ("former_mp", "former_mp_detail", "aec_donor", "aec_donor_detail")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON property {key!r}")
        result[key] = value
    return result


def json_lines(path: Path):
    with path.open(encoding="utf-8") as file:
        for number, line in enumerate(file, 1):
            if not line.strip():
                continue
            location = f"{path}:{number}"
            try:
                raw = json.loads(line, object_pairs_hook=_unique_object)
            except ValueError as exc:
                raise ValueError(f"{location}: {exc}") from exc
            if not isinstance(raw, dict):
                raise ValueError(f"{location}: expected a JSON object")
            yield location, raw


def cited_url(value) -> bool:
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in ("http", "https") and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


def _identity(dataset, record):
    if dataset == "company_officers":
        org = record["acn"] or record["abn"] or record["company"]
        return org, record["person_name"], record["role"], record["appointed"], record["body"]
    if dataset == "party_officials":
        role = record["role"].lower().replace(" ", "_")
        return record["party"], role, record["person_name"], record["start_date"]
    if dataset == "organisations":
        return record["acn"] or record["abn"] or record["company"], record["source_url"]
    if dataset == "officer_identity_reviews":
        return record["company"], record["person_name"], record["decision"]
    return tuple(record[k] for k in ("person_name", "company", "title_on_page", "category"))


def read(dataset: str, public_dir: Path = PUBLIC_DIR) -> list[dict[str, str]]:
    path = public_dir / "curated" / f"{dataset}.jsonl"
    fields = FIELDS[dataset]
    seen = set()
    result = []
    for location, raw in json_lines(path):
        if raw.keys() - set(fields) or any(not isinstance(v, str) or v != v.strip() for v in raw.values()):
            raise ValueError(f"{location}: use documented fields with trimmed string values")
        row = {k: raw.get(k, "") for k in fields}
        if any(not row[k] for k in REQUIRED[dataset]) or not cited_url(row["source_url"]):
            raise ValueError(f"{location}: missing required field or public HTTP(S) source_url")
        for field, length in (("abn", 11), ("acn", 9)):
            if row.get(field) and not re.fullmatch(rf"[0-9]{{{length}}}", row[field]):
                raise ValueError(f"{location}: {field} must be a {length}-digit string")
        for start, end in (("appointed", "ceased"), ("start_date", "end_date")):
            try:
                for field in (start, end):
                    if row.get(field) and dt.date.fromisoformat(row[field]).isoformat() != row[field]:
                        raise ValueError
            except ValueError as exc:
                raise ValueError(f"{location}: dates must use YYYY-MM-DD") from exc
            if row.get(start) and row.get(end) and row[end] < row[start]:
                raise ValueError(f"{location}: {end} precedes {start}")
        if "body" in row and row["body"] not in ("board", "executive", "committee"):
            raise ValueError(f"{location}: unknown governing body {row['body']!r}")
        if "category" in row and row["category"] not in ("industry_leader", "politician", "associate_member"):
            raise ValueError(f"{location}: unknown endorsement category {row['category']!r}")
        if "decision" in row and row["decision"] not in ("former_mp", "namesake", "aph_id", "donor_note"):
            raise ValueError(f"{location}: unknown identity decision {row['decision']!r}")
        identity = _identity(dataset, row)
        if identity in seen:
            raise ValueError(f"{location}: duplicate {dataset} record {identity!r}")
        seen.add(identity)
        result.append(row)
    return result


def loader_rows(dataset: str, seed_dir: Path) -> tuple[list[dict[str, str]], bool]:
    """Return the rows and whether they need their flags calculated."""
    public_dir = seed_dir.parent / "public"
    if (public_dir / "curated").is_dir():
        return read(dataset, public_dir), True
    path = seed_dir / f"{dataset}.csv"
    if path.exists():
        with path.open(newline="", encoding="utf-8-sig") as file:
            return list(csv.DictReader(file)), False
    return [], False
