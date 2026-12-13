"""Phase 6: the dashboard and the "Ask the data" bundle use only published aggregates."""

import csv
import json
import re

import pytest

from src import build_dashboard as bd


@pytest.fixture(scope="module")
def tables():
    return bd.load_tables()


def _page_data(html):
    match = re.search(r'<script id="dashboard-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(match.group(1))


def test_every_published_table_is_loaded_except_aov(tables):
    on_disk = {p.stem for p in bd.TABLES_DIR.glob("*.csv")}
    assert set(tables) == on_disk - bd.EXCLUDED
    assert "oct_price_definition_check" not in tables


def test_blank_cells_stay_missing_not_zero(tables):
    pool = tables["oct_pool_comparison"]
    mid_col = pool["columns"].index("median_gmv_per_follower_Mid")
    pool_row = next(r for r in pool["rows"] if r[0].startswith("October-list pool, audio share >= 0.5"))
    assert pool_row[mid_col] is None


def test_page_embeds_the_tables_unchanged(tables):
    html = bd.build_page(tables)
    data = _page_data(html)
    assert set(data["tables"]) == set(tables)
    q1 = data["tables"]["q1_concentration"]
    with open(bd.TABLES_DIR / "q1_concentration.csv", newline="") as f:
        rows = list(csv.reader(f))
    assert q1["columns"] == rows[0]
    assert [str(v) for v in q1["rows"][1]] == rows[2]


def test_page_data_cannot_break_out_of_its_script_tag(tables):
    fake = {"x": {"note": "</script><script>alert(1)</script>", "columns": ["a"], "rows": [["<b>&"]], "csv": ""}}
    html = bd.build_page({**tables, **fake})
    data_block = html.split('<script id="dashboard-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "<" not in data_block and ">" not in data_block
    assert _page_data(html)["tables"]["x"]["note"] == fake["x"]["note"]


def test_worker_url_is_inserted_and_off_by_default(tables):
    assert 'var WORKER_URL = "";' in bd.build_page(tables)
    assert 'var WORKER_URL = "https://a.example/";' in bd.build_page(tables, 'https://a.example/"')


def test_worker_bundle_lists_every_table_except_page_only(tables):
    js = bd.build_worker_tables(tables)
    names = json.loads(re.search(r"export const TABLE_NAMES = (\[.*?\]);", js).group(1))
    assert names == [n for n in tables if n not in bd.PAGE_ONLY]
    text = json.loads(re.search(r"export const TABLES_TEXT = (\".*\");", js).group(1))
    for name in names:
        assert f"## {name}\n" in text
    for name in bd.PAGE_ONLY:
        assert f"## {name}\n" not in text


def test_concentration_curve_has_no_amounts(tables):
    for name in ("q1_concentration_curve", "oct_q1_concentration_curve"):
        curve = tables[name]
        assert curve["columns"] == ["rank", "creator_share", "cum_gmv_share"]
        assert len(curve["rows"]) == 70
        shares = [r[2] for r in curve["rows"]]
        assert shares == sorted(shares) and abs(shares[-1] - 1) < 1e-9
    q1 = {r[0]: r[3] for r in tables["q1_concentration"]["rows"]}
    curve = tables["q1_concentration_curve"]["rows"]
    assert curve[13][2] == q1[20]  # top 14 of 70 creators = the published top-20% share


def test_no_creator_handle_reaches_the_page_or_worker(tables):
    raw = bd.ROOT / "data" / "raw" / "creators.csv"
    if not raw.exists():
        pytest.skip("raw data not present (it is never published)")
    with open(raw, newline="") as f:
        handles = {r["creator_handle"].strip().lower() for r in csv.DictReader(f) if r.get("creator_handle")}
    outputs = (bd.build_page(tables) + bd.build_worker_tables(tables)).lower()
    leaked = sorted(h for h in handles if len(h) >= 4 and h in outputs)
    assert leaked == []


def test_headline_numbers_are_in_the_html_without_javascript(tables):
    html = bd.build_page(tables)
    assert "{{" not in html and "}}" not in html.split("<script", 1)[0]
    static = html.split('<script id="dashboard-data"', 1)[0]
    q1 = next(r for r in tables["q1_concentration"]["rows"] if r[0] == 20)
    share = bd.fmt_pct(q1[3])
    assert f"The top 20% of creators earned {share} of GMV." in static
    assert f'<div class="value" id="kpi-hero">{share}</div>' in static
    assert "If I were the Creator Manager" in static


def test_number_formats_match_the_page_script():
    assert bd.fmt_pct(0.75) == "75%" and bd.fmt_pct(0.033) == "3.3%" and bd.fmt_pct(0) == "0%"
    assert bd.fmt_usd(115.115) == "$115" and bd.fmt_usd(1.6259) == "$1.63" and bd.fmt_usd(0.0209) == "$0.021"
    assert bd.fmt_usd(4247.5) == "$4,248" and bd.fmt_usd(0.2) == "$0.20"
    assert bd.fmt_rho(-0.04) == "\u22120.04" and bd.fmt_rho(0.4) == "0.40"
    assert bd.fmt_ratio(77.86) == "77.9\u00d7" and bd.fmt_ratio(9.57) == "9.57\u00d7"
