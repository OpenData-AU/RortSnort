import json
import sqlite3

import pytest

from rortsnort import curated, db, grant_yaml, public_data
from rortsnort.sources import company_officers, grants, party_registry


@pytest.fixture
def con():
    with sqlite3.connect(":memory:") as con:
        con.row_factory = sqlite3.Row
        db.init_db(con)
        yield con


def write_correction(folder, table, match, before, after):
    path = folder / "corrections" / f"{table}.jsonl"
    path.parent.mkdir(exist_ok=True)
    record = dict(match=match, before=before, after=after, source_url="https://example.org/notice", reason="Test source")
    with path.open("a") as file:
        file.write(json.dumps(record) + "\n")
    return path


def test_included_curated_files_load_without_legacy_exports(con):
    counts = public_data.validate()
    counts_loaded = company_officers.sync(con)
    assert counts_loaded["company_officers"] == counts["company_officers"]
    assert counts_loaded["endorsements"] == counts["coal_australia_supporters"]
    assert party_registry.load_seed(con) == counts["party_officials"]
    ids = [row[0] for row in con.execute("SELECT id FROM party_officials ORDER BY id")]
    assert party_registry.load_seed(con) == counts["party_officials"]
    assert [row[0] for row in con.execute("SELECT id FROM party_officials ORDER BY id")] == ids


def test_correction_reapplies_after_source_refresh_and_preserves_unrelated_changes(con, tmp_path):
    con.execute("INSERT INTO grant_awards(ga_id, recipient_name, raw_json) VALUES ('GA1', 'Old', '{}')")
    con.commit()
    path = write_correction(tmp_path, "grant_awards", {"ga_id":"GA1"}, {"recipient_name":"Old"}, {"recipient_name":"Corrected"})
    result = public_data.apply(con, tmp_path)
    assert result["applied"] == 1
    assert public_data.apply(con, tmp_path)["already_current"] == 1
    con.execute("UPDATE grant_awards SET recipient_name='Old', program='New program'")
    con.commit()
    assert public_data.apply(con, tmp_path)["applied"] == 1
    path.unlink()
    assert public_data.apply(con, tmp_path)["reverted"] == 1
    assert tuple(con.execute("SELECT recipient_name, program FROM grant_awards").fetchone()) == ("Old", "New program")


def test_new_upstream_value_is_never_overwritten_on_reapply(con, tmp_path):
    con.execute("INSERT INTO contracts(cn_id, value, raw_json) VALUES ('CN1', 10, '{}')")
    con.commit()
    path = write_correction(tmp_path, "contracts", {"cn_id":"CN1"}, {"value":10}, {"value":20})
    assert public_data.apply(con, tmp_path)["applied"] == 1
    con.execute("UPDATE contracts SET value=30")
    con.commit()
    assert len(public_data.apply(con, tmp_path)["unmatched"]) == 1
    path.unlink()
    assert len(public_data.apply(con, tmp_path)["not_reverted"]) == 1
    assert con.execute("SELECT value FROM contracts").fetchone()[0] == 30


def test_add_cited_contract_and_supplier_then_revert_in_dependency_order(con, tmp_path):
    supplier = write_correction(tmp_path, "contract_suppliers", {"cn_id":"CN1","name":"Supplier"}, None, {"abn":"12345678901"})
    contract = write_correction(tmp_path, "contracts", {"cn_id":"CN1"}, None, {"value":100})
    assert public_data.apply(con, tmp_path)["applied"] == 2
    assert public_data.apply(con, tmp_path)["already_current"] == 2
    supplier.unlink()
    contract.unlink()
    assert public_data.apply(con, tmp_path)["reverted"] == 2
    assert con.execute("SELECT count(*) FROM contracts").fetchone()[0] == 0


def test_ambiguous_disclosure_rolls_back_other_corrections(con, tmp_path):
    con.executemany("INSERT INTO aec_donations_made(fy, donor_name, donation_to, date, value) VALUES (?,?,?,?,?)",
                    [("2025-26", "Donor", "Party", "2025-10-01", 10)] * 2)
    con.execute("INSERT INTO contracts(cn_id, value, raw_json) VALUES ('CN1', 10, '{}')")
    con.commit()
    write_correction(tmp_path, "contracts", {"cn_id":"CN1"}, {"value":10}, {"value":20})
    write_correction(tmp_path, "aec_donations_made",
                     {"fy":"2025-26","donor_name":"Donor","donation_to":"Party","date":"2025-10-01"},
                     {"value":10}, {"value":20})
    with pytest.raises(ValueError, match="ambiguous correction"):
        public_data.apply(con, tmp_path)
    assert con.execute("SELECT value FROM contracts").fetchone()[0] == 10


def test_export_omits_raw_payloads_addresses_and_internal_ids(con):
    con.execute("""INSERT INTO state_donations(jurisdiction, source, source_ref, donor_name, donor_address, raw_json)
                   VALUES ('QLD', 'qld_eds', '123', 'Donor', 'Street address', '{"raw":"value"}')""")
    row, = public_data.export_rows(con, "state_donations", match={"source_ref":"123"})
    assert row["donor_name"] == "Donor"
    assert not ({"id", "donor_address", "raw_json"} & row.keys())


