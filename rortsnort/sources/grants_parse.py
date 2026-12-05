"""Pure parsers for GrantConnect (grants.gov.au) exports and pages.

The export column names and page markup could not be inspected when this was written (site blocks
scripted HTTP), so columns are mapped by alias and pages are parsed as generic label/value pairs.
`rortsnort grants-inspect` prints the headers/labels actually seen so the alias lists can be tightened.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from typing import Iterable

from selectolax.lexbor import LexborHTMLParser as HTMLParser

# canonical field -> header aliases (compared after lowercasing and stripping non-alphanumerics)
ALIASES: dict[str, list[str]] = {
    "ga_id": ["gaid", "grantawardid", "id"],
    "parent_ga_id": ["parentgaid", "parentid"],
    "agency": ["agency", "agencyname", "grantor", "fundingagency"],
    # The GrantConnect export calls the program "Grant Activity"; Show pages may give both.
    "program": ["grantprogram", "program", "programme", "grantprogramme", "grantactivity"],
    "sub_program": ["grantactivity", "subprogram", "grantprogramactivity", "activity"],
    "one_off": ["oneoffadhoc", "oneoff", "adhoc"],
    "aggregate": ["aggregategrantaward"],
    "category": ["category", "grantcategory", "primarycategory"],
    "go_id": ["goid", "grantopportunityid", "opportunityid"],
    "selection_process": ["selectionprocess", "grantselectionprocess"],
    "purpose": ["purpose", "grantpurpose", "description", "grantdescription"],
    "approval_date": ["approvaldate", "decisiondate", "dateofapproval"],
    "publish_date": ["publishdate", "datepublished", "publisheddate"],
    "start_date": ["startdate", "grantterm start", "grantstartdate", "termstart"],
    "end_date": ["enddate", "grantenddate", "termend"],
    "value": ["valueaud", "value", "totalamount", "amount", "grantvalue", "totalvalue", "originalvalue"],
    "variation_value": ["variationvalueaud", "variationvalue", "variationamount"],
    "variation_reason": ["variationreason", "reasonforvariation"],
    "recipient_name": ["recipientname", "recipient", "granteename", "recipientlegalname"],
    "recipient_abn": ["recipientabn", "abn", "granteeabn"],
    "recipient_acn": ["recipientacn", "acn"],
    "recipient_suburb": ["recipientsuburb", "suburb", "recipientlocationsuburb", "town"],
    "recipient_postcode": ["recipientpostcode", "postcode", "recipientlocationpostcode"],
    "recipient_state": ["recipientstate", "recipientstateterritory", "state", "recipientlocationstate", "stateterritory"],
    "recipient_town": ["recipienttowncity", "recipienttown"],
    "delivery_postcode": ["deliverypostcode"],
    "delivery_state": ["deliverystateterritory", "deliverystate"],
    "delivery_country": ["deliverycountry"],
    "award_type": ["awardtype"],
    "pbs_program": ["pbsprogramname", "pbsprogram"],
    "go_title": ["grantopportunitytitle", "gotitle"],
    "recipient_country": ["recipientcountry", "country"],
    "recipient_location": ["recipientlocation", "recipientaddress", "location"],
    "activity_location": ["grantactivitylocations", "grantactivitylocation", "activitylocation", "locationofgrantactivity",
                          "deliverylocation", "grantfundinglocation"],
}


def key(s: str) -> str:
    s = re.sub(r"^\s*\d+\.\s*", "", s or "")  # Tableau exports number columns: '29. Recipient ABN'
    return re.sub(r"[^a-z0-9]", "", s.lower())


def build_header_map(headers: Iterable[str]) -> dict[str, str]:
    """Map canonical field -> actual header. Exact alias match first, then prefix match."""
    hs = {key(h): h for h in headers}
    out: dict[str, str] = {}
    # Pass 1: exact alias matches for every field (so specific columns are claimed first).
    for field, aliases in ALIASES.items():
        for a in map(key, aliases):
            if a in hs and hs[a] not in out.values():
                out[field] = hs[a]
                break
    # Pass 2: prefix matches (e.g. 'Value (AUD) inc GST') for fields still unmapped, long aliases only.
    for field, aliases in ALIASES.items():
        if field in out:
            continue
        for a in map(key, aliases):
            if len(a) < 8:
                continue
            hit = next((orig for k, orig in hs.items() if k.startswith(a) and orig not in out.values()), None)
            if hit:
                out[field] = hit
                break
    return out


_DATE_FORMATS = ["%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%y", "%d %b %Y", "%d %B %Y", "%Y-%m-%dT%H:%M:%S",
                 "%d/%m/%Y %I:%M:%S %p", "%d-%b-%Y %I:%M %p", "%d/%m/%Y %H:%M"]


def parse_date(v: str | None) -> str | None:
    v = (v or "").strip()
    if not v:
        return None
    v = re.sub(r"\s*\(.*\)$", "", v)  # '12-Mar-2024 (ACT Local Time)'
    for f in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(v, f).date().isoformat()
        except ValueError:
            continue
    m = re.search(r"(\d{1,2})[-/ ]([A-Za-z]{3,9}|\d{1,2})[-/ ](\d{4})", v)
    if m:
        return parse_date("-".join(m.groups()) if not m.group(2).isdigit() else "/".join(m.groups()))
    return None


def parse_money(v: str | None) -> float | None:
    v = (v or "").strip()
    if not v:
        return None
    m = re.search(r"\d[\d,]*(?:\.\d+)?|\.\d+", v)  # the first amount only ("$0.00 … Original: $0.01")
    if not m:
        return None
    neg = v[:m.start()].strip().endswith(("-", "(", "-$", "($"))
    x = float(m.group().replace(",", ""))
    return -x if neg else x


def norm_abn(v: str | None) -> str | None:
    d = re.sub(r"\D", "", v or "")
    return d if len(d) == 11 else None


_POSTCODE_RE = re.compile(r"\b(\d{4})\b")
_STATE_RE = re.compile(r"\b(NSW|VIC|QLD|WA|SA|TAS|ACT|NT)\b", re.I)


def split_location(text: str | None) -> dict:
    """'Bendigo, VIC, 3550' / 'BENDIGO VIC 3550' -> suburb/state/postcode."""
    t = (text or "").strip()
    if not t:
        return {}
    out = {}
    pc = _POSTCODE_RE.findall(t)
    if pc:
        out["postcode"] = pc[-1]
    st = _STATE_RE.findall(t)
    if st:
        out["state"] = st[-1].upper()
    sub = _POSTCODE_RE.sub(" ", _STATE_RE.sub(" ", t))
    sub = re.sub(r"\b(australia)\b", " ", sub, flags=re.I)
    sub = re.sub(r"[,;]+", ",", sub)
    parts = [p.strip() for p in sub.split(",") if p.strip()]
    if parts:
        out["suburb"] = parts[-1] if len(parts) == 1 else parts[-1]
    return out


def delivery_location(postcode: str | None, state: str | None, free_text: str | None = None) -> dict:
    """Structured grant delivery postcode/state, from dedicated fields or else a free-text location ('NSW 2148')."""
    loc = split_location(free_text) if free_text and not (postcode or state) else {}
    m = _POSTCODE_RE.search(postcode or loc.get("postcode") or "")
    st = _STATE_RE.search(state or loc.get("state") or "")
    return {"delivery_postcode": m.group(1) if m else None, "delivery_state": st.group(1).upper() if st else None}


def map_row(row: dict, hmap: dict[str, str]) -> dict:
    g = lambda f: (row.get(hmap[f]) or "").strip() if f in hmap else ""
    rec = {
        "ga_id": g("ga_id"), "parent_ga_id": g("parent_ga_id") or None,
        "agency": g("agency") or None, "program": g("program") or None, "sub_program": g("sub_program") or None,
        "category": g("category") or None, "go_id": g("go_id") or None, "selection_process": g("selection_process") or None,
        "purpose": g("purpose") or None,
        "approval_date": parse_date(g("approval_date")), "publish_date": parse_date(g("publish_date")),
        "start_date": parse_date(g("start_date")), "end_date": parse_date(g("end_date")),
        "value": parse_money(g("value")), "variation_value": parse_money(g("variation_value")),
        "variation_reason": g("variation_reason") or None,
        "recipient_name": g("recipient_name") or None, "recipient_abn": norm_abn(g("recipient_abn")),
        "recipient_suburb": g("recipient_suburb") or None, "recipient_postcode": g("recipient_postcode") or None,
        "recipient_state": (g("recipient_state") or "").upper() or None, "recipient_country": g("recipient_country") or None,
        "activity_location": g("activity_location") or None,
    }
    if not rec["recipient_suburb"] and g("recipient_town"):
        rec["recipient_suburb"] = g("recipient_town")
    if not rec["activity_location"] and (g("delivery_postcode") or g("delivery_state")):
        rec["activity_location"] = " ".join(x for x in [g("delivery_state"), g("delivery_postcode")] if x)
    rec.update(delivery_location(g("delivery_postcode"), g("delivery_state"), rec["activity_location"]))
    rec["delivery_country"] = g("delivery_country") or None
    # Columns or labels for the delivery location were present: what they say (blanks included) is the delivery
    # location, so a blank postcode must clear one carried over from elsewhere. See grants.upsert_award.
    rec["_delivery_given"] = any(f in hmap for f in ("delivery_postcode", "delivery_state", "delivery_country"))
    rec["go_title"] = g("go_title") or None
    if not rec["selection_process"] and g("one_off").lower() == "yes":
        rec["selection_process"] = "One-off/Ad hoc"
    if g("recipient_location") and not (rec["recipient_postcode"] or rec["recipient_suburb"]):
        loc = split_location(g("recipient_location"))
        rec["recipient_suburb"] = loc.get("suburb")
        rec["recipient_postcode"] = loc.get("postcode")
        rec["recipient_state"] = rec["recipient_state"] or loc.get("state")
    if rec["recipient_postcode"]:
        m = _POSTCODE_RE.search(rec["recipient_postcode"])
        rec["recipient_postcode"] = m.group(1) if m else None
    return rec


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date)):
        return v.isoformat()
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _map_rows(headers: list[str], rows) -> tuple[list[dict], dict[str, str]]:
    hmap = build_header_map(headers)
    if "ga_id" not in hmap:
        raise ValueError(f"No GA ID column in export headers: {headers}")
    recs = []
    for row in rows:
        rec = map_row(row, hmap)
        if not re.match(r"GA\d+", rec["ga_id"] or "", re.I):
            continue
        rec["_raw"] = row
        recs.append(rec)
    return recs, hmap


TRUNCATION_MARKER = "returned more than"


def iter_dashboard(path, batch: int = 5000):
    """Stream the GrantConnect Tableau 'Detailed Export' (UTF-16, tab-separated, ~1 GB).
    Yields (records, header_map) batches."""
    with open(path, encoding="utf-16", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        headers = [h.strip() for h in next(reader)]
        hmap = build_header_map(headers)
        if "ga_id" not in hmap:
            raise ValueError(f"No Grant Award ID column in {headers}")
        out = []
        for row in reader:
            d = dict(zip(headers, row))
            rec = map_row(d, hmap)
            if not re.match(r"GA\d+", rec["ga_id"] or "", re.I):
                continue
            rec["_raw"] = d
            out.append(rec)
            if len(out) >= batch:
                yield out, hmap
                out = []
        if out:
            yield out, hmap


def is_dashboard_export(path) -> bool:
    with open(path, "rb") as f:
        return f.read(2) in (b"\xff\xfe", b"\xfe\xff")


def read_export(data: bytes) -> tuple[list[dict], dict[str, str], list[str]]:
    """Parse a GrantConnect CSV export. Returns (records, header_map, headers)."""
    text = data.decode("utf-8-sig", errors="replace")
    # Exports start with a criteria block; the header is the first line starting with 'GA ID'.
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines[:60]) if re.match(r'\W*GA\s*ID\b', l, re.I)), 0)
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    headers = [h for h in (reader.fieldnames or []) if h]
    recs, hmap = _map_rows(headers, reader)
    return recs, hmap, headers


def read_sheet(path) -> tuple[list[str], list[dict], bool]:
    """Generic GrantConnect XLSX reader: skips the criteria block, returns (headers, rows, truncated)."""
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True)
    headers: list[str] = []
    truncated = False
    for row in it:
        first = _cell(row[0]) if row else ""
        if TRUNCATION_MARKER in first:
            truncated = True
        # the criteria block above the table also has a "GO ID | All" line: a real header has 3+ columns
        if re.match(r"G[AO]\s*ID$", first.strip(), re.I) and sum(1 for c in row if c not in (None, "")) >= 3:
            headers = [_cell(h).strip() for h in row]
            break
    keep = [i for i, h in enumerate(headers) if h]
    names = [headers[i] for i in keep]
    rows = [{names[j]: _cell(r[i]) if i < len(r) else "" for j, i in enumerate(keep)} for r in it]
    return names, rows, truncated


GO_ALIASES = {
    "go_id": ["goid"], "title": ["title", "gotitle"], "agency": ["agency"],
    "publish_date": ["publishdate", "opendate", "dateopened"], "close_date": ["closedatetime", "closedate"],
    "go_type": ["gotype", "opportunitytype", "primarycategory", "category"], "selection_process": ["selectionprocess"],
    "description": ["description"],
}


def map_go_rows(headers: list[str], rows: list[dict]) -> list[dict]:
    hs = {key(h): h for h in headers}
    col = {f: next((hs[key(a)] for a in al if key(a) in hs), None) for f, al in GO_ALIASES.items()}
    out = []
    for r in rows:
        g = lambda f: (r.get(col[f]) or "").strip() if col[f] else ""
        gid = g("go_id").upper()
        if not re.match(r"GO\d+", gid):
            continue
        out.append({"go_id": gid, "title": g("title") or None, "agency": g("agency") or None,
                    "publish_date": parse_date(g("publish_date")), "close_date": parse_date(g("close_date")),
                    "go_type": g("go_type") or None, "selection_process": g("selection_process") or None,
                    "description": g("description") or None, "_raw": r})
    return out


def read_xlsx(path) -> tuple[list[dict], dict[str, str], list[str], bool]:
    """Parse a GrantConnect XLSX export. Returns (records, header_map, headers, truncated).
    `truncated` is True when GrantConnect says the search exceeded its 50,000-row cap."""
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    it = ws.iter_rows(values_only=True)
    headers: list[str] = []
    truncated = False
    for row in it:
        first = _cell(row[0]) if row else ""
        if TRUNCATION_MARKER in first:
            truncated = True
        if re.match(r"GA\s*ID$", first.strip(), re.I):
            headers = [_cell(h).strip() for h in row]
            break
    if not headers:
        raise ValueError(f"{path}: no 'GA ID' header row found")
    keep = [i for i, h in enumerate(headers) if h]
    names = [headers[i] for i in keep]
    rows = ({names[j]: _cell(r[i]) if i < len(r) else "" for j, i in enumerate(keep)} for r in it)
    recs, hmap = _map_rows(names, rows)
    return recs, hmap, names, truncated


# ---------------------------------------------------------------- HTML pages

def label_values(html: str) -> dict[str, str]:
    """Extract label → value pairs from GrantConnect/AusTender-style detail pages.
    Handles <div class=list-desc><span>Label:</span><div class=list-desc-inner>Value</div></div>,
    <dl><dt>/<dd>, and two-cell table rows."""
    tree = HTMLParser(html)
    out: dict[str, str] = {}

    def put(label: str, value: str):
        label = re.sub(r"\s+", " ", label).strip().rstrip(":").strip()
        value = re.sub(r"[ \t\r\f\v]+", " ", value).strip()
        value = re.sub(r"\n\s*\n+", "\n", value)
        if label and value and label not in out and len(label) < 80:
            out[label] = value

    # GrantConnect repeats "Postcode:"/"State/Territory:" under both "Grant Recipient Location" and
    # "Grant Delivery Location"; labels in the delivery section are prefixed so neither is lost.
    section = ""
    for node in tree.css(".list-desc"):
        heading = node.css_first("h2, h3")
        if heading:
            section = heading.text(strip=True)
            continue
        kids = [c for c in node.iter() if c.tag not in ("-text", "-comment")]
        lab = next((c for c in kids if c.tag in ("span", "label") or "list-desc-label" in (c.attributes.get("class") or "")), None)
        val = node.css_first(".list-desc-inner") or next((c for c in kids if c is not lab and c.tag in ("div", "p")), None)
        if lab and val:
            prefix = "Delivery " if re.search(r"\bdelivery\b", section, re.I) else ""
            put(prefix + lab.text(), val.text(separator="\n"))
    for dl in tree.css("dl"):
        dts, dds = dl.css("dt"), dl.css("dd")
        for a, b in zip(dts, dds):
            put(a.text(), b.text(separator="\n"))
    for tr in tree.css("tr"):
        cells = tr.css("th, td")
        if len(cells) == 2:
            put(cells[0].text(), cells[1].text(separator="\n"))
    return out


def show_page_to_record(html: str) -> dict:
    """Map a /Ga/Show page's label/values onto canonical grant fields (+ keep everything in 'fields')."""
    lv = label_values(html)
    hmap = build_header_map(lv.keys())
    rec = map_row(lv, hmap)
    # "Value (AUD)" is the current total, e.g. "$0.00 (GST inclusive…) Original: $0.01" once varied. Grant rows
    # hold the original award (variations are summed separately), so use the original when it is shown.
    vk = next((k for k in lv if key(k) in ("valueaud", "value")), None)
    if vk:
        m = re.search(r"Original:?\s*(-?\$?\(?[\d,]*\.?\d+\)?)", lv[vk] or "", re.I)
        rec["value"] = parse_money(m.group(1)) if m else parse_money(lv[vk])
    rec["fields"] = lv
    rec["variations"] = _variations(html)
    return rec


