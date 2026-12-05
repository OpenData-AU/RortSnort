"""Per-award YAML contributions and exports, including GrantConnect revisions."""
from __future__ import annotations

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import yaml
from yaml.constructor import ConstructorError

from . import db

AWARD_ID = re.compile(r"GA[0-9]+")


class UniqueKeyLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node)
            if not isinstance(key, str) or key in mapping:
                raise ConstructorError(None, None, "expected unique string keys", key_node.start_mark)
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def correction_rows(public_dir):
    """Convert per-award contributions to the same records used by JSON Lines corrections."""
    folder = public_dir / "grants"
    for path in sorted([*folder.glob("*.yaml"), *folder.glob("*.yml")]):
        award_id = path.stem
        if path.suffix != ".yaml" or not AWARD_ID.fullmatch(award_id):
            raise ValueError(f"{path}: expected a filename like GA123.yaml")
        try:
            record = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
        except yaml.YAMLError as exc:
            raise ValueError(f"{path}: {exc}") from exc
        if not isinstance(record, dict) or not record or record.keys() - {"award", "revisions"}:
            raise ValueError(f"{path}: expected an award correction, revision corrections or both")
        revisions = record.get("revisions", {})
        if not isinstance(revisions, dict) or ("award" not in record and not revisions):
            raise ValueError(f"{path}: revisions must be keyed by GrantConnect revision ID")
        if "award" in record:
            yield "grant_awards", str(path), _with_match(path, record["award"], {"ga_id": award_id})
        for revision_id, correction in revisions.items():
            location = f"{path} ({revision_id})"
            if not re.fullmatch(rf"{award_id}-V[0-9]+", revision_id):
                raise ValueError(f"{location}: revision must belong to {award_id}")
            yield "grant_award_versions", location, _with_match(
                location, correction, {"ga_version_id": revision_id, "ga_id": award_id}
            )


def _with_match(location, correction, match):
    if not isinstance(correction, dict) or correction.keys() != {"before", "after", "source_url", "reason"}:
        raise ValueError(f"{location}: expected before, after, source_url and reason")
    for field in ("before", "after"):
        values = correction[field]
        if isinstance(values, dict) and match.keys() & values.keys():
            raise ValueError(f"{location}: record IDs come from the filename and revision key")
    return {"match": match, **correction}


def dump(record):
    return yaml.dump(record, Dumper=getattr(yaml, "CSafeDumper", yaml.SafeDumper), sort_keys=False, allow_unicode=True)


def documents(con, award_id=None):
    from .public_data import export_rows

    if award_id is not None and not AWARD_ID.fullmatch(award_id):
        raise ValueError("Expected a GrantConnect award ID such as GA123")
    match = {"ga_id": award_id} if award_id else None
    # Group revision rows once. Awards are yielded in stable ID order.
    revisions = {}
    for row in export_rows(con, "grant_award_versions", match=match):
        revisions.setdefault(row["ga_id"], []).append(row)
    for award in export_rows(con, "grant_awards", match=match):
        yield {"award": award, "revisions": revisions.pop(award["ga_id"], [])}
    if revisions:
        raise ValueError(f"Grant revision has no parent award: {next(iter(revisions))}")


def export_archive(con, output: Path):
    """Write a ZIP with one YAML member per award and atomically publish it locally."""
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    count = 0
    with TemporaryDirectory(dir=output.parent, prefix=".grant-yaml-") as temporary:
        snapshot = Path(temporary) / "grants.zip"
        with db.transaction(con), ZipFile(snapshot, "x", compression=ZIP_DEFLATED, compresslevel=3) as archive:
            for document in documents(con):
                award = document["award"]
                award_id = award["ga_id"]
                if not AWARD_ID.fullmatch(award_id):
                    raise ValueError(f"Invalid GrantConnect award ID: {award_id!r}")
                bucket = (award_id[2:].zfill(4))[:-3]
                publish_date = award["publish_date"]
                if publish_date and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])-[0-9]{2}", publish_date):
                    raise ValueError(f"Invalid publication date for {award_id}: {publish_date!r}")
                month = publish_date[:7] if publish_date else "undated"
                archive.writestr(f"grants/{month}/{bucket}/{award_id}.yaml", dump(document))
                count += 1
        os.link(snapshot, output)
    return count