def test_json_lines_rejects_duplicate_properties(tmp_path):
    path = tmp_path / "invalid.jsonl"
    path.write_text('{"abn":"123","abn":"456"}\n')
    with pytest.raises(ValueError, match=r"invalid.jsonl:1: duplicate JSON property"):
        list(curated.json_lines(path))


def test_incomplete_correction_addition_is_rejected_without_source_records(con, tmp_path):
    write_correction(tmp_path, "grant_award_versions", {"ga_version_id": "GA1-V1"}, None, {"value": 20})
    with pytest.raises(ValueError, match="new record requires ga_id"):
        public_data.read_corrections(con, tmp_path)


def test_unknown_curated_dataset_is_rejected(tmp_path):
    folder = tmp_path / "curated"
    folder.mkdir()
    (folder / "company_directors.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown curated dataset"):
        public_data.validate(tmp_path)


def write_grant_yaml(folder, name, content):
    path = folder / "grants" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_grant_yaml_applies_award_and_revision_together(con, tmp_path):
    fingerprint = public_data.fingerprint(tmp_path)
    path = write_grant_yaml(tmp_path, "GA1.yaml", """\
award:
  before: null
  after: {value: 100}
  source_url: https://example.org/award
  reason: Original award
revisions:
  GA1-V1:
    before: null
    after: {value: 20}
    source_url: https://example.org/revision
    reason: Published increase
""")
    assert public_data.fingerprint(tmp_path) != fingerprint
    assert public_data.apply(con, tmp_path)["applied"] == 2
    grants.recompute_totals(con)
    document, = grant_yaml.documents(con, "GA1")
    assert document["award"]["total_value"] == 120
    assert [row["ga_version_id"] for row in document["revisions"]] == ["GA1-V1"]
    path.unlink()
    assert public_data.apply(con, tmp_path)["reverted"] == 2
    assert list(grant_yaml.documents(con)) == []


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("award: {}\naward: {}\n", "expected unique string keys"),
        ("revisions: {GA2-V1: {}}\n", "revision must belong to GA1"),
    ],
)
def test_invalid_grant_yaml_is_rejected(con, tmp_path, content, message):
    write_grant_yaml(tmp_path, "GA1.yaml", content)
    with pytest.raises(ValueError, match=message):
        public_data.read_corrections(con, tmp_path)


def test_duplicate_grant_correction_across_formats_is_rejected(con, tmp_path):
    write_correction(tmp_path, "grant_award_versions", {"ga_version_id": "GA1-V1"}, {"value": 1}, {"value": 2})
    write_grant_yaml(tmp_path, "GA1.yaml", """\
revisions:
  GA1-V1:
    before: {value: 1}
    after: {value: 3}
    source_url: https://example.org/revision
    reason: Corrected value
""")
    with pytest.raises(ValueError, match="duplicate correction for GA1-V1"):
        public_data.read_corrections(con, tmp_path)


def test_yaml_export_archive_has_one_member_per_award(con, tmp_path):
    from zipfile import ZipFile

    import yaml

    con.execute("INSERT INTO grant_awards(ga_id, publish_date, raw_json) VALUES ('GA1', '2025-04-02', '{}'), ('GA2', NULL, '{}')")
    con.execute("INSERT INTO grant_award_versions(ga_version_id, ga_id, raw_json) VALUES ('GA1-V1', 'GA1', '{}')")
    con.commit()
    path = tmp_path / "grants.zip"
    assert grant_yaml.export_archive(con, path) == 2
    with ZipFile(path) as archive:
        assert archive.namelist() == ["grants/2025-04/0/GA1.yaml", "grants/undated/0/GA2.yaml"]
        document = yaml.safe_load(archive.read("grants/2025-04/0/GA1.yaml"))
        assert document["award"]["ga_id"] == "GA1"
        assert "raw_json" not in document["award"]
        assert [row["ga_version_id"] for row in document["revisions"]] == ["GA1-V1"]


def test_archive_contains_normalized_tables_and_curation(con, tmp_path):
    from zipfile import ZipFile

    con.execute("INSERT INTO contracts (cn_id, value, raw_json) VALUES ('CN1', 400, '{}')")
    con.commit()
    path = tmp_path / "release.zip"
    counts = public_data.export_archive(con, path)
    with ZipFile(path) as archive:
        row = json.loads(archive.read("tables/contracts.jsonl"))
        manifest = json.loads(archive.read("manifest.json"))
        assert row["cn_id"] == "CN1" and "raw_json" not in row
        assert manifest["rows"] == counts
        assert counts["contracts"] == 1
        assert "curated/company_officers.jsonl" in archive.namelist()
    with pytest.raises(FileExistsError):
        public_data.export_archive(con, path)
