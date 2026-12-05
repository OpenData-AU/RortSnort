"""Load cited officers and public endorsements from data/public/curated."""
from __future__ import annotations

import re
import sqlite3

from .. import curated, officer_flags
from ..db import SEED_DIR, transaction

SOURCE = "seed_csv"
COAL_AUSTRALIA = ("Coal Australia Limited", "76665557764")


def _digits(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


def _read(con: sqlite3.Connection, dataset: str):
    records, annotate = curated.loader_rows(dataset, SEED_DIR)
    if annotate:
        officer_flags.annotate(con, records)
    return records


def load_seed(con: sqlite3.Connection) -> int:
    return _load_officers(con, _read(con, "company_officers"))


def _load_officers(con: sqlite3.Connection, records) -> int:
    n = 0
    with transaction(con):
        con.execute("DELETE FROM company_officers WHERE source=?", (SOURCE,))
        for r in records:
            acn, abn = _digits(r.get("acn")), _digits(r.get("abn"))
            name = (r.get("person_name") or "").strip()
            company = (r.get("company") or "").strip()
            if not name or not (len(acn) == 9 or len(abn) == 11 or (company and r.get("source_url"))):
                continue
            con.execute(
                "INSERT OR REPLACE INTO company_officers(acn,person_name,role,appointed,ceased,source,abn,company,body,source_url,"
                "notes,former_mp,former_mp_detail,aec_donor,aec_donor_detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (acn if len(acn) == 9 else "", name, (r.get("role") or "").strip(), r.get("appointed") or "",
                 r.get("ceased") or None, SOURCE, abn if len(abn) == 11 else None, company, r.get("body"), r.get("source_url"),
                 r.get("notes") or None, r.get("former_mp") or None, r.get("former_mp_detail") or None,
                 r.get("aec_donor") or None, r.get("aec_donor_detail") or None))
            n += 1
    return n


def load_endorsements(con: sqlite3.Connection) -> int:
    return _load_endorsements(con, _read(con, "coal_australia_supporters"))


def _load_endorsements(con: sqlite3.Connection, rows) -> int:
    with transaction(con):
        con.execute("DELETE FROM endorsements WHERE source=?", (SOURCE,))
        con.executemany(
            "INSERT INTO endorsements(endorsed_org,endorsed_abn,person_name,title,affiliated_org,category,former_mp,former_mp_detail,"
            "aec_donor,aec_donor_detail,source_url,notes,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(*COAL_AUSTRALIA, r["person_name"].strip(), r.get("title_on_page"), r.get("company") or None, r.get("category"),
              r.get("former_mp") or None, r.get("former_mp_detail") or None, r.get("aec_donor") or None,
              r.get("aec_donor_detail") or None, r.get("source_url"), r.get("notes") or None, SOURCE)
             for r in rows if (r.get("person_name") or "").strip()])
    return len(rows)


def sync(con: sqlite3.Connection) -> dict:
    officers, annotate_officers = curated.loader_rows("company_officers", SEED_DIR)
    supporters, annotate_supporters = curated.loader_rows("coal_australia_supporters", SEED_DIR)
    officer_flags.annotate(con, (officers if annotate_officers else []) + (supporters if annotate_supporters else []))
    return {"company_officers": _load_officers(con, officers), "endorsements": _load_endorsements(con, supporters)}
