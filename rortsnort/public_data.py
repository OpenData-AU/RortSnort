"""Export public records and apply cited JSON Lines corrections."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import sqlite3

from . import curated, db

# Source identifiers or published fields, independent of local SQLite row IDs.
SOURCE_KEYS = {
    "parliaments": "pid",
    "parties": "name",
    "party_aliases": "alias",
    "people": "phid",
    "electorates": "name state",
    "member_service": "phid chamber start_date electorate",
    "party_membership": "phid party_name start_date",
    "ministries": "ministry_id",
    "ministry_roles": "ministry_id phid role start_date",
    "governments": "start_date",
    "party_officials": "source party_name role person_name start_date",
    "electorate_boundary_sets": "set_id",
    "electorate_boundaries": "set_id electorate",
    "electorate_results": "electorate state poll_date",
    "places": "kind name state",
    "grant_awards": "ga_id",
    "grant_award_versions": "ga_version_id",
    "grant_opportunities": "go_id",
    "contracts": "cn_id",
    "contract_suppliers": "cn_id name",
    "abr_entities": "abn",
    "abr_names": "abn name_type name",
    "abr_history": "abn kind value from_date",
    "asic_companies": "acn",
    "aec_receipts": "fy return_type recipient_name received_from receipt_type",
    "aec_donations_made": "fy donor_name donation_to date",
    "aec_returns": "fy kind name lodged_on_behalf_of",
    "state_donations": "source source_ref",
    "lobby_firms": "org_id",
    "lobby_lobbyists": "org_id name published_on",
    "lobby_clients": "org_id name published_on",
    "lobby_owners": "org_id name published_on",
}
GENERATED_KEYS = {
    "company_officers": "company person_name role appointed body",
    "endorsements": "endorsed_org person_name affiliated_org",
    "entity_names": "abn raw_name origin",
    "aec_names": "raw_name",
    "state_donor_names": "raw_name",
    "award_context": "kind award_id",
    "award_location": "kind award_id",
    "award_member": "kind award_id",
    "entity_lobbying": "abn org_id role client_name",
    "grant_facts": "ga_id",
    "contract_facts": "cn_id",
    "place_electorates": "set_id kind name state electorate",
    "grant_flags": "ga_id flag",
    "name_matches": "kind award_id person_kind person_name entity_name",
    "donor_matches": "aec_name abn entity_name",
    "state_donor_matches": "donor_name abn entity_name",
}
EXCLUDED = {
    "id", "raw_json", "detail_fetched_at", "fetched_at", "updated_at", "donor_address", "address_used",
    "government_id", "person_ref",
}
PARTY_REFS = {k: k.removesuffix("_id") + "_reference" for k in ("party_id", "parent_party_id", "recipient_party_id")}


@dataclass(frozen=True)
class Correction:
    table: str
    match: dict
    before: dict | None
    after: dict
    source_url: str
    reason: str

    @property
    def identity(self):
        return self.table + ":" + json.dumps(self.match, sort_keys=True, ensure_ascii=False)


def _columns(con, table):
    return {row[1]: row[2] for row in con.execute(f"PRAGMA table_info({table})")}


def _public_fields(columns, table):
    names = PARTY_REFS | {"geom_wkb": "geometry"}
    return {names.get(k, k): (k, kind) for k, kind in columns.items()
            if k not in EXCLUDED and not (table.endswith("_matches") and k == "notes")}


def catalog(con):
    return {
        table: {"match_fields": keys.split(), "fields": list(_public_fields(_columns(con, table), table)),
                "contribute": "corrections" if table in SOURCE_KEYS else "source data"}
        for table, keys in (SOURCE_KEYS | GENERATED_KEYS).items()
    }


def _check_fields(location, values, fields):
    if not isinstance(values, dict) or values.keys() - fields.keys():
        raise ValueError(f"{location}: expected an object containing only public dataset fields")
    for field, value in values.items():
        column, kind = fields[field]
        if value is None:
            continue
        if column in PARTY_REFS or kind == "TEXT":
            valid = isinstance(value, str)
        elif kind == "INTEGER":
            valid = type(value) is int and -(2**63) <= value < 2**63
        elif kind == "REAL":
            valid = type(value) in (int, float) and -1.8e308 < value < 1.8e308 and math.isfinite(value)
        else:
            valid = isinstance(value, dict) and value.get("type") in ("Point", "Polygon", "MultiPolygon")
            if valid:
                from shapely.geometry import shape
                try:
                    geometry = shape(value)
                    valid = not geometry.is_empty and geometry.is_valid
                except (KeyError, TypeError, ValueError):
                    valid = False
        if not valid:
            raise ValueError(f"{location}: invalid value for {field}")


def read_corrections(con, public_dir=curated.PUBLIC_DIR):
    records = {}
    for path in sorted((public_dir / "corrections").glob("*.jsonl")):
        table = path.stem
        if table not in SOURCE_KEYS:
            raise ValueError(f"{path}: unknown or generated dataset {table!r}")
        fields = _public_fields(_columns(con, table), table)
        required = SOURCE_KEYS[table].split()
        for location, raw in curated.json_lines(path):
            if raw.keys() != {"match", "before", "after", "source_url", "reason"}:
                raise ValueError(f"{location}: expected match, before, after, source_url and reason")
            if not curated.cited_url(raw["source_url"]) or not isinstance(raw["reason"], str) or not raw["reason"].strip():
                raise ValueError(f"{location}: a public source URL and reason are required")
            match, before, after = raw["match"], raw["before"], raw["after"]
            _check_fields(location, match, fields)
            _check_fields(location, after, fields)
            if not set(required) <= match.keys() or "geometry" in match or not after:
                raise ValueError(f"{location}: match requires {', '.join(required)} and after needs a value")
            if before is not None:
                _check_fields(location, before, fields)
                if before.keys() != after.keys() or before == after:
                    raise ValueError(f"{location}: before and after must name the same fields and change a value")
                overlap = before
            else:
                overlap = after
            if any(match[k] != overlap[k] for k in match.keys() & overlap.keys()):
                raise ValueError(f"{location}: match disagrees with the original or new record")
            correction = Correction(table, **raw)
            if correction.identity in records:
                raise ValueError(f"{location}: duplicate correction for {match}")
            records[correction.identity] = correction
    return records


def _database_values(con, fields, values):
    result = {}
    for field, value in values.items():
        column, _ = fields[field]
        if value is not None and column in PARTY_REFS:
            party = con.execute("SELECT party_id FROM parties WHERE name=?", (value,)).fetchone()
            if party is None:
                raise ValueError(f"unknown party {value!r}")
            value = party[0]
        if value is not None and column == "geom_wkb":
            from shapely.geometry import shape
            value = shape(value).wkb
        result[column] = value
    return result


def _where(values):
    return " AND ".join(f"{k} IS ?" for k in values)


def _find(con, table, values):
    return [row[0] for row in con.execute(
        f"SELECT rowid FROM {table} WHERE {_where(values)} LIMIT 2", tuple(values.values())
    )]


def _change(con, table, rowid, values):
    slots = ", ".join(f"{k}=?" for k in values)
    con.execute(f"UPDATE {table} SET {slots} WHERE rowid=?", (*values.values(), rowid))


def _apply_one(con, correction):
    table = correction.table
    columns = _columns(con, table)
    fields = _public_fields(columns, table)
    match = _database_values(con, fields, correction.match)
    after = _database_values(con, fields, correction.after)
    before = _database_values(con, fields, correction.before or {})
    targets = _find(con, table, match | before)
    current = _find(con, table, match | after)
    if len(current) > 1 or len(targets) > 1 or (targets and current and targets != current):
        raise ValueError(f"ambiguous correction: {correction.identity}")
    if current:
        return "already_current", None
    if correction.before is None:
        if targets:
            return "unmatched", None
        if "raw_json" in columns:
            after["raw_json"] = "{}"
        new_row = match | after
        slots = ", ".join("?" for _ in new_row)
        rowid = con.execute(f"INSERT INTO {table} ({', '.join(new_row)}) VALUES ({slots})", tuple(new_row.values())).lastrowid
        row = con.execute(f"SELECT * FROM {table} WHERE rowid=?", (rowid,)).fetchone()
        return "applied", _export_record(con, fields, row, {})
    if not targets:
        return "unmatched", None
    _change(con, table, targets[0], after)
    return "applied", None


def _undo(con, correction, added_row):
    table = correction.table
    fields = _public_fields(_columns(con, table), table)
    current = added_row or correction.match | correction.after
    if added_row:
        # Preserve later source updates to records originally added by a contribution.
        current = {k: v for k, v in current.items() if k in fields}
    targets = _find(con, table, _database_values(con, fields, current))
    if len(targets) > 1:
        raise ValueError(f"ambiguous reversal: {correction.identity}")
    if not targets:
        return False
    if correction.before is None:
        con.execute(f"DELETE FROM {table} WHERE rowid=?", (targets[0],))
    else:
        _change(con, table, targets[0], _database_values(con, fields, correction.before))
    return True


def apply(con, public_dir=curated.PUBLIC_DIR):
    """Reconcile checked-in corrections and report any rows needing review."""
    incoming = read_corrections(con, public_dir)
    summary = {"applied": 0, "reverted": 0, "already_current": 0, "unmatched": [], "tables": []}
    changed = set()
    with db.transaction(con):
        existing = list(con.execute("SELECT identity, correction_json, inserted_json FROM public_data_applied ORDER BY rowid DESC"))
        retained = {}
        for identity, encoded, added in existing:
            old = Correction(**json.loads(encoded))
            new = incoming.get(identity)
            if new and (new.match, new.before, new.after) == (old.match, old.before, old.after):
                retained[identity] = encoded
                continue
            if _undo(con, old, json.loads(added) if added else None):
                summary["reverted"] += 1
                changed.add(old.table)
            con.execute("DELETE FROM public_data_applied WHERE identity=?", (identity,))
        for identity, correction in incoming.items():
            status, added = _apply_one(con, correction)
            if status == "unmatched":
                summary[status].append(identity)
            else:
                summary[status] += 1
            if status == "applied":
                changed.add(correction.table)
            encoded = db.dumps(asdict(correction))
            if status == "applied" or (identity in retained and encoded != retained[identity]):
                con.execute(
                    """INSERT INTO public_data_applied(identity, correction_json, inserted_json) VALUES (?, ?, ?)
                    ON CONFLICT(identity) DO UPDATE SET correction_json=excluded.correction_json,
                    inserted_json=coalesce(excluded.inserted_json, public_data_applied.inserted_json)""",
                    (identity, encoded, db.dumps(added) if added else None),
                )
    summary["tables"] = sorted(changed)
    return summary


def _export_record(con, fields, row, parties):
    record = {}
    for field, (column, _) in fields.items():
        value = row[column]
        if column in PARTY_REFS and value is not None:
            if value not in parties:
                party = con.execute("SELECT name FROM parties WHERE party_id=?", (value,)).fetchone()
                parties[value] = party[0] if party else None
            value = parties[value]
        elif column == "geom_wkb" and value is not None:
            from shapely.geometry import mapping
            from shapely.wkb import loads
            value = mapping(loads(value))
        record[field] = value
    return record


def export_rows(con, table, *, match=None, limit=-1):
    keys = (SOURCE_KEYS | GENERATED_KEYS)[table]
    fields = _public_fields(_columns(con, table), table)
    match = match or {}
    _check_fields(table, match, fields)
    filters = _database_values(con, fields, match)
    where = f" WHERE {_where(filters)}" if filters else ""
    parties = {}
    # Select only public columns, without loading raw source blobs.
    select = ", ".join(column for column, _ in fields.values())
    query = f"SELECT {select} FROM {table}{where} ORDER BY {', '.join(keys.split())} LIMIT ?"
    for row in con.execute(query, (*filters.values(), limit)):
        yield _export_record(con, fields, row, parties)


def fingerprint(public_dir=curated.PUBLIC_DIR):
    digest = hashlib.sha256()
    for file in sorted(public_dir.glob("*/*.jsonl")):
        digest.update(str(file.relative_to(public_dir)).encode() + b"\0")
        digest.update(file.read_bytes() + b"\0")
    return digest.hexdigest()


def validate(public_dir=curated.PUBLIC_DIR):
    # PR validation needs the local schema only.
    with sqlite3.connect(":memory:") as con:
        con.executescript(db.SCHEMA.read_text())
        counts = {name: len(curated.read(name, public_dir)) for name in curated.FIELDS}
        counts["corrections"] = len(read_corrections(con, public_dir))
    return counts


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
