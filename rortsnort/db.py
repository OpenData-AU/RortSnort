"""SQLite connection and small helpers."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("RORTSNORT_DATA", ROOT / "data"))
DB_PATH = Path(os.environ.get("RORTSNORT_DB", DATA_DIR / "rortsnort.sqlite"))
RAW_DIR = DATA_DIR / "raw"
SEED_DIR = ROOT / "data" / "seed"
SCHEMA = Path(__file__).with_name("schema.sql")


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


_ADDED_COLUMNS = [("grant_awards", "total_value", "REAL"), ("grant_facts", "recipient_name", "TEXT"),
                  ("grant_awards", "delivery_postcode", "TEXT"), ("grant_awards", "delivery_state", "TEXT"),
                  ("grant_awards", "delivery_country", "TEXT"),
                  ("grant_facts", "member_name", "TEXT"), ("contracts", "version", "INTEGER"),
                  ("contracts", "withdrawn", "INTEGER NOT NULL DEFAULT 0"), ("contract_facts", "withdrawn", "INTEGER NOT NULL DEFAULT 0"),
                  ("contracts", "published_value", "REAL"), ("contracts", "value_note", "TEXT")] + [
    ("company_officers", c, "TEXT") for c in ("abn", "company", "body", "source_url", "notes", "former_mp", "former_mp_detail",
                                              "aec_donor", "aec_donor_detail")]


def init_db(con: sqlite3.Connection) -> None:
    for table, col, typ in _ADDED_COLUMNS:  # columns added after a DB was first created
        if con.execute(f"SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
            if col not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    _migrate_party_officials_unique(con)
    _migrate_officer_key(con)
    con.executescript(SCHEMA.read_text())
    _backfill_delivery(con)
    _init_fts(con)
    con.commit()


def _backfill_delivery(con: sqlite3.Connection) -> None:
    """Exports were stored as activity_location 'NSW 2148' before delivery postcode/state had their own columns."""
    con.execute("""UPDATE grant_awards SET delivery_state=substr(activity_location,1,length(activity_location)-5),
                   delivery_postcode=substr(activity_location,-4)
                   WHERE activity_location GLOB '[A-Z]* [0-9][0-9][0-9][0-9]' AND delivery_postcode IS NULL""")
    con.commit()


def _migrate_officer_key(con: sqlite3.Connection) -> None:
    """Replace the ACN-only key so distinct organisations without ACNs can share officers."""
    with transaction(con):
        sql = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='company_officers'").fetchone()
        if not sql or "PRIMARY KEY" not in sql[0]:
            return
        cols = ",".join(r[1] for r in con.execute("PRAGMA table_info(company_officers)"))
        new_sql = sql[0].replace("CREATE TABLE company_officers", "CREATE TABLE company_officers_new", 1)
        new_sql = re.sub(r",\s*PRIMARY KEY\s*\([^)]*\)", "", new_sql)
        con.execute(new_sql)
        con.execute(f"INSERT INTO company_officers_new({cols}) SELECT {cols} FROM company_officers")
        con.execute("DROP TABLE company_officers")
        con.execute("ALTER TABLE company_officers_new RENAME TO company_officers")


def _migrate_party_officials_unique(con: sqlite3.Connection) -> None:
    """Older DBs had UNIQUE(party_name, role, person_name, source), which collapsed a person's repeat terms
    into one seed row. Rebuild the table without it (ids kept, so name_matches.person_ref stays valid);
    schema.sql then adds the per-source unique indexes."""
    sql = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='party_officials'").fetchone()
    if not sql or "UNIQUE" not in sql[0]:
        return
    cols = [r[1] for r in con.execute("PRAGMA table_info(party_officials)")]
    new_sql = sql[0].replace("CREATE TABLE party_officials", "CREATE TABLE party_officials_new", 1)
    new_sql = re.sub(r",\s*UNIQUE\s*\([^)]*\)", "", new_sql)
    con.commit()  # PRAGMA foreign_keys is a no-op inside a transaction
    con.execute("PRAGMA foreign_keys=OFF")
    try:
        con.execute("BEGIN")
        con.execute(new_sql)
        con.execute(f"INSERT INTO party_officials_new({','.join(cols)}) SELECT {','.join(cols)} FROM party_officials")
        con.execute("DROP TABLE party_officials")
        con.execute("ALTER TABLE party_officials_new RENAME TO party_officials")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.execute("PRAGMA foreign_keys=ON")


def _init_fts(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS grants_fts USING fts5(
            ga_id UNINDEXED, recipient_name, purpose, program, agency, tokenize='porter unicode61');
        CREATE VIRTUAL TABLE IF NOT EXISTS contracts_fts USING fts5(
            cn_id UNINDEXED, suppliers, description, agency, tokenize='porter unicode61');
        """
    )


def rebuild_fts(con: sqlite3.Connection) -> None:
    con.executescript(
        """
        DELETE FROM grants_fts;
        INSERT INTO grants_fts(ga_id, recipient_name, purpose, program, agency)
          SELECT ga_id, recipient_name, purpose, program, agency FROM grant_awards;
        DELETE FROM contracts_fts;
        INSERT INTO contracts_fts(cn_id, suppliers, description, agency)
          SELECT c.cn_id, group_concat(s.name, ' | '), c.description, c.agency
          FROM contracts c LEFT JOIN contract_suppliers s USING (cn_id) GROUP BY c.cn_id;
        """
    )
    con.commit()


def upsert(con: sqlite3.Connection, table: str, row: Mapping[str, Any], key: Iterable[str]) -> None:
    """INSERT … ON CONFLICT(key) DO UPDATE for all non-key columns."""
    cols = list(row.keys())
    key = list(key)
    updates = [c for c in cols if c not in key]
    sql = (
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
        f"ON CONFLICT({','.join(key)}) DO "
        + (f"UPDATE SET {','.join(f'{c}=excluded.{c}' for c in updates)}" if updates else "NOTHING")
    )
    con.execute(sql, [row[c] for c in cols])


def insert_many(con: sqlite3.Connection, table: str, rows: list[Mapping[str, Any]], or_clause: str = "") -> None:
    if not rows:
        return
    cols = list(rows[0].keys())
    con.executemany(
        f"INSERT {or_clause} INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
        [[r.get(c) for c in cols] for r in rows],
    )


def get_state(con: sqlite3.Connection, source: str) -> str | None:
    r = con.execute("SELECT cursor FROM sync_state WHERE source=?", (source,)).fetchone()
    return r[0] if r else None


def set_state(con: sqlite3.Connection, source: str, cursor: str, notes: str | None = None) -> None:
    con.execute(
        "INSERT INTO sync_state(source,cursor,notes,updated_at) VALUES(?,?,?,datetime('now')) "
        "ON CONFLICT(source) DO UPDATE SET cursor=excluded.cursor, notes=excluded.notes, updated_at=excluded.updated_at",
        (source, cursor, notes),
    )
    con.commit()


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


@contextmanager
def transaction(con: sqlite3.Connection):
    try:
        con.execute("BEGIN")
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
