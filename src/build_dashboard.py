"""Build the Phase 6 dashboard and the "Ask the data" table bundle.

Reads only the public aggregate tables in reports/summary_tables/ and writes:

* docs/index.html            - the static dashboard (GitHub Pages), with the
                               tables embedded as JSON
* worker/src/tables.js       - the same tables as CSV text, for the
                               Cloudflare Worker's system prompt

Nothing here reads data/raw/ or data/processed/, so no creator-level data or
creator handle can reach the page or the Worker.

Usage:
    python -m src.build_dashboard [--worker-url https://....workers.dev]

Without --worker-url, the URL in worker/public_url.txt is used if that file
exists; otherwise "Ask the data" is shown as not connected.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES_DIR = ROOT / "reports" / "summary_tables"
TEMPLATE = ROOT / "src" / "dashboard_template.html"
PAGE_OUT = ROOT / "docs" / "index.html"
WORKER_TABLES_OUT = ROOT / "worker" / "src" / "tables.js"
# The deployed Worker URL (one line), saved so every rebuild keeps "Ask the data" on.
WORKER_URL_FILE = ROOT / "worker" / "public_url.txt"

DATA_MARKER = "/*__DASHBOARD_DATA__*/null"
WORKER_URL_MARKER = "__WORKER_URL__"

# Tables left out on purpose. GMV / units (average order value) is not used in
# the report because FastMoss unit counts do not always match GMV (Brett's
# decision, 2026-12-09), so the dashboard and "Ask the data" leave it out too.
EXCLUDED = {"oct_price_definition_check"}

# On the page (they draw the concentration curve) but not sent to the Worker:
# q1_concentration already gives Ask the data the 10/20/50% points with CIs, and
# 70-row curves would only lengthen its system prompt.
PAGE_ONLY = {"q1_concentration_curve", "oct_q1_concentration_curve"}

# One line per table: what it holds. Used by the dashboard's table list and by
# the Worker's system prompt, so every published table needs a note.
TABLE_NOTES = {
    "sample_overview": "Number of creators per follower tier; Macro (2 creators) is not in tier comparisons.",
    "q1_concentration": "Q1. Share of total 28-day GMV earned by the top 10/20/50% of creators ranked by GMV, with 90% bootstrap CI, and how many of them are also top creators by followers. All 70 main-tier creators.",
    "q1_concentration_curve": "Q1. Cumulative share of 28-day GMV by creator rank (largest first) for the 70 main-tier creators: rank, share of creators, cumulative share of GMV. No GMV amounts.",
    "q2_efficiency_by_tier": "Q2. Median, quartiles and 90% CI by tier for GPM (GMV per 1,000 video views, USD) and 28-day GMV per follower (USD).",
    "q2_tier_ratios": "Q2. Ratio of tier medians (e.g. Nano / Micro) for GPM and GMV per follower, with 90% CI and whether the interval excludes 1.",
    "q3_live_share_by_tier": "Q3. LIVE share of GMV by tier: pooled share, share without the top LIVE seller, median creator share, counts of video-led / mixed / LIVE-led creators, 90% CI of the pooled share.",
    "q4_posting_spearman": "Q4. Spearman correlation of videos posted in the window with total GMV and with GMV per posted video, for all tiers and each tier, with 90% CI.",
    "q5_gmv_by_price_band": "Q5. Median 28-day GMV (USD) by the creator's average product price band, with quartiles and 90% CI.",
    "q5_spearman": "Q5. Spearman correlation of average product price and average commission rate with GMV and GMV per follower, with 90% CI.",
    "q7_content_type": "Q7. Hand-labeled top-selling audio videos by content type: number of videos and creators, median GMV per 1,000 views and median video GMV with quartiles and 90% CI; also medians using high-confidence labels only.",
    "q7_ratio_vs_unboxing": "Q7. Ratio of each content type's median GMV per 1,000 views to unboxing/review, with 90% CI.",
    "q7_type_by_tier": "Q7. Number of labeled videos by content type and tier.",
    "q7_label_coverage": "Q7. How many videos were labeled, excluded (not watchable or other) or labeled with low confidence.",
    "q7_excluded_check": "Q7. Median video GMV of labeled videos vs videos excluded from labeling, to check that exclusions are not the best sellers.",
    "robustness_leave_one_out": "Robustness. Each headline result on the full sample, and its minimum and maximum when any single creator is dropped.",
    "sensitivity_check": "Robustness. Headline results for the analysed sample vs all screened creators with audio share >= 0.5 and >= 0.3.",
    "oct_vs_dec_totals": "October check. Same 70 creators re-read for 1-28 October 2026: total GMV in December windows vs October, and how many of the December top 20% sold in October.",
    "oct_sellers_by_tier": "October check. Number and share of creators in each tier with any October GMV.",
    "oct_audio_share": "October check. Audio share of October GMV among October sellers (from FastMoss's ranking list).",
    "oct_source_agreement": "October check. Agreement between October GMV from FastMoss's ranking list and from the creator page.",
    "oct_q1_concentration": "October check. Q1 concentration of October GMV across all 70 main-tier creators (45 had no October GMV).",
    "oct_q1_concentration_curve": "October check. Cumulative share of October GMV by creator rank (largest first) for all 70 main-tier creators. No GMV amounts.",
    "oct_q2_efficiency_by_tier": "October check. Q2 median GMV per follower by tier for October sellers (GPM could not be checked for October).",
    "oct_q2_tier_ratios": "October check. Ratios of October tier medians of GMV per follower, with 90% CI.",
    "oct_same_creators_dec_q2": "October check. December GMV per follower by tier for the same 25 October sellers, for a like-for-like comparison.",
    "oct_q3_live_share_by_tier": "October check. LIVE share of October GMV by tier.",
    "oct_q4_posting_spearman": "October check. Q4 posting correlations for October.",
    "oct_q5_gmv_by_price_band": "October check. October GMV by product price band.",
    "oct_q5_spearman": "October check. Q5 correlations for October.",
    "oct_pool_overview": "October-list pool. 150 creators sampled from FastMoss October rank lists: how many per tier have audio share >= 0.5 and >= 0.3, median audio share, overlap with the main sample.",
    "oct_pool_comparison": "October-list pool. Top-20% GMV share and median GMV per follower by tier for the main sample (December), its October sellers, and the October-list pool (audio share >= 0.5); tiers with fewer than 2 creators are left blank.",
}

# Shown on the page and given to the Worker, so both use the same wording.
CONTEXT = """\
Data: FastMoss estimates (a third-party TikTok Shop analytics tool), not official TikTok data.
Sample: 70 US TikTok Shop creators who mainly sell audio electronics (at least 50% of 28-day GMV from audio): Nano 1K-10K followers (24), Micro 10K-100K (24), Mid 100K-1M (22). Macro (1M+, 2 creators) is excluded from comparisons.
Window: 28-day windows ending 8 or 10 December 2026; both include Black Friday. Columns named *_30d hold these 28-day values. A robustness check re-read the same creators for 1-28 October 2026.
Metrics: GMV = gross merchandise value in USD. GPM = GMV per 1,000 video views (midpoint of the range FastMoss shows). GMV per follower = 28-day GMV / followers.
Statistics: medians, Spearman correlations and 90% bootstrap confidence intervals (CI). Intervals show precision, not significance. All results are associations, not causes.
Not collected: other categories, other countries, cross-border sellers (Q6 dropped), individual creator data (not published)."""


def _cell(value: str):
    """CSV text -> JSON value. Blank stays None (never 0)."""
    if value == "":
        return None
    if value in ("True", "False"):
        return value == "True"
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() and "." not in value else number


def load_tables(tables_dir: Path = TABLES_DIR) -> dict[str, dict]:
    tables = {}
    for path in sorted(tables_dir.glob("*.csv")):
        name = path.stem
        if name in EXCLUDED:
            continue
        if name not in TABLE_NOTES:
            raise ValueError(f"No note for table {name!r}: add one to TABLE_NOTES")
        text = path.read_text(encoding="utf-8").strip()
        rows = list(csv.reader(text.splitlines()))
        tables[name] = {
            "note": TABLE_NOTES[name],
            "columns": rows[0],
            "rows": [[_cell(v) for v in row] for row in rows[1:]],
            "csv": text,
        }
    return tables


# ---------------------------------------------------------------------------
# Numbers written straight into the HTML ({{token}} in the template), so the
# headline figures, findings and recommendations can be read without
# JavaScript (link previews, search engines, text-only readers). The page's
# JavaScript uses the same formats, so both show the same text.
# ---------------------------------------------------------------------------


def _half_up(value: float, places: int = 0) -> Decimal:
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def fmt_pct(v: float) -> str:
    p = v * 100
    if p == 0:
        return "0%"
    return f"{_half_up(p, 1)}%" if abs(p) < 10 else f"{_half_up(p)}%"


def fmt_usd(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"${int(_half_up(v)):,}"
    if a >= 10:
        return f"${_half_up(v)}"
    if a >= 0.1:
        return f"${_half_up(v, 2)}"
    return "$" + f"{float(f'{v:.2g}'):g}"


def fmt_rho(v: float) -> str:
    return ("\u2212" if v < 0 else "") + f"{_half_up(abs(v), 2)}"


def fmt_ratio(v: float) -> str:
    return (f"{_half_up(v, 1)}" if v >= 10 else f"{_half_up(v, 2)}") + "\u00d7"


def _rows(tables: dict, name: str) -> list[dict]:
    t = tables[name]
    return [dict(zip(t["columns"], r)) for r in t["rows"]]


def _one(rows: list[dict], **match) -> dict:
    found = [r for r in rows if all(r.get(k) == v for k, v in match.items())]
    if len(found) != 1:
        raise ValueError(f"Expected one row matching {match}, found {len(found)}")
    return found[0]


def page_numbers(tables: dict) -> dict[str, str]:
    """December headline numbers for the static parts of the page."""
    q1 = _one(_rows(tables, "q1_concentration"), top_pct_of_creators=20)
    eff = _rows(tables, "q2_efficiency_by_tier")
    gpf = {t: _one(eff, metric="gmv_per_follower", tier=t) for t in ("Nano", "Micro", "Mid")}
    gpm = {t: _one(eff, metric="gpm", tier=t) for t in ("Nano", "Micro", "Mid")}
    ratio = _one(_rows(tables, "q2_tier_ratios"), metric="gmv_per_follower", comparison="Nano / Mid")
    post = _rows(tables, "q4_posting_spearman")
    post_all = _one(post, group="All main tiers", y="gmv_30d_usd")
    post_pv = _one(post, group="All main tiers", y="gmv_per_video")
    post_mid = _one(post, group="Mid", y="gmv_30d_usd")
    q5 = _rows(tables, "q5_spearman")
    price = _one(q5, x="avg_product_price_usd", y="gmv_30d_usd")
    comm = _one(q5, x="avg_commission_rate", y="gmv_30d_usd")
    q7_all_include_1 = all(not r["interval_excludes_1"] for r in _rows(tables, "q7_ratio_vs_unboxing"))
    if not q7_all_include_1:
        raise ValueError("Recommendation 3 says no content type stands out; q7_ratio_vs_unboxing no longer agrees")
    if post_mid["ci90_low"] > 0:
        raise ValueError("Recommendation 1 says the posting link is not confirmed within Mid; q4 no longer agrees")
    ov = [r for r in _rows(tables, "sample_overview") if r["in_main_comparison"]]
    return {
        "n_creators": str(sum(r["n"] for r in ov)),
        "tier_counts": ", ".join(f"{r['tier']} {r['n']}" for r in ov),
        "q1_share": fmt_pct(q1["gmv_share"]),
        "q1_k": str(q1["n_creators"]),
        "q1_n": str(q1["of_total_n"]),
        "q1_overlap": str(q1["n_also_top_by_followers"]),
        "q1_ci": f"{fmt_pct(q1['ci90_low'])} to {fmt_pct(q1['ci90_high'])}",
        "gpf_nano": fmt_usd(gpf["Nano"]["median"]),
        "gpf_mid": fmt_usd(gpf["Mid"]["median"]),
        "gpm_nano": fmt_usd(gpm["Nano"]["median"]),
        "gpm_micro": fmt_usd(gpm["Micro"]["median"]),
        "gpm_mid": fmt_usd(gpm["Mid"]["median"]),
        "gpm_mid_q25": fmt_usd(gpm["Mid"]["q25"]),
        "gpm_mid_q75": fmt_usd(gpm["Mid"]["q75"]),
        "ratio_nano_mid": fmt_ratio(ratio["ratio_of_medians"]),
        "ratio_ci": f"{fmt_ratio(ratio['ci90_low'])} to {fmt_ratio(ratio['ci90_high'])}",
        "post_rho": fmt_rho(post_all["spearman_rho"]),
        "post_ci": f"{fmt_rho(post_all['ci90_low'])} to {fmt_rho(post_all['ci90_high'])}",
        "post_pv_rho": fmt_rho(post_pv["spearman_rho"]),
        "post_mid_rho": fmt_rho(post_mid["spearman_rho"]),
        "post_mid_ci": f"{fmt_rho(post_mid['ci90_low'])} to {fmt_rho(post_mid['ci90_high'])}",
        "price_rho": fmt_rho(price["spearman_rho"]),
        "price_ci": f"{fmt_rho(price['ci90_low'])} to {fmt_rho(price['ci90_high'])}",
        "comm_rho": fmt_rho(comm["spearman_rho"]),
        "comm_ci": f"{fmt_rho(comm['ci90_low'])} to {fmt_rho(comm['ci90_high'])}",
    }


TOKEN = re.compile(r"\{\{(\w+)\}\}")


def fill_numbers(html: str, numbers: dict[str, str]) -> str:
    def sub(m):
        if m.group(1) not in numbers:
            raise ValueError(f"Unknown page number {{{{{m.group(1)}}}}}")
        return numbers[m.group(1)]
    return TOKEN.sub(sub, html)


def _json_for_script(obj) -> str:
    """JSON that is safe inside a <script> element."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_page(tables: dict, worker_url: str = "") -> str:
    page_data = {
        "context": CONTEXT,
        "tables": {k: {kk: v[kk] for kk in ("note", "columns", "rows")} for k, v in tables.items()},
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    if html.count(DATA_MARKER) != 1 or html.count(WORKER_URL_MARKER) != 1:
        raise ValueError("Template must contain each marker exactly once")
    if TOKEN.search(html):
        html = fill_numbers(html, page_numbers(tables))
    html = html.replace(DATA_MARKER, _json_for_script(page_data))
    return html.replace(WORKER_URL_MARKER, worker_url.replace('"', ""))


def build_worker_tables(tables: dict) -> str:
    tables = {k: v for k, v in tables.items() if k not in PAGE_ONLY}
    blocks = [f"## {name}\n{t['note']}\n{t['csv']}" for name, t in tables.items()]
    return (
        "// Generated by src/build_dashboard.py from reports/summary_tables/. Do not edit.\n"
        f"export const CONTEXT = {json.dumps(CONTEXT)};\n"
        f"export const TABLE_NAMES = {json.dumps(list(tables))};\n"
        f"export const TABLES_TEXT = {json.dumps(chr(10).join(blocks) + chr(10), ensure_ascii=False)};\n"
    )


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--worker-url", default=None, help="Deployed Worker URL for 'Ask the data'")
    args = parser.parse_args(argv)
    worker_url = args.worker_url
    if worker_url is None and WORKER_URL_FILE.exists():
        worker_url = WORKER_URL_FILE.read_text(encoding="utf-8").strip()
    worker_url = worker_url or ""
    if worker_url and not worker_url.startswith(("https://", "http://localhost")):
        raise SystemExit(f"Worker URL must start with https:// (got {worker_url!r})")

    tables = load_tables()
    PAGE_OUT.parent.mkdir(parents=True, exist_ok=True)
    PAGE_OUT.write_text(build_page(tables, worker_url), encoding="utf-8")
    WORKER_TABLES_OUT.parent.mkdir(parents=True, exist_ok=True)
    WORKER_TABLES_OUT.write_text(build_worker_tables(tables), encoding="utf-8")
    print(f"Wrote {PAGE_OUT.relative_to(ROOT)} and {WORKER_TABLES_OUT.relative_to(ROOT)} ({len(tables)} tables)")
    print(f"Ask the data: {worker_url or 'not connected (no Worker URL)'}")


if __name__ == "__main__":
    main()