def _variations(html: str) -> list[dict]:
    """Amendment/variation history table, if present (columns vary; returned as dicts)."""
    tree = HTMLParser(html)
    out = []
    for table in tree.css("table"):
        heads = [h.text(strip=True) for h in table.css("thead th")]
        if not heads or not any(re.search(r"variation|amend|GA ID", h, re.I) for h in heads):
            continue
        for tr in table.css("tbody tr"):
            cells = [c.text(strip=True) for c in tr.css("td")]
            if len(cells) == len(heads):
                out.append(dict(zip(heads, cells)))
    return out


_SHOW_LINK = re.compile(r"/(Ga|Go)/Show/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I)


def list_result_links(html: str) -> list[tuple[str, str]]:
    """[(kind 'Ga'|'Go', uuid)] in page order from a ListResult search page."""
    seen, out = set(), []
    for m in _SHOW_LINK.finditer(html):
        k = (m.group(1).title(), m.group(2).lower())
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def ga_show_uuid(list_html: str, ga_id: str) -> str | None:
    """The Show-page UUID for exactly `ga_id` in a ListResult page: the Show link immediately before that ID's
    result heading. The page also echoes the ID elsewhere and links the last grant viewed, so taking the first link
    (or any link near some mention of the ID) can pick up a different grant."""
    for m in re.finditer(rf"\b{re.escape(ga_id)}\b(?!-V)", list_html, re.I):
        links = [l for l in _SHOW_LINK.finditer(list_html, max(0, m.start() - 300), m.start()) if l.group(1).title() == "Ga"]
        if links:
            return links[-1].group(2).lower()
    return None


def show_ga_id(show_html: str) -> str | None:
    """The 'GA ID:' printed on a Show page."""
    m = re.search(r"GA ID:?\s*(?:<[^>]*>\s*)*(GA\d+(?:-V\d+)?)", show_html, re.I)
    return m.group(1).upper() if m else None


def go_page_to_record(html: str) -> dict:
    lv = label_values(html)
    g = lambda *names: next((lv[k] for k in lv if key(k) in {key(n) for n in names}), None)
    return {
        "go_id": g("GO ID"), "title": g("Title", "Grant Opportunity Title", "Opportunity Title"),
        "agency": g("Agency"), "go_type": g("GO Type", "Opportunity Type", "Grant Opportunity Type"),
        "selection_process": g("Selection Process"),
        "publish_date": parse_date(g("Publish Date")), "close_date": parse_date(g("Close Date & Time", "Close Date", "Close Date and Time")),
        "description": g("Description", "Opportunity Description", "Purpose"),
        "fields": lv,
    }
