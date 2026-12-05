"""Export public records and apply cited JSON Lines corrections."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import io
from itertools import chain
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
    excluded = EXCLUDED
    if table == "parties":
        excluded = excluded | {"party_id"}
    if table.endswith("_matches"):
        excluded = excluded | {"notes"}
    return {names.get(k, k): (k, kind) for k, kind in columns.items() if k not in excluded}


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
    from .grant_yaml import correction_rows

    records = {}
    paths = {path.stem: path for path in (public_dir / "corrections").glob("*.jsonl")}
    for name in sorted(paths.keys() - SOURCE_KEYS.keys()):
        raise ValueError(f"{paths[name]}: unknown or generated dataset {name!r}")
    yaml_rows = {}
    for table, location, row in correction_rows(public_dir):
        yaml_rows.setdefault(table, []).append((location, row))
    for table in SOURCE_KEYS:
        if table not in paths and table not in yaml_rows:
            continue
        json_rows = curated.json_lines(paths[table]) if table in paths else ()
        entries = chain(json_rows, yaml_rows.get(table, ()))
        grant_targets = set()
        fields = _public_fields(_columns(con, table), table)
        column_info = list(con.execute(f"PRAGMA table_info({table})"))
        single_key = sum(row[5] != 0 for row in column_info) == 1
        required_columns = {
            name: default
            for _, name, kind, not_null, default, primary_key in column_info
            if not_null or (primary_key and single_key and kind != "INTEGER")
        }
        non_nullable = {field for field, (column, _) in fields.items() if column in required_columns}
        required = SOURCE_KEYS[table].split()
        for location, raw in entries:
            if raw.keys() != {"match", "before", "after", "source_url", "reason"}:
                raise ValueError(f"{location}: expected match, before, after, source_url and reason")
            if not curated.cited_url(raw["source_url"]) or not isinstance(raw["reason"], str) or not raw["reason"].strip():
                raise ValueError(f"{location}: a public source URL and reason are required")
            match, before, after = raw["match"], raw["before"], raw["after"]
            _check_fields(location, match, fields)
            _check_fields(location, after, fields)
            if not set(required) <= match.keys() or "geometry" in match or not after:
                raise ValueError(f"{location}: match requires {', '.join(required)} and after needs a value")
            if table == "party_officials" and match["source"] != "aec_register":
                raise ValueError(f"{location}: use the curated file for party officials outside the AEC register")
            if table == "party_officials" and "source" in after and after["source"] != "aec_register":
                raise ValueError(f"{location}: the AEC register source must be preserved")
            if table == "grant_awards" and (after.keys() | match.keys()) & {"variation_value", "total_value"}:
                raise ValueError(f"{location}: change the original award value or a grant_award_versions record")
            if before is not None:
                _check_fields(location, before, fields)
                if before.keys() != after.keys() or before == after:
                    raise ValueError(f"{location}: before and after must name the same fields and change a value")
                overlap = before
            else:
                overlap = after
                missing = {field for field in non_nullable if required_columns[fields[field][0]] is None} - (
                    match.keys() | after.keys()
                )
                if missing:
                    raise ValueError(f"{location}: new record requires {', '.join(sorted(missing))}")
            for values in (match, before or {}, after):
                if any(values[field] is None for field in non_nullable & values.keys()):
                    raise ValueError(f"{location}: required dataset fields cannot be null")
            if any(match[k] != overlap[k] for k in match.keys() & overlap.keys()):
                raise ValueError(f"{location}: match disagrees with the original or new record")
            correction = Correction(table, **raw)
            if correction.identity in records:
                raise ValueError(f"{location}: duplicate correction for {match}")
            if table in ("grant_awards", "grant_award_versions"):
                target = match[required[0]]
                if target in grant_targets:
                    raise ValueError(f"{location}: duplicate correction for {target}")
                grant_targets.add(target)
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
        if table == "grant_award_versions":
            parent = (match | after)["ga_id"]
            if not con.execute("SELECT 1 FROM grant_awards WHERE ga_id=?", (parent,)).fetchone():
                raise ValueError(f"unknown parent grant {parent!r} for {correction.identity}")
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
        if table == "grant_awards":
            current.pop("variation_value", None)
            current.pop("total_value", None)
    targets = _find(con, table, _database_values(con, fields, current))
    if len(targets) > 1:
        raise ValueError(f"ambiguous reversal: {correction.identity}")
    if not targets:
        return False
    if correction.before is None:
        if table == "contracts" and con.execute(
            "SELECT 1 FROM contract_suppliers WHERE cn_id=?", (current["cn_id"],)
        ).fetchone():
            return False
        if table == "grant_awards" and con.execute(
            "SELECT 1 FROM grant_award_versions WHERE ga_id=?", (current["ga_id"],)
        ).fetchone():
            return False
        con.execute(f"DELETE FROM {table} WHERE rowid=?", (targets[0],))
    else:
        _change(con, table, targets[0], _database_values(con, fields, correction.before))
    return True


def apply(con, public_dir=curated.PUBLIC_DIR):
    """Reconcile checked-in corrections and report any rows needing review."""
    incoming = read_corrections(con, public_dir)
    summary = {"applied": 0, "reverted": 0, "already_current": 0, "unmatched": [], "not_reverted": [], "tables": []}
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
            else:
                summary["not_reverted"].append(identity)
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
        if changed:
            pending = set(json.loads(db.get_state(con, "public_data_dirty") or "[]"))
            con.execute(
                """INSERT INTO sync_state(source, cursor) VALUES ('public_data_dirty', ?)
                   ON CONFLICT(source) DO UPDATE SET cursor=excluded.cursor""",
                (json.dumps(sorted(pending | changed)),),
            )
    summary["tables"] = sorted(changed)
    return summary


def sync(con):
    """Apply contributions before rebuilding the site's links."""
    from .sources import company_officers, party_registry

    # Validate the entire contribution set before updating curated records or corrections.
    validate()
    parties = party_registry.load_seed(con)
    result = apply(con)
    changed = set(json.loads(db.get_state(con, "public_data_dirty") or "[]"))
    if changed & {"aec_receipts", "aec_donations_made", "aec_returns"}:
        from .sources import aec_transparency
        with db.transaction(con):
            aec_transparency.build_names(con)
    if "state_donations" in changed:
        from .sources import state_disclosures
        state_disclosures.build_names(con)
    if changed & {"grant_awards", "grant_award_versions"}:
        from .sources import grants
        grants.recompute_totals(con)
    if changed & {"places", "electorate_boundaries", "electorate_boundary_sets"}:
        from .sources import boundaries
        boundaries.compute_place_shares(con)
    if changed:
        with db.transaction(con):
            con.execute("DELETE FROM sync_state WHERE source='public_data_dirty'")
    return {"party_officials": parties, **company_officers.sync(con), "corrections": result}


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


