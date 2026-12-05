"""split-csv: parts under the size limit, cut only between records, and rejoining byte for byte."""
from pathlib import Path

import pytest

from rortsnort import splitcsv
from rortsnort.sources import grants, grants_parse as gp

HEADER = "01. Agency Name\t03. Grant Award ID\t17. Purpose\r\n"


def _rows(n):
    # Every third purpose is quoted and spans lines, with an escaped quote, like the real dashboard export.
    for i in range(n):
        purpose = f'"Line one of {i}\r\nline two with ""quotes""\r\nend"' if i % 3 == 0 else f"Plain purpose {i}"
        yield f"Dept {i % 5}\tGA{100000 + i}\t{purpose}\r\n"


def _write(path: Path, text: str, encoding: str, bom: bytes) -> Path:
    path.write_bytes(bom + text.encode(encoding))
    return path


@pytest.mark.parametrize("encoding,bom", [("utf-16-le", b"\xff\xfe"), ("utf-8", b"")])
def test_split_respects_limit_and_rejoins_exactly(tmp_path, encoding, bom):
    src = _write(tmp_path / "Export data.csv", HEADER + "".join(_rows(300)), encoding, bom)
    parts = splitcsv.split(src, max_bytes=4_000)
    assert len(parts) > 3
    assert parts[0].parent == tmp_path / "export-data"
    header = bom + HEADER.encode(encoding)
    for p in parts:
        data = p.read_bytes()
        assert len(data) <= 4_000
        assert data.startswith(header)
        # no part ends inside a quoted field: every part has an even number of quotes
        assert data.decode("utf-16" if bom else "utf-8").count('"') % 2 == 0
    joined = splitcsv.join(parts, tmp_path / "joined.csv")
    assert joined.read_bytes() == src.read_bytes()


def test_parts_parse_to_the_same_records_as_the_whole_file(tmp_path):
    src = _write(tmp_path / "dash.csv", HEADER + "".join(_rows(200)), "utf-16-le", b"\xff\xfe")
    parts = splitcsv.split(src, tmp_path / "parts", max_bytes=3_000)
    whole = [r["ga_id"] for batch, _ in gp.iter_dashboard(src) for r in batch]
    split = [r["ga_id"] for p in parts for batch, _ in gp.iter_dashboard(p) for r in batch]
    assert split == whole and len(whole) == 200
    purposes = {r["_raw"]["17. Purpose"] for p in parts for batch, _ in gp.iter_dashboard(p) for r in batch}
    assert 'Line one of 0\r\nline two with "quotes"\r\nend' in purposes  # multi-line field kept whole


def test_record_larger_than_a_part_is_refused(tmp_path):
    src = _write(tmp_path / "big.csv", HEADER + "Dept\tGA1\t" + "x" * 5_000 + "\r\n", "utf-8", b"")
    with pytest.raises(ValueError, match="single record"):
        splitcsv.split(src, max_bytes=1_000)


def test_resplit_replaces_old_parts(tmp_path):
    src = _write(tmp_path / "e.csv", HEADER + "".join(_rows(100)), "utf-8", b"")
    first = splitcsv.split(src, max_bytes=1_500)
    second = splitcsv.split(src, max_bytes=50_000)
    assert len(first) > 1 and splitcsv.parts_in(second[0].parent) == second == [second[0]]


def test_import_grants_takes_a_folder_of_dashboard_parts(tmp_path, monkeypatch):
    src = _write(tmp_path / "dash.csv", HEADER + "".join(_rows(50)), "utf-16-le", b"\xff\xfe")
    parts = splitcsv.split(src, tmp_path / "parts", max_bytes=2_000)
    seen = {}
    monkeypatch.setattr(grants, "import_dashboard", lambda con, paths: seen.setdefault("paths", paths) and {"rows": 0})
    grants.import_export(None, tmp_path / "parts")
    assert seen["paths"] == parts  # all parts, in order, as one dashboard import
