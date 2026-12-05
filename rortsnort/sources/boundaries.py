"""Federal electoral boundaries (ABS ASGS Commonwealth Electoral Divisions, which mirror AEC boundaries)
and ABS suburb (SAL) / postcode (POA) polygons, plus precomputed place→electorate area shares.

Boundary sets apply from the general election at which they were first used (redistributions only take
effect at the next general election).
"""
from __future__ import annotations

import logging
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path

import shapely
import shapely.ops
from shapely import STRtree, wkb
from shapely.geometry.base import BaseGeometry

from ..db import RAW_DIR, transaction
from .http import Client

log = logging.getLogger(__name__)

_ABS3 = ("https://www.abs.gov.au/statistics/standards/australian-statistical-geography-standard-asgs/"
         "edition-3-july-2021-june-2026/access-and-downloads/digital-boundary-files/")

# set_id, url, first election used. effective_to is derived from the next set.
BOUNDARY_SETS = [
    ("ced_2016", "https://www.abs.gov.au/ausstats/subscriber.nsf/log?openagent&1270055003_ced_2016_aust_shape.zip"
                 "&1270.0.55.003&Data%20Cubes&447BE1AE2E3E7A3ACA25802C00144C3C&0&July%202016&13.09.2016&Previous", "2016-07-02"),
    ("ced_2018", "https://www.abs.gov.au/AUSSTATS/subscriber.nsf/log?openagent&1270055003_ced_2018_aust_shp.zip"
                 "&1270.0.55.003&Data%20Cubes&BF4D23C712D492CFCA2582F600180556&0&July%202018&28.08.2018&Latest", "2019-05-18"),
    ("ced_2021", _ABS3 + "CED_2021_AUST_GDA2020_SHP.zip", "2022-05-21"),
    ("ced_2025", _ABS3 + "CED_2025_AUST_GDA2020.zip", "2025-05-03"),
]
SAL_URL = _ABS3 + "SAL_2021_AUST_GDA2020_SHP.zip"
POA_URL = _ABS3 + "POA_2021_AUST_GDA2020_SHP.zip"

STATE_CODES = {"new south wales": "NSW", "victoria": "VIC", "queensland": "QLD", "south australia": "SA",
               "western australia": "WA", "tasmania": "TAS", "northern territory": "NT",
               "australian capital territory": "ACT", "other territories": "OT"}
NON_ELECTORATES = re.compile(r"no usual address|migratory|offshore|shipping|outside australia", re.I)


def _download(client: Client, url: str, name: str) -> Path:
    dest = RAW_DIR / "boundaries" / name
    if not dest.exists():
        log.info("downloading %s", url)
        client.download(url, dest)
        if not zipfile.is_zipfile(dest):
            dest.unlink()
            raise RuntimeError(f"{url} did not return a zip file (the ABS may have moved it)")
    return dest


def _read_layer(zip_path: Path):
    """Read the first .shp/.gpkg in a zip into (records: list[dict], geoms: list[BaseGeometry]) in lon/lat."""
    import pyogrio
    tmp = Path(tempfile.mkdtemp(prefix="rs_bnd_"))
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)
    src = next((p for p in tmp.rglob("*") if p.suffix.lower() in (".shp", ".gpkg")), None)
    if src is None:
        raise RuntimeError(f"No .shp/.gpkg in {zip_path}")
    info = pyogrio.read_info(src)
    crs = info.get("crs") or ""
    _, _, geometry, field_data = pyogrio.raw.read(src, encoding="utf-8")
    names = list(info["fields"])
    geoms = shapely.from_wkb(geometry)
    if crs and not re.search(r"(4283|7844|4326)", crs):
        from pyproj import Transformer
        tr = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        geoms = [shapely.ops.transform(tr.transform, g) if g is not None else None for g in geoms]
    recs = [{n: field_data[i][j] for i, n in enumerate(names)} for j in range(len(geoms))]
    return recs, list(geoms)


def _col(rec: dict, *patterns: str):
    for p in patterns:
        for k, v in rec.items():
            if re.fullmatch(p, k, re.I):
                return v
    return None


def _state(v) -> str:
    return STATE_CODES.get(str(v or "").strip().lower(), str(v or "").strip().upper()[:3])


def norm_place(name: str) -> str:
    """'Bendigo (Vic.)' -> 'BENDIGO'; 'St Kilda East' stays."""
    n = re.sub(r"\s*\(.*?\)\s*", " ", str(name or ""))
    n = re.sub(r"\bmount\b", "MT", n, flags=re.I)
    n = re.sub(r"\bsaint\b", "ST", n, flags=re.I)
    return re.sub(r"[^A-Z0-9 ]", "", n.upper()).strip()


