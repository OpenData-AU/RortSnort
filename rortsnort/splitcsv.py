"""Split a large CSV into parts small enough for GitHub (100 MB per file), and join them back.

- Parts break only between records. A quoted field may contain line breaks (the GrantConnect dashboard export has
  thousands), so a record runs until its double quotes balance.
- Each part starts with the source's byte-order mark and header row, so every part is a valid export on its own:
  `rortsnort import-grants <folder>` imports the parts in order as one export.
- Record text is copied unchanged, so joining the parts (dropping the repeated BOM and header) gives back the
  original file byte for byte. `split` checks this before it returns.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterator

MAX_PART_BYTES = 95_000_000  # under GitHub's 100 MB hard limit, with room for the header


def _encoding(path: Path) -> tuple[str, bytes, str]:
    """(codec used to read, byte-order mark, codec used to write without a BOM)."""
    with open(path, "rb") as f:
        head = f.read(3)
    if head[:2] == b"\xff\xfe":
        return "utf-16", b"\xff\xfe", "utf-16-le"
    if head[:2] == b"\xfe\xff":
        return "utf-16", b"\xfe\xff", "utf-16-be"
    if head == b"\xef\xbb\xbf":
        return "utf-8-sig", b"\xef\xbb\xbf", "utf-8"
    return "utf-8", b"", "utf-8"


def _records(f) -> Iterator[str]:
    """Whole CSV records, line endings included, from a file opened with newline=''."""
    buf, quotes = [], 0
    for line in f:
        buf.append(line)
        quotes += line.count('"')
        if quotes % 2 == 0:  # escaped quotes ("") come in pairs, so parity marks the end of a record
            yield "".join(buf)
            buf, quotes = [], 0
    if buf:
        yield "".join(buf)  # an unterminated quote at end of file: keep the text as it is


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def split(path: Path, out_dir: Path | None = None, max_bytes: int = MAX_PART_BYTES) -> list[Path]:
    """Write path's records into out_dir/part-001.csv, part-002.csv … (default out_dir: a folder next to the file,
    named after it). Returns the parts. Raises if the parts don't join back to the original exactly."""
    path = Path(path)
    out_dir = Path(out_dir) if out_dir else path.parent / slug(path.stem)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("part-*.csv"):  # re-splitting replaces the previous parts
        old.unlink()
    read_as, bom, write_as = _encoding(path)
    parts: list[Path] = []
    with open(path, encoding=read_as, newline="") as f:
        header = (bom + f.readline().encode(write_as))
        if len(header) >= max_bytes:
            raise ValueError("header row alone is larger than a part")
        out, size, rows = None, 0, 0
        for rec in _records(f):
            data = rec.encode(write_as)
            if out is None or (size + len(data) > max_bytes and rows):
                if out:
                    out.close()
                parts.append(out_dir / f"part-{len(parts) + 1:03d}.csv")
                out = open(parts[-1], "wb")
                out.write(header)
                size, rows = len(header), 0
            if size + len(data) > max_bytes:
                raise ValueError(f"a single record of {len(data):,} bytes doesn't fit in a {max_bytes:,}-byte part")
            out.write(data)
            size += len(data)
            rows += 1
        if out:
            out.close()
    if not parts:  # header only
        parts.append(out_dir / "part-001.csv")
        parts[0].write_bytes(header)
    if sha256(path) != joined_sha256(parts):
        raise RuntimeError(f"split check failed: the parts in {out_dir} don't rebuild {path.name}")
    return parts


def parts_in(folder: Path) -> list[Path]:
    return sorted(Path(folder).glob("part-*.csv"))


def iter_joined(parts: list[Path], chunk: int = 1 << 20) -> Iterator[bytes]:
    """The original file's bytes: the first part whole, then each later part without its BOM and header."""
    for i, p in enumerate(parts):
        read_as, bom, write_as = _encoding(p)
        with open(p, "rb") as f:
            if i:
                with open(p, encoding=read_as, newline="") as t:
                    skip = len(bom) + len(t.readline().encode(write_as))
                f.seek(skip)
            while block := f.read(chunk):
                yield block


def join(parts: list[Path], dest: Path) -> Path:
    with open(dest, "wb") as out:
        for block in iter_joined(parts):
            out.write(block)
    return dest


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def joined_sha256(parts: list[Path]) -> str:
    h = hashlib.sha256()
    for block in iter_joined(parts):
        h.update(block)
    return h.hexdigest()
