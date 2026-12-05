import json

import pytest

from rortsnort import grantconnect_validation, splitcsv


HEADER = "Grant Award ID\tAgency Name\tRecipient Name\tPublish Date\tValue\tPurpose\n"


def award(award_id):
    return f'{award_id}\tAgency\tRecipient\t01-Jan-2024\t25\t"First line\nsecond line"\n'


def test_manifest_detects_missing_last_part(tmp_path):
    source = tmp_path / "download.csv"
    source.write_text(HEADER + award("GA1") + award("GA1-V1"), encoding="utf-16")
    folder = tmp_path / "parts"
    parts = splitcsv.split(source, folder, max_bytes=310)
    assert len(parts) == 2

    manifest = grantconnect_validation.inspect_export(folder)
    assert manifest["rows"] == 2
    assert manifest["source_sha256"] == splitcsv.sha256(source)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert grantconnect_validation.validate(folder) == manifest

    parts[-1].unlink()
    with pytest.raises(ValueError, match="do not match"):
        grantconnect_validation.validate(folder)


@pytest.mark.parametrize(
    ("row", "error"),
    [
        (award("ga1"), "duplicate Grant Award ID GA1"),
        (award("GA123-noise"), "invalid Grant Award ID"),
        ("GA2\tAgency\n", "expected 6 columns, got 2"),
    ],
)
def test_checks_rows_across_all_parts(tmp_path, row, error):
    (tmp_path / "part-001.csv").write_text(HEADER + award("GA1"), encoding="utf-16")
    (tmp_path / "part-002.csv").write_text(HEADER + row, encoding="utf-16")
    with pytest.raises(ValueError, match=error):
        grantconnect_validation.inspect_export(tmp_path)