def export_archive(con, output, public_dir=curated.PUBLIC_DIR):
    """Package a consistent public snapshot as one JSON Lines file per dataset."""
    from os import link
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from zipfile import ZIP_DEFLATED, ZipFile

    counts = {}
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    with TemporaryDirectory(dir=output.parent, prefix=".public-export-") as temporary:
        snapshot = Path(temporary) / "public-data.zip"
        with db.transaction(con), ZipFile(snapshot, "x", compression=ZIP_DEFLATED, compresslevel=3) as archive:
            datasets = catalog(con)
            for dataset in datasets:
                count = 0
                with archive.open(f"tables/{dataset}.jsonl", "w", force_zip64=True) as member:
                    with io.TextIOWrapper(member, encoding="utf-8", newline="\n") as stream:
                        for record in export_rows(con, dataset):
                            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                            count += 1
                counts[dataset] = count
            for path in contribution_files(public_dir):
                archive.write(path, path.relative_to(public_dir))
            manifest = {"format": "jsonl", "rows": counts, "datasets": datasets}
            archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        link(snapshot, output)
    return counts


def contribution_files(public_dir):
    return sorted([*public_dir.glob("*/*.jsonl"), *public_dir.glob("grants/*.yaml"), *public_dir.glob("grants/*.yml")])


def fingerprint(public_dir=curated.PUBLIC_DIR):
    digest = hashlib.sha256()
    for file in contribution_files(public_dir):
        digest.update(str(file.relative_to(public_dir)).encode() + b"\0")
        digest.update(file.read_bytes() + b"\0")
    return digest.hexdigest()


def validate(public_dir=curated.PUBLIC_DIR):
    # PR validation needs the local schema only.
    for file in (public_dir / "curated").glob("*.jsonl"):
        if file.stem not in curated.FIELDS:
            raise ValueError(f"{file}: unknown curated dataset")
    with sqlite3.connect(":memory:") as con:
        con.executescript(db.SCHEMA.read_text())
        counts = {name: len(curated.read(name, public_dir)) for name in curated.FIELDS}
        counts["corrections"] = len(read_corrections(con, public_dir))
    return counts


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
