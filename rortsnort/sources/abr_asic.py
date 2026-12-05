"""ABN bulk extract (data.gov.au, XML) and ASIC company dataset (data.gov.au, TSV) loaders, plus the
ABN Lookup web service for per-ABN history (requires a free GUID: https://abr.business.gov.au/Tools/WebServices).

By default only ABNs/ACNs referenced by grants or contracts are kept (full ABR is ~20M records).
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import logging
import os
import re
import sqlite3
import zipfile
from pathlib import Path

from lxml import etree

from ..db import RAW_DIR, transaction
from .http import Client

log = logging.getLogger(__name__)

CKAN = "https://data.gov.au/data/api/3/action/package_show?id="


def _ymd(v: str | None) -> str | None:
    if not v or v in ("19000101", "00000000"):
        return None
    try:
        return dt.datetime.strptime(v[:8], "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def _dmy(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    try:
        return dt.datetime.strptime(v, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def resource_urls(client: Client, package: str, pattern: str) -> list[str]:
    res = client.get(CKAN + package).json()["result"]["resources"]
    return [r["url"] for r in res if re.search(pattern, r["url"], re.I)]


def wanted_abns(con: sqlite3.Connection) -> set[str]:
    rows = con.execute(
        "SELECT recipient_abn FROM grant_awards WHERE recipient_abn IS NOT NULL "
        "UNION SELECT abn FROM contract_suppliers WHERE abn IS NOT NULL").fetchall()
    return {r[0] for r in rows if r[0] and len(r[0]) == 11}


# ---------------------------------------------------------------- ABN bulk extract

def parse_abr_record(el) -> tuple[dict, list[tuple[str, str]]]:
    abn_el = el.find("ABN")
    et = el.find("EntityType")
    rec = {
        "abn": abn_el.text.strip(),
        "status": abn_el.get("status"),
        "status_from": _ymd(abn_el.get("ABNStatusFromDate")),
        "entity_type_code": et.findtext("EntityTypeInd") if et is not None else None,
        "entity_type": et.findtext("EntityTypeText") if et is not None else None,
        "name": None, "given_names": None, "surname": None, "state": None, "postcode": None,
        "acn": None, "gst_from": None, "dgr_from": None, "source": "bulk",
        "updated_at": _ymd(el.get("recordLastUpdatedDate")),
    }
    ent = el.find("MainEntity")
    if ent is None:
        ent = el.find("LegalEntity")
    if ent is not None:
        nin = ent.find("NonIndividualName")
        if nin is not None:
            rec["name"] = (nin.findtext("NonIndividualNameText") or "").strip()
        ind = ent.find("IndividualName")
        if ind is not None:
            given = [g.text.strip() for g in ind.findall("GivenName") if g.text]
            fam = (ind.findtext("FamilyName") or "").strip()
            rec["given_names"] = " ".join(given) or None
            rec["surname"] = fam or None
            rec["name"] = " ".join(given + [fam]).strip()
        addr = ent.find("BusinessAddress/AddressDetails")
        if addr is not None:
            rec["state"] = addr.findtext("State")
            rec["postcode"] = addr.findtext("Postcode")
    asic = el.find("ASICNumber")
    if asic is not None and asic.text and asic.text.strip().strip("0"):
        rec["acn"] = asic.text.strip().zfill(9)
    gst = el.find("GST")
    if gst is not None and gst.get("status") == "ACT":
        rec["gst_from"] = _ymd(gst.get("GSTStatusFromDate"))
    dgr = el.find("DGR")
    if dgr is not None:
        rec["dgr_from"] = _ymd(dgr.get("DGRStatusFromDate"))
    names = []
    for other in el.findall("OtherEntity/NonIndividualName"):
        t = (other.findtext("NonIndividualNameText") or "").strip()
        if t:
            names.append((other.get("type") or "OTN", t))
    return rec, names


def load_abr_xml(con: sqlite3.Connection, stream, keep: set[str] | None) -> int:
    n = 0
    cols = None
    for _, el in etree.iterparse(stream, events=("end",), tag="ABR", huge_tree=True):
        abn = el.findtext("ABN")
        if abn and (keep is None or abn.strip() in keep):
            rec, names = parse_abr_record(el)
            cols = cols or list(rec)
            con.execute(
                f"INSERT INTO abr_entities({','.join(cols)}) VALUES({','.join('?'*len(cols))}) ON CONFLICT(abn) DO UPDATE SET "
                + ",".join(f"{c}=excluded.{c}" for c in cols if c != "abn"), [rec[c] for c in cols])
            con.execute("DELETE FROM abr_names WHERE abn=? AND name_type<>'MN_HIST'", (rec["abn"],))
            con.executemany("INSERT OR IGNORE INTO abr_names(abn,name_type,name) VALUES(?,?,?)",
                            [(rec["abn"], t, nm) for t, nm in names])
            n += 1
        el.clear()
        while el.getprevious() is not None:
            del el.getparent()[0]
    return n


def sync_abr_bulk(con: sqlite3.Connection, load_all: bool = False, client: Client | None = None,
                  zips: list[Path] | None = None) -> int:
    client = client or Client()
    if zips is None:
        zips = []
        for url in resource_urls(client, "abn-bulk-extract", r"public_split_.*\.zip$"):
            dest = RAW_DIR / "abr" / Path(url).name
            if not dest.exists() or dt.datetime.fromtimestamp(dest.stat().st_mtime) < dt.datetime.now() - dt.timedelta(days=6):
                log.info("ABR: downloading %s (~500 MB)", url)
                client.download(url, dest)
                log.info("ABR: downloaded %s (%d MB)", dest.name, dest.stat().st_size >> 20)
            zips.append(dest)
    keep = None if load_all else wanted_abns(con)
    log.info("ABR: loading %s ABNs", "all" if keep is None else len(keep))
    total = 0
    for zp in zips:
        with zipfile.ZipFile(zp) as z:
            for name in z.namelist():
                if not name.lower().endswith(".xml"):
                    continue
                with transaction(con), z.open(name) as f:
                    total += load_abr_xml(con, f, keep)
                log.info("ABR %s: %d matched so far", name, total)
    return total


# ---------------------------------------------------------------- ASIC companies

def load_asic_tsv(con: sqlite3.Connection, stream, keep_abns: set[str] | None, keep_acns: set[str] | None) -> int:
    reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", errors="replace", newline=""), delimiter="\t")
    by_acn: dict[str, dict] = {}
    for i, r in enumerate(reader, 1):
        if i % 500000 == 0:
            log.info("ASIC: scanned %d rows, %d companies kept", i, len(by_acn))
        acn = (r.get("ACN") or "").strip()
        abn = (r.get("ABN") or "").strip() or None
        if not acn:
            continue
        if keep_abns is not None and not (abn in keep_abns or acn in (keep_acns or set())):
            continue
        name = (r.get("Company Name") or "").strip()
        c = by_acn.setdefault(acn, {"acn": acn, "abn": abn, "name": None, "company_type": r.get("Type"),
                                    "company_class": r.get("Class"), "sub_class": r.get("Sub Class"),
                                    "status": r.get("Status"), "registered": _dmy(r.get("Date of Registration")),
                                    "deregistered": _dmy(r.get("Date of Deregistration")),
                                    "state_of_reg": r.get("Previous State of Registration") or None, "_prev": []})
        c["abn"] = c["abn"] or abn
        if (r.get("Current Name Indicator") or "").strip().upper() == "Y":
            c["name"] = name
        else:
            c["_prev"].append({"name": name, "until": _dmy(r.get("Current Name Start Date"))})
            cur = (r.get("Current Name") or "").strip()
            if cur and not c["name"]:
                c["name"] = cur
    with transaction(con):
        for c in by_acn.values():
            prev = c.pop("_prev")
            c["previous_names"] = json.dumps(prev) if prev else None
            cols = list(c)
            con.execute(
                f"INSERT INTO asic_companies({','.join(cols)}) VALUES({','.join('?'*len(cols))}) ON CONFLICT(acn) DO UPDATE SET "
                + ",".join(f"{k}=excluded.{k}" for k in cols if k != "acn"), [c[k] for k in cols])
    return len(by_acn)


def sync_asic(con: sqlite3.Connection, load_all: bool = False, client: Client | None = None, path: Path | None = None) -> int:
    client = client or Client()
    if path is None:
        urls = resource_urls(client, "asic-companies", r"company_\d+\.zip$")
        url = sorted(urls)[-1]
        path = RAW_DIR / "asic" / Path(url).name
        if not path.exists():
            log.info("downloading %s", url)
            client.download(url, path)
    keep_abns = None if load_all else wanted_abns(con)
    keep_acns = None if load_all else {r[0] for r in con.execute("SELECT acn FROM abr_entities WHERE acn IS NOT NULL")}
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith((".csv", ".txt", ".tsv")))
        with z.open(name) as f:
            n = load_asic_tsv(con, f, keep_abns, keep_acns)
            log.info("ASIC: %d companies loaded", n)
            return n


# ---------------------------------------------------------------- ABN Lookup web service (history)

ABN_LOOKUP = "https://abr.business.gov.au/abrxmlsearch/AbrXmlSearch.asmx/SearchByABNv202001"


def sync_abn_history(con: sqlite3.Connection, guid: str | None = None, limit: int | None = None,
                     client: Client | None = None) -> int:
    guid = guid or os.environ.get("ABR_GUID")
    if not guid:
        log.warning("ABR_GUID not set; skipping ABN Lookup history (register free at abr.business.gov.au/Tools/WebServices)")
        return 0
    client = client or Client(min_interval=0.3)
    todo = [r[0] for r in con.execute(
        "SELECT DISTINCT a.abn FROM (SELECT recipient_abn abn FROM grant_awards UNION SELECT abn FROM contract_suppliers) a "
        "WHERE a.abn IS NOT NULL AND length(a.abn)=11 AND a.abn NOT IN (SELECT DISTINCT abn FROM abr_history)")]
    if limit:
        todo = todo[:limit]
    ns = {"a": "http://abr.business.gov.au/ABRXMLSearch/"}
    n = 0
    for abn in todo:
        r = client.get(ABN_LOOKUP, params={"searchString": abn, "includeHistoricalDetails": "Y", "authenticationGuid": guid})
        root = etree.fromstring(r.content)
        be = root.find(".//a:businessEntity202001", ns)
        if be is None:
            continue
        rows = []
        for tag, kind, val in [("mainName", "name", "a:organisationName"), ("mainTradingName", "trading_name", "a:organisationName"),
                               ("businessName", "business_name", "a:organisationName"), ("legalName", "name", None),
                               ("entityStatus", "status", "a:entityStatusCode"),
                               ("mainBusinessPhysicalAddress", "address", None)]:
            for e in be.findall(f"a:{tag}", ns):
                if val:
                    v = e.findtext(val, namespaces=ns)
                elif tag == "legalName":
                    v = " ".join(filter(None, [e.findtext("a:givenName", namespaces=ns), e.findtext("a:otherGivenName", namespaces=ns),
                                               e.findtext("a:familyName", namespaces=ns)]))
                else:
                    v = " ".join(filter(None, [e.findtext("a:stateCode", namespaces=ns), e.findtext("a:postcode", namespaces=ns)]))
                if v:
                    rows.append((abn, kind, v.strip(), _iso(e.findtext("a:effectiveFrom", namespaces=ns)),
                                 _iso(e.findtext("a:effectiveTo", namespaces=ns))))
        with transaction(con):
            con.executemany("INSERT OR IGNORE INTO abr_history(abn,kind,value,from_date,to_date) VALUES(?,?,?,?,?)", rows)
            for _, kind, v, *_ in rows:
                if kind in ("name", "trading_name", "business_name"):
                    con.execute("INSERT OR IGNORE INTO abr_names(abn,name_type,name) VALUES(?,?,?)", (abn, "MN_HIST" if kind == "name" else "BN", v))
        n += 1
    return n


def _iso(v):
    if not v or v.startswith("0001"):
        return None
    return v[:10]