def sync(con: sqlite3.Connection, client: Client | None = None, simplify: float = 0.0005) -> dict:
    client = client or Client()
    stats = {}
    # Download everything before taking the write lock (some ABS downloads are slow). A set that cannot be
    # downloaded is skipped; dates it would have covered fall back to the nearest set at reduced confidence.
    zips = {}
    for set_id, url, _ in BOUNDARY_SETS:
        try:
            zips[set_id] = _download(client, url, f"{set_id}.zip")
        except Exception as e:  # noqa: BLE001
            log.warning("boundary set %s unavailable (%s); skipping", set_id, e)
    sets = [s for s in BOUNDARY_SETS if s[0] in zips]
    place_zips = {kind: _download(client, url, fname) for kind, url, fname in
                  (("suburb", SAL_URL, "sal_2021.zip"), ("postcode", POA_URL, "poa_2021.zip"))}
    with transaction(con):
        con.execute("DELETE FROM electorate_boundaries")
        con.execute("DELETE FROM electorate_boundary_sets")
        for i, (set_id, url, eff) in enumerate(sets):
            recs, geoms = _read_layer(zips[set_id])
            nxt = sets[i + 1][2] if i + 1 < len(sets) else None
            con.execute("INSERT INTO electorate_boundary_sets(set_id,source_url,effective_from,effective_to) VALUES(?,?,?,?)",
                        (set_id, url, eff, nxt))
            n = 0
            for r, g in zip(recs, geoms):
                name = _col(r, r"CED_NAME\d*", r"CED_NAME", r"Elect_div", r"DivisionNm", r"NAME")
                if g is None or not name or NON_ELECTORATES.search(str(name)):
                    continue
                g = g.simplify(simplify, preserve_topology=True) if simplify else g
                minx, miny, maxx, maxy = g.bounds
                con.execute("INSERT OR REPLACE INTO electorate_boundaries(set_id,electorate,state,geom_wkb,minx,miny,maxx,maxy) VALUES(?,?,?,?,?,?,?,?)",
                            (set_id, str(name).strip(), _state(_col(r, r"STE_NAME\d*", r"STATE_NAME\d*", r"State")),
                             wkb.dumps(g), minx, miny, maxx, maxy))
                n += 1
            stats[set_id] = n
            log.info("boundary set %s: %d electorates", set_id, n)

        con.execute("DELETE FROM places")
        for kind in ("suburb", "postcode"):
            recs, geoms = _read_layer(place_zips[kind])
            n = 0
            for r, g in zip(recs, geoms):
                if g is None or g.is_empty:
                    continue
                if kind == "suburb":
                    name = norm_place(_col(r, r"SAL_NAME\d*"))
                    state = _state(_col(r, r"STE_NAME\d*"))
                else:
                    name = str(_col(r, r"POA_CODE\d*") or "").strip()
                    state = ""
                if not name:
                    continue
                g = g.simplify(simplify, preserve_topology=True) if simplify else g
                pt = g.representative_point()
                con.execute("INSERT OR REPLACE INTO places(kind,name,state,lon,lat,geom_wkb) VALUES(?,?,?,?,?,?)",
                            (kind, name, state, pt.x, pt.y, wkb.dumps(g)))
                n += 1
            stats[kind] = n
    stats["shares"] = compute_place_shares(con)
    return stats


def load_set(con: sqlite3.Connection, set_id: str) -> tuple[list[str], list[str], list[BaseGeometry], STRtree]:
    rows = con.execute("SELECT electorate, state, geom_wkb FROM electorate_boundaries WHERE set_id=?", (set_id,)).fetchall()
    names = [r[0] for r in rows]
    states = [r[1] for r in rows]
    geoms = [wkb.loads(r[2]) for r in rows]
    return names, states, geoms, STRtree(geoms)


def compute_place_shares(con: sqlite3.Connection) -> int:
    """For every suburb/postcode polygon and boundary set, the fraction of its area in each electorate."""
    places = con.execute("SELECT kind, name, state, geom_wkb FROM places WHERE geom_wkb IS NOT NULL").fetchall()
    n = 0
    with transaction(con):
        con.execute("DELETE FROM place_electorates")
        for (set_id,) in con.execute("SELECT set_id FROM electorate_boundary_sets").fetchall():
            names, _, geoms, tree = load_set(con, set_id)
            batch = []
            for kind, pname, pstate, gw in places:
                g = wkb.loads(gw)
                area = g.area or 1e-12
                for idx in tree.query(g, predicate="intersects"):
                    inter = g.intersection(geoms[idx]).area / area
                    if inter >= 0.005:
                        batch.append((set_id, kind, pname, pstate or "", names[idx], round(inter, 4)))
            con.executemany("INSERT OR REPLACE INTO place_electorates(set_id,kind,name,state,electorate,share) VALUES(?,?,?,?,?,?)", batch)
            n += len(batch)
            log.info("place shares %s: %d", set_id, len(batch))
    return n
