"""Static PNG charts for Q1-Q5 and Q7.

Conventions (DEV_GUIDE Phase 3):
- every chart has a title, axis labels with units and a source note with n
- each tier has the same color AND marker shape in every chart (identity never by color alone)
- log scales for GMV-like values
- PNG at least 1600 px wide (10 in x 200 dpi = 2000 px)
- synthetic runs carry a "SYNTHETIC DATA - NOT REAL" watermark in the title and across the plot

Palette: first three slots of a colorblind-validated categorical palette
(all pairs pass for <= 3 series, which covers the three main tiers).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only, no display needed
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter, PercentFormatter  # noqa: E402

from src import schema  # noqa: E402
from src.analysis import PRICE_BAND_ORDER, main_sample, price_band, spearman  # noqa: E402

TIER_COLORS = {"Nano": "#257de0", "Micro": "#f47230", "Mid": "#00b894", "Macro": "#6a4ce2"}
TIER_MARKERS = {"Nano": "o", "Micro": "s", "Mid": "^", "Macro": "D"}
NEUTRAL = "#6b6b6b"
TEXT = "#1f1f1f"
GRID = "#e6e6e6"

WATERMARK = "SYNTHETIC DATA – NOT REAL"
DPI = 200
WIDTH_IN = 10


@dataclass
class ChartContext:
    source_note: str  # e.g. "Source: FastMoss estimates (last 28 days), collected 2026-12-08"
    synthetic: bool = False


def _style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "text.parse_math": False,  # labels contain "$" amounts, not math
            "font.size": 10,
            "axes.edgecolor": "#bdbdbd",
            "axes.labelcolor": TEXT,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": "#4a4a4a",
            "ytick.color": "#4a4a4a",
            "legend.frameon": False,
        }
    )


def _usd(x, _pos=None) -> str:
    if x >= 1_000_000:
        return f"${x / 1_000_000:g}M"
    if x >= 1_000:
        return f"${x / 1_000:g}K"
    if x >= 1:
        return f"${x:g}"
    return f"${x:.2g}"


def _finish(fig, title: str, ctx: ChartContext, n: int, path: Path, extra_note: str = "",
            bottom: float = 0.05) -> Path:
    if ctx.synthetic:
        title = f"{WATERMARK}  |  {title}"
        fig.text(
            0.5, 0.5, WATERMARK, fontsize=40, color="#d62728", alpha=0.12,
            ha="center", va="center", rotation=25, weight="bold",
        )
    fig.suptitle(title, x=0.01, ha="left", fontsize=13, weight="bold", color=TEXT)
    note = f"{ctx.source_note}, n={n}."
    if extra_note:
        note += f" {extra_note}"
    fig.text(0.01, 0.01, note, fontsize=8, color=NEUTRAL, ha="left", va="bottom", wrap=True)
    fig.tight_layout(rect=(0, bottom, 1, 0.94))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    return path


def _log_axis(axis, formatter) -> None:
    """Log axis with readable ticks at 1, 2, 5 x 10^k."""
    axis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    axis.set_major_formatter(FuncFormatter(formatter))
    axis.set_minor_formatter(NullFormatter())


def _money(v) -> str:
    """Short dollar label for annotations: $121, $1.37, $0.035."""
    if v >= 1000:
        return _usd(round(v, -2))
    if v >= 10:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:.2f}"
    return f"${v:.2g}"


def _ci_text(lo, hi, fmt) -> str:
    """'90% CI a to b', or '' when there is no interval."""
    if lo is None or hi is None or pd.isna(lo) or pd.isna(hi):
        return ""
    return f"90% CI {fmt(lo)} to {fmt(hi)}"


def _row(table: pd.DataFrame | None, **match) -> pd.Series | None:
    if table is None or not {"ci90_low", "ci90_high"} <= set(table.columns):
        return None
    hit = table
    for col, val in match.items():
        hit = hit[hit[col] == val]
    return None if hit.empty else hit.iloc[0]


def _count(v, _pos=None) -> str:
    return f"{v:,.0f}" if v >= 1 else f"{v:g}"


def _tier_legend(ax, tiers=None) -> None:
    tiers = tiers or schema.MAIN_TIERS
    handles = [
        plt.Line2D([], [], marker=TIER_MARKERS[t], color=TIER_COLORS[t], linestyle="", markersize=7, label=t)
        for t in tiers
    ]
    ax.legend(handles=handles, title="Follower tier", loc="best", fontsize=9, title_fontsize=9)


def _strip(ax, values: pd.Series, x: float, tier: str, rng: np.random.Generator) -> None:
    v = values.dropna()
    jitter = rng.uniform(-0.12, 0.12, len(v))
    ax.scatter(
        x + jitter, v, s=36, color=TIER_COLORS[tier], marker=TIER_MARKERS[tier],
        edgecolors="white", linewidths=0.8, zorder=3, alpha=0.9,
    )


def _box(ax, data: list[pd.Series], positions: list[float]) -> None:
    clean = [d.dropna().to_numpy() for d in data]
    keep = [(c, p) for c, p in zip(clean, positions) if len(c)]
    if not keep:
        return
    ax.boxplot(
        [c for c, _ in keep], positions=[p for _, p in keep], widths=0.45, whis=(0, 100),
        showfliers=False, patch_artist=True,
        boxprops={"facecolor": "none", "edgecolor": NEUTRAL, "linewidth": 1.2},
        medianprops={"color": TEXT, "linewidth": 2},
        whiskerprops={"color": NEUTRAL, "linewidth": 1}, capprops={"color": NEUTRAL, "linewidth": 1},
    )


# ---------------------------------------------------------------------------
# Q1
# ---------------------------------------------------------------------------


def chart_q1(curve: pd.DataFrame, concentration: pd.DataFrame, ctx: ChartContext, out: Path) -> Path:
    _style()
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 6))
    x = np.concatenate([[0], curve["creator_share"].to_numpy()])
    y = np.concatenate([[0], curve["cum_gmv_share"].to_numpy()])
    ax.plot(x, y, color=TIER_COLORS["Nano"], linewidth=2, label="Actual cumulative GMV share")
    ax.plot([0, 1], [0, 1], color=NEUTRAL, linestyle="--", linewidth=1, label="Perfectly equal split")
    row = concentration.loc[concentration["top_pct_of_creators"] == 20]
    if not row.empty:
        k, share = int(row["n_creators"].iloc[0]), float(row["gmv_share"].iloc[0])
        xs = k / len(curve)
        ax.scatter([xs], [share], s=60, color=TEXT, zorder=4)
        ci = _ci_text(row["ci90_low"].iloc[0], row["ci90_high"].iloc[0], lambda v: f"{v:.0%}") \
            if "ci90_low" in row.columns else ""
        ax.annotate(
            f"Top {k} creators ({xs:.0%}) = {share:.0%} of GMV" + (f"\n{ci}" if ci else ""),
            (xs, share), xytext=(12, -18), textcoords="offset points", fontsize=10, color=TEXT,
        )
    ax.set_xlabel("Share of creators, ranked by 28-day GMV (highest first)")
    ax.set_ylabel("Cumulative share of total GMV")
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.legend(loc="lower right")
    return _finish(fig, "Q1. GMV concentration: Pareto curve", ctx, len(curve), out,
                   "Nano, Micro and Mid tiers only (Macro is case-study only). "
                   "90% CI = bootstrap interval (2,000 resamples of creators).")


# ---------------------------------------------------------------------------
# Q2
# ---------------------------------------------------------------------------


def chart_q2(sample: pd.DataFrame, ctx: ChartContext, out: Path, table: pd.DataFrame | None = None) -> Path:
    _style()
    rng = np.random.default_rng(0)
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 5.5))
    panels = [
        ("gpm", "GPM: GMV per 1,000 video views (USD, log scale)", "Content efficiency (GPM)"),
        ("gmv_per_follower", "28-day GMV per follower (USD, log scale)", "Audience monetization"),
    ]
    for ax, (metric, ylabel, title) in zip(axes, panels):
        series = [pd.to_numeric(sample.loc[sample["tier"] == t, metric], errors="coerce") for t in schema.MAIN_TIERS]
        series = [s.where(s > 0) for s in series]  # log scale: zero/negatives cannot be drawn
        positions = list(range(len(schema.MAIN_TIERS)))
        _box(ax, series, positions)
        for pos, tier, s in zip(positions, schema.MAIN_TIERS, series):
            _strip(ax, s, pos, tier, rng)
        ax.set_yscale("log")
        _log_axis(ax.yaxis, _usd)
        ticks = []
        for t, ser in zip(schema.MAIN_TIERS, series):
            label = f"{t} (n={ser.notna().sum()})"
            r = _row(table, metric=metric, tier=t)
            if r is not None:
                if not pd.isna(r["ci90_low"]):
                    label += f"\nmedian {_money(r['median'])}\nCI {_money(r['ci90_low'])}–{_money(r['ci90_high'])}"
            ticks.append(label)
        ax.set_xticks(positions, ticks, fontsize=9)
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left")
        ax.grid(axis="x", visible=False)
    note = ("Box = middle 50% of creators, line = median, whiskers = full range. "
            "CI = 90% bootstrap interval for the median (2,000 resamples).")
    if "gpm_source" in sample.columns and (sample["gpm_source"] == "fastmoss_range_midpoint").any():
        note += " GPM = midpoint of FastMoss's GPM range."
    return _finish(fig, "Q2. Efficiency by follower tier", ctx, len(sample), out, note)


# ---------------------------------------------------------------------------
# Q3
# ---------------------------------------------------------------------------


def chart_q3(live_table: pd.DataFrame, ctx: ChartContext, out: Path) -> Path:
    _style()
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 5.5))
    tiers = live_table["tier"].tolist()
    values = live_table["pooled_live_gmv_share"].fillna(0).to_numpy()
    bars = ax.bar(
        tiers, values, width=0.5, color=[TIER_COLORS[t] for t in tiers],
        edgecolor="white", linewidth=2, zorder=3,
    )
    for bar, (_, row) in zip(bars, live_table.iterrows()):
        label = (
            f"{row['pooled_live_gmv_share']:.1%} of GMV from LIVE\n"
            f"{row['n_with_any_live_gmv']} of {row['n']} creators had any LIVE GMV"
        )
        excl = row.get("pooled_share_excl_top_live_seller", np.nan)
        if row["n_with_any_live_gmv"] > 0 and not pd.isna(excl):
            label += f"\nWithout the top LIVE seller: {excl:.1%}"
        ci = _ci_text(row.get("ci90_low"), row.get("ci90_high"), lambda v: f"{v:.0%}")
        if ci and row["n_with_any_live_gmv"] > 0:
            label += f"\n{ci}"
        ax.annotate(label, (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    xytext=(0, 6), textcoords="offset points", ha="center", fontsize=9, color=TEXT)
    top = max(values.max() * 1.35, 0.05) if len(values) else 0.05
    ax.set_ylim(0, top)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_ylabel("LIVE GMV as a share of the tier's total GMV")
    ax.set_xlabel("Follower tier")
    ax.grid(axis="x", visible=False)
    n = int(live_table["n"].sum())
    return _finish(fig, "Q3. How much GMV comes from LIVE, by tier (descriptive)", ctx, n, out,
                   "Share = sum of LIVE GMV / sum of total GMV within each tier. "
                   "LIVE GMV covers all product categories (FastMoss does not split it), so it may include non-audio items.")


# ---------------------------------------------------------------------------
# Q4
# ---------------------------------------------------------------------------


def _tier_scatter(ax, sample: pd.DataFrame, x: str, y: str) -> int:
    n = 0
    for tier in schema.MAIN_TIERS:
        t = sample[sample["tier"] == tier]
        xs = pd.to_numeric(t[x], errors="coerce")
        ys = pd.to_numeric(t[y], errors="coerce")
        ok = (xs > 0) & (ys > 0)
        n += int(ok.sum())
        ax.scatter(xs[ok], ys[ok], s=48, color=TIER_COLORS[tier], marker=TIER_MARKERS[tier],
                   edgecolors="white", linewidths=0.8, zorder=3, alpha=0.9, label=tier)
    ax.set_xscale("log")
    ax.set_yscale("log")
    return n


def chart_q4(sample: pd.DataFrame, ctx: ChartContext, out: Path, table: pd.DataFrame | None = None) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 5.5))
    panels = [
        ("gmv_30d_usd", "28-day total GMV (USD, log scale)", "Total GMV"),
        ("gmv_per_video", "Video GMV per posted video (USD, log scale)", "GMV per posted video"),
    ]
    for ax, (y, ylabel, title) in zip(axes, panels):
        _tier_scatter(ax, sample, "videos_30d", y)
        r = spearman(sample["videos_30d"], sample[y])
        rho = "n/a" if pd.isna(r["spearman_rho"]) else f"{r['spearman_rho']:.2f}"
        row = _row(table, x="videos_30d", y=y, group="All main tiers")
        ci = _ci_text(row["ci90_low"], row["ci90_high"], lambda v: f"{v:.2f}") if row is not None else ""
        ax.set_title(f"{title}\nSpearman ρ = {rho}, n = {r['n']}" + (f"\n{ci}" if ci else ""), loc="left")
        ax.set_xlabel("Videos posted in 28 days (log scale)")
        ax.set_ylabel(ylabel)
        _log_axis(ax.yaxis, _usd)
        _log_axis(ax.xaxis, _count)
    _tier_legend(axes[0])
    return _finish(fig, "Q4. Posting frequency vs GMV", ctx, len(sample), out,
                   "Videos include non-shoppable posts. Creators with 0 videos or 0 GMV are not shown on log axes. "
                   "Correlation only, not causation.")


# ---------------------------------------------------------------------------
# Q5
# ---------------------------------------------------------------------------


def chart_q5(sample: pd.DataFrame, ctx: ChartContext, out: Path, table: pd.DataFrame | None = None) -> Path:
    _style()
    rng = np.random.default_rng(1)
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH_IN, 5.5))

    ax = axes[0]
    bands = sample["avg_product_price_usd"].map(price_band)
    gmv = pd.to_numeric(sample["gmv_30d_usd"], errors="coerce").where(lambda s: s > 0)
    positions = list(range(len(PRICE_BAND_ORDER)))
    _box(ax, [gmv[bands == b] for b in PRICE_BAND_ORDER], positions)
    for pos, band in zip(positions, PRICE_BAND_ORDER):
        in_band = sample[bands == band]
        for tier in schema.MAIN_TIERS:
            _strip(ax, gmv[in_band.index[in_band["tier"] == tier]], pos, tier, rng)
    ax.set_yscale("log")
    _log_axis(ax.yaxis, _usd)
    ax.set_xticks(positions, [f"{b}\n(n={int((bands == b).sum())})" for b in PRICE_BAND_ORDER])
    ax.set_xlabel("Average price of promoted products")
    ax.set_ylabel("28-day total GMV (USD, log scale)")
    ax.set_title("GMV by price band\n \n ", loc="left")
    ax.grid(axis="x", visible=False)

    ax = axes[1]
    for tier in schema.MAIN_TIERS:
        t = sample[sample["tier"] == tier]
        xs = pd.to_numeric(t["avg_commission_rate"], errors="coerce")
        ys = pd.to_numeric(t["gmv_30d_usd"], errors="coerce")
        ok = xs.notna() & (ys > 0)
        ax.scatter(xs[ok], ys[ok], s=48, color=TIER_COLORS[tier], marker=TIER_MARKERS[tier],
                   edgecolors="white", linewidths=0.8, zorder=3, alpha=0.9)
    r = spearman(sample["avg_commission_rate"], sample["gmv_30d_usd"])
    rho = "n/a" if pd.isna(r["spearman_rho"]) else f"{r['spearman_rho']:.2f}"
    ax.set_yscale("log")
    _log_axis(ax.yaxis, _usd)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_xlabel("Average commission rate")
    ax.set_ylabel("28-day total GMV (USD, log scale)")
    row = _row(table, x="avg_commission_rate", y="gmv_30d_usd")
    ci = _ci_text(row["ci90_low"], row["ci90_high"], lambda v: f"{v:.2f}") if row is not None else ""
    ax.set_title(f"Commission vs GMV\nSpearman ρ = {rho}, n = {r['n']}" + (f"\n{ci}" if ci else ""), loc="left")
    _tier_legend(axes[0])
    return _finish(fig, "Q5. Product price and commission vs GMV", ctx, len(sample), out,
                   "Price bands fixed in advance. Correlation only, not causation.")


# ---------------------------------------------------------------------------
# All charts
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Q7
# ---------------------------------------------------------------------------


def chart_q7(labeled: pd.DataFrame, table: pd.DataFrame, ctx: ChartContext, out: Path) -> Path:
    """GMV per 1K views by content type; one dot per video, shaped by the creator's tier."""
    _style()
    usable = labeled[labeled["analyzable"]]
    shown = table[table["enough_to_compare"]]["content_type"].tolist()
    small = table[~table["enough_to_compare"]]
    fig, ax = plt.subplots(figsize=(WIDTH_IN, 6.2))
    rng = np.random.default_rng(7)
    positions = list(range(len(shown)))
    for x, ctype in zip(positions, shown):
        g = usable[usable["content_type"] == ctype]
        for tier in schema.TIER_ORDER:
            vals = g.loc[g["tier"] == tier, "gmv_per_1k_views"]
            vals = vals[vals > 0]
            if len(vals):
                _strip(ax, vals, x, tier, rng)
    _box(ax, [usable.loc[(usable["content_type"] == c) & (usable["gmv_per_1k_views"] > 0), "gmv_per_1k_views"]
              for c in shown], positions)
    labels = []
    for ctype in shown:
        r = table.set_index("content_type").loc[ctype]
        lo, hi = r.get("gmv_per_1k_views_ci90_low"), r.get("gmv_per_1k_views_ci90_high")
        ci = "" if lo is None or pd.isna(lo) else f"CI {_money(lo)}–{_money(hi)}"
        labels.append(f"{ctype}\n{int(r.n_videos)} videos, {int(r.n_creators)} creators"
                      f"\nmedian ${r.gmv_per_1k_views_median:,.0f}" + (f"\n{ci}" if ci else ""))
    ax.set_xticks(positions, labels)
    ax.set_yscale("log")
    _log_axis(ax.yaxis, _usd)
    ax.set_ylabel("Video GMV per 1,000 views (USD, log scale)")
    ax.grid(axis="x", visible=False)
    tiers_present = [t for t in schema.TIER_ORDER if (usable["tier"] == t).any()]
    _tier_legend(ax, tiers_present)
    small_txt = ", ".join(f"{r.content_type} ({int(r.n_videos)})" for r in small.itertuples())
    note = (f"Each creator's top-selling audio videos, content type labeled by hand while blind to sales. "
            f"Types with < 5 videos or < 3 creators not shown: {small_txt or 'none'}. "
            f"CI = 90% bootstrap interval for the median, resampling creators, not videos. Black Friday period. Descriptive only, not causal.")
    return _finish(fig, "Q7. Video GMV per 1,000 views by content type", ctx, len(usable), out, note, bottom=0.08)


def make_all_charts(metrics: pd.DataFrame, tables: dict[str, pd.DataFrame], ctx: ChartContext, out_dir: Path) -> list[Path]:
    sample = main_sample(metrics)
    return [
        chart_q1(tables["pareto_curve_private"], tables["q1_concentration"], ctx, out_dir / "q1_gmv_concentration.png"),
        chart_q2(sample, ctx, out_dir / "q2_efficiency_by_tier.png", tables.get("q2_efficiency_by_tier")),
        chart_q3(tables["q3_live_share_by_tier"], ctx, out_dir / "q3_live_share_by_tier.png"),
        chart_q4(sample, ctx, out_dir / "q4_posting_vs_gmv.png", tables.get("q4_posting_spearman")),
        chart_q5(sample, ctx, out_dir / "q5_price_commission_vs_gmv.png", tables.get("q5_spearman")),
    ]
