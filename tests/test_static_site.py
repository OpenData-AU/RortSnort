"""Static build: link rewriting for static hosts and Cloudflare Pages limits."""
from rortsnort import static_site as ss
from rortsnort.web.app import grant_where


def test_rewrite_links_without_api_drops_dynamic_queries():
    h = ss.rewrite_links('<a href="/grants?agency=X&page=2">a</a><a href="/grants/GA1">b</a><a href="/?parliament=47">c</a>'
                         '<a href="/grants?flag=marginal_seat">d</a><a href="?sort=date">e</a>')
    assert 'href="/grants/"' in h and 'href="/g/#GA1"' in h and 'href="/p/47/"' in h
    assert 'href="/unusual/marginal_seat/"' in h and 'href="?sort=date"' in h  # same-page links are left alone


def test_rewrite_links_with_api_keeps_queries_for_list_pages():
    h = ss.rewrite_links('<a href="/grants?agency=X&page=2">a</a><a href="/?agency=Y">b</a><a href="/?parliament=47">c</a>'
                         '<a href="/grants?flag=marginal_seat">d</a><a href="/roi?tier=medium">e</a>', api=True)
    assert 'href="/grants/?agency=X&page=2"' in h and 'href="/?agency=Y"' in h and 'href="/roi/?tier=medium"' in h
    assert 'href="/p/47/"' in h and 'href="/unusual/marginal_seat/"' in h  # pre-rendered pages still win


def test_shards_fit_cloudflare_file_limit():
    assert sum(10 ** d for d in ss.SHARD_DIGITS.values()) < ss.MAX_FILES - 5000  # headroom for pages, maps, electorates


def test_check_limits(tmp_path):
    (tmp_path / "a.json").write_text("{}")
    assert ss.check_limits(tmp_path) == {"files": 1, "over_file_limit": False, "files_over_25mib": []}


def test_grant_where_facts_columns():
    w, a = grant_where({"parliament": "47", "alignment": "government", "min_value": "1000"}, facts=True)
    assert "g.parliament_pid = ?" in w and "g.alignment = ?" in w and "g.total_value >= ?" in w and "am." not in w
    assert a == [47, "government", 1000.0]
    w, _ = grant_where({"alignment": "government"})
    assert "COALESCE(am.alignment,'unknown') = ?" in w


# ------------------------------------------------------------------ GrantConnect list → Show link
from pathlib import Path

from rortsnort.sources.grants_parse import ga_show_uuid, show_ga_id


def test_ga_show_uuid_ignores_last_viewed_link():
    """The list page links the previously viewed grant near an echo of the searched ID; pick the real result."""
    h = (Path(__file__).parent / "fixtures" / "ga_list_after_show.html").read_text()
    assert ga_show_uuid(h, "GA603581") == "78039204-71da-4f68-9e09-1e9f08aed164"
    assert ga_show_uuid(h, "GA603649") == "019e7d62-6f82-40a0-9be3-19991c12c45d"  # the last-viewed link, under its own ID
    assert ga_show_uuid(h, "GA999999") is None


def test_show_ga_id():
    assert show_ga_id("<dt>GA ID:</dt> <dd><span>GA603652</span></dd>") == "GA603652"


def test_parse_money_takes_first_amount():
    from rortsnort.sources.grants_parse import parse_money
    assert parse_money("$0.00 (GST inclusive where applicable) Original: $0.01") == 0.0
    assert parse_money("$1,234.50") == 1234.5 and parse_money("($12)") == -12.0 and parse_money("n/a") is None


def test_show_page_value_is_original_award():
    from rortsnort.sources.grants_parse import show_page_to_record
    html = ("<dl><dt>GA ID:</dt><dd>GA1</dd><dt>Value (AUD):</dt><dd>$0.00 (GST inclusive where applicable) Original: $0.01</dd></dl>")
    assert show_page_to_record(html)["value"] == 0.01
