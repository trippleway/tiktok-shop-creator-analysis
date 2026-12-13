"""Summary tables for research questions Q1-Q5, a sensitivity check and an outlier list.

Statistical rules (DEV_GUIDE Phase 3), because n is small (~36) and GMV is heavily skewed:
- medians and interquartile ranges, never means
- Spearman rank correlation, never Pearson; always reported with n
- no significance tests: differences are described, not "proven"
- bootstrap 90% intervals show how much each number could move with a different
  sample of the same size (a measure of precision, not a test)
- associations only, never causal language

Tables returned here contain only aggregates (no creator handles) unless the
function name says otherwise; per-creator tables go to data/processed/ (git-ignored).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src import schema

# Fixed in advance (not tuned to the data) so the bands can't be cherry-picked.
PRICE_BANDS: list[tuple[str, float, float]] = [
    ("<$25", 0, 25),
    ("$25-49", 25, 50),
    ("$50-99", 50, 100),
    ("$100+", 100, math.inf),
]
PRICE_BAND_ORDER = [name for name, _, _ in PRICE_BANDS]

TOP_SHARES = [0.10, 0.20, 0.50]
MIN_N_FOR_SPEARMAN = 5

# Outlier fence: beyond 3 x IQR of log10(value) within the creator's tier.
OUTLIER_IQR_MULTIPLIER = 3.0
OUTLIER_METRICS = [
    "gmv_30d_usd",
    "gmv_per_follower",
    "gpm",
    "gmv_per_video",
    "aov",
    "avg_product_price_usd",
    "avg_commission_rate",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def main_sample(df: pd.DataFrame) -> pd.DataFrame:
    """Creators in the main comparison tiers (Macro is case-study only, DEV_GUIDE 3.3)."""
    return df[df["tier"].isin(schema.MAIN_TIERS)].copy()


def describe(values: pd.Series) -> dict:
    """n, median, 25th and 75th percentile, ignoring missing values."""
    v = pd.to_numeric(values, errors="coerce").dropna()
    if v.empty:
        return {"n": 0, "median": np.nan, "q25": np.nan, "q75": np.nan}
    return {
        "n": int(len(v)),
        "median": float(v.median()),
        "q25": float(v.quantile(0.25)),
        "q75": float(v.quantile(0.75)),
    }


def spearman(x: pd.Series, y: pd.Series) -> dict:
    """Spearman rho on rows where both values are present; NaN if n is too small or constant."""
    pair = pd.concat([pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")], axis=1).dropna()
    n = len(pair)
    if n < MIN_N_FOR_SPEARMAN or pair.iloc[:, 0].nunique() < 2 or pair.iloc[:, 1].nunique() < 2:
        return {"n": n, "spearman_rho": np.nan}
    rho = spearmanr(pair.iloc[:, 0], pair.iloc[:, 1]).statistic
    return {"n": n, "spearman_rho": float(rho)}


def price_band(price: float) -> str | None:
    if price is None or pd.isna(price):
        return None
    for name, low, high in PRICE_BANDS:
        if low <= price < high:
            return name
    return None


def _round(df: pd.DataFrame, decimals: dict[str, int]) -> pd.DataFrame:
    out = df.copy()
    for col, d in decimals.items():
        if col in out.columns:
            out[col] = out[col].round(d)
    return out


# ---------------------------------------------------------------------------
# Bootstrap intervals (precision of each number, not a significance test)
# ---------------------------------------------------------------------------

BOOT_N = 2000
CI_LEVEL = 0.90
BOOT_SEED = 2026  # fixed so every run gives the same intervals
MIN_VALID_SHARE = 0.5  # if fewer than half the resamples give a number, report no interval


def _resample(df: pd.DataFrame, rng: np.random.Generator, cluster: str | None = None) -> pd.DataFrame:
    """Draw len(df) rows with replacement, or whole clusters (e.g. all videos of one creator)."""
    if cluster is None:
        return df.iloc[rng.integers(0, len(df), size=len(df))]
    groups = list(df.groupby(cluster, sort=True).indices.values())
    picked = rng.integers(0, len(groups), size=len(groups))
    return df.iloc[np.concatenate([groups[i] for i in picked])]


def _interval(values: list[float]) -> tuple[float, float]:
    arr = np.asarray(values, dtype="float64")
    valid = arr[~np.isnan(arr)]
    if len(arr) == 0 or len(valid) < MIN_VALID_SHARE * len(arr):
        return (np.nan, np.nan)
    tail = (1 - CI_LEVEL) / 2 * 100
    return (float(np.percentile(valid, tail)), float(np.percentile(valid, 100 - tail)))


def bootstrap_ci(df: pd.DataFrame, stat, cluster: str | None = None, n_boot: int = BOOT_N,
                 seed: int = BOOT_SEED, columns: list[str] | None = None) -> tuple[float, float]:
    """Percentile bootstrap interval for stat(df). NaN interval if df has fewer than 2 rows/clusters."""
    df = df.reset_index(drop=True)
    if columns is not None:
        df = df[list(dict.fromkeys(columns + ([cluster] if cluster else [])))]
    units = df[cluster].nunique() if cluster else len(df)
    if units < 2:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    return _interval([stat(_resample(df, rng, cluster)) for _ in range(n_boot)])


def bootstrap_ratio_ci(a: pd.DataFrame, b: pd.DataFrame, stat, cluster: str | None = None,
                       n_boot: int = BOOT_N, seed: int = BOOT_SEED,
                       columns: list[str] | None = None) -> tuple[float, float]:
    """Interval for stat(a) / stat(b), resampling the two groups independently."""
    a, b = a.reset_index(drop=True), b.reset_index(drop=True)
    if columns is not None:
        keep = list(dict.fromkeys(columns + ([cluster] if cluster else [])))
        a, b = a[keep], b[keep]
    size = (lambda d: d[cluster].nunique()) if cluster else len
    if size(a) < 2 or size(b) < 2:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    ratios = []
    for _ in range(n_boot):
        top, bottom = stat(_resample(a, rng, cluster)), stat(_resample(b, rng, cluster))
        ratios.append(top / bottom if bottom and not np.isnan(bottom) else np.nan)
    return _interval(ratios)


def _median_of(col: str):
    def stat(d):
        v = pd.to_numeric(d[col], errors="coerce").to_numpy(dtype="float64")
        v = v[~np.isnan(v)]
        return float(np.median(v)) if len(v) else np.nan
    return stat


def _rho_of(x: str, y: str):
    def stat(d):  # same rule as spearman(), written with numpy for speed
        a = pd.to_numeric(d[x], errors="coerce").to_numpy(dtype="float64")
        b = pd.to_numeric(d[y], errors="coerce").to_numpy(dtype="float64")
        keep = ~(np.isnan(a) | np.isnan(b))
        a, b = a[keep], b[keep]
        if len(a) < MIN_N_FOR_SPEARMAN or len(np.unique(a)) < 2 or len(np.unique(b)) < 2:
            return np.nan
        return float(spearmanr(a, b).statistic)
    return stat



# ---------------------------------------------------------------------------
# Q1 - GMV concentration
# ---------------------------------------------------------------------------


def pareto_curve(df: pd.DataFrame) -> pd.DataFrame:
    """Creators sorted by GMV (desc) with cumulative creator share and cumulative GMV share."""
    gmv = pd.to_numeric(df["gmv_30d_usd"], errors="coerce").dropna().sort_values(ascending=False)
    total = gmv.sum()
    n = len(gmv)
    return pd.DataFrame(
        {
            "rank": np.arange(1, n + 1),
            "creator_share": np.arange(1, n + 1) / n,
            "cum_gmv_share": (gmv.cumsum() / total).to_numpy() if total > 0 else np.nan,
        }
    )


def concentration_curve(df: pd.DataFrame) -> pd.DataFrame:
    """Public version of the Pareto curve: rank and cumulative shares only, no GMV amounts.

    Creators are ranked by GMV (largest first), so the table shows the shape of the
    distribution without revealing any creator or any dollar figure.
    """
    curve = pareto_curve(df)
    return _round(curve, {"creator_share": 4, "cum_gmv_share": 3})


def q1_concentration(df: pd.DataFrame) -> pd.DataFrame:
    """Share of total GMV from the top 10% / 20% / 50% of creators."""
    curve = pareto_curve(df)
    n = len(curve)
    rows = []
    for p in TOP_SHARES:
        k = max(1, math.ceil(p * n))  # round up so "top 20%" always has at least 1 creator
        share = curve["cum_gmv_share"].iloc[k - 1] if n else np.nan
        rows.append({"top_pct_of_creators": int(p * 100), "n_creators": k, "of_total_n": n, "gmv_share": share,
                     "n_also_top_by_followers": _overlap_with_follower_top(df, k)})
    return _round(pd.DataFrame(rows), {"gmv_share": 3})


def _overlap_with_follower_top(df: pd.DataFrame, k: int) -> float:
    """How many of the top-k creators by GMV are also in the top-k by followers.

    The Q1 groups are ranked by GMV, not followers; this column shows how far the
    two rankings differ. NaN when follower counts are missing.
    """
    if "followers" not in df.columns:
        return np.nan
    d = df[["creator_handle", "gmv_30d_usd", "followers"]].copy()
    d["gmv_30d_usd"] = pd.to_numeric(d["gmv_30d_usd"], errors="coerce")
    d["followers"] = pd.to_numeric(d["followers"], errors="coerce")
    d = d.dropna(subset=["gmv_30d_usd"])
    if d["followers"].isna().any() or not len(d):
        return np.nan
    top_gmv = set(d.nlargest(k, "gmv_30d_usd")["creator_handle"])
    top_followers = set(d.nlargest(k, "followers")["creator_handle"])
    return len(top_gmv & top_followers)


# ---------------------------------------------------------------------------
# Q2 - efficiency by tier
# ---------------------------------------------------------------------------


def tier_summary(df: pd.DataFrame, metrics: list[str]) -> pd.DataFrame:
    rows = []
    for metric in metrics:
        for tier in schema.MAIN_TIERS:
            stats = describe(df.loc[df["tier"] == tier, metric])
            rows.append({"metric": metric, "tier": tier, **stats})
    return pd.DataFrame(rows)


def q2_efficiency(df: pd.DataFrame) -> pd.DataFrame:
    table = tier_summary(df, ["gpm", "gmv_per_follower"])
    return _round(table, {"median": 4, "q25": 4, "q75": 4})


# ---------------------------------------------------------------------------
# Q3 - video vs LIVE (descriptive)
# ---------------------------------------------------------------------------


def q3_live_share(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for tier in schema.MAIN_TIERS:
        t = df[df["tier"] == tier]
        both = t[["live_gmv_30d_usd", "gmv_30d_usd"]].apply(pd.to_numeric, errors="coerce").dropna()
        total = both["gmv_30d_usd"].sum()
        content = t["main_content_type"].value_counts()
        live_gmv = pd.to_numeric(t["live_gmv_30d_usd"], errors="coerce")
        # Same share without the tier's single largest LIVE seller: shows whether one creator drives it.
        if len(both) > 1 and both["live_gmv_30d_usd"].max() > 0:
            rest = both.drop(index=both["live_gmv_30d_usd"].idxmax())
            excl_top = rest["live_gmv_30d_usd"].sum() / rest["gmv_30d_usd"].sum() if rest["gmv_30d_usd"].sum() > 0 else np.nan
        else:
            excl_top = np.nan
        rows.append(
            {
                "tier": tier,
                "n": int(len(t)),
                "pooled_live_gmv_share": both["live_gmv_30d_usd"].sum() / total if total > 0 else np.nan,
                "pooled_share_excl_top_live_seller": excl_top,
                "median_live_share": describe(t["live_share"])["median"],
                "n_with_any_live_gmv": int((live_gmv > 0).sum()),
                "n_video_led": int(content.get("video", 0)),
                "n_mixed": int(content.get("mixed", 0)),
                "n_live_led": int(content.get("live", 0)),
            }
        )
    return _round(
        pd.DataFrame(rows),
        {"pooled_live_gmv_share": 3, "pooled_share_excl_top_live_seller": 3, "median_live_share": 3},
    )


# ---------------------------------------------------------------------------
# Q4 - posting frequency
# ---------------------------------------------------------------------------


def q4_posting(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    pairs = [("videos_30d", "gmv_30d_usd"), ("videos_30d", "gmv_per_video")]
    groups = [("All main tiers", df)] + [(t, df[df["tier"] == t]) for t in schema.MAIN_TIERS]
    for x, y in pairs:
        for name, g in groups:
            rows.append({"x": x, "y": y, "group": name, **spearman(g[x], g[y])})
    return _round(pd.DataFrame(rows), {"spearman_rho": 2})


# ---------------------------------------------------------------------------
# Q5 - price and commission
# ---------------------------------------------------------------------------


def q5_price_bands(df: pd.DataFrame) -> pd.DataFrame:
    bands = df["avg_product_price_usd"].map(price_band)
    rows = []
    for band in PRICE_BAND_ORDER:
        rows.append({"price_band": band, **describe(df.loc[bands == band, "gmv_30d_usd"])})
    return _round(pd.DataFrame(rows), {"median": 0, "q25": 0, "q75": 0})


def q5_correlations(df: pd.DataFrame) -> pd.DataFrame:
    pairs = [
        ("avg_product_price_usd", "gmv_30d_usd"),
        ("avg_commission_rate", "gmv_30d_usd"),
        ("avg_commission_rate", "gmv_per_follower"),
    ]
    rows = [{"x": x, "y": y, **spearman(df[x], df[y])} for x, y in pairs]
    return _round(pd.DataFrame(rows), {"spearman_rho": 2})


# ---------------------------------------------------------------------------
# Sensitivity check (DEV_GUIDE 3.1): does the sample or the 0.5 threshold drive results?
# ---------------------------------------------------------------------------


def sensitivity(sample: pd.DataFrame, screening: pd.DataFrame) -> pd.DataFrame:
    """Compare Q1 and GMV-per-follower in the analysed sample vs the full screened pools.

    Only metrics available in the screening list (followers, 28-day total GMV) can be
    compared; GPM, price and commission were collected for the sample only.
    """
    scr = screening.copy()
    scr["tier"] = scr["followers"].map(schema.assign_tier)
    scr = scr.rename(columns={"total_gmv_28d_usd": "gmv_30d_usd"})
    scr["gmv_per_follower"] = scr["gmv_30d_usd"] / scr["followers"].where(scr["followers"] > 0)

    groups = {
        "analysed sample (share>=0.5, systematic sample)": sample,
        "all screened creators with share>=0.5": scr[scr["audio_gmv_share"] >= 0.5],
        "all screened creators with share>=0.3": scr[scr["audio_gmv_share"] >= 0.3],
    }
    rows = []
    for name, g in groups.items():
        g = main_sample(g)
        top20 = q1_concentration(g)
        top20 = top20.loc[top20["top_pct_of_creators"] == 20, "gmv_share"]
        row = {
            "group": name,
            "n": int(len(g)),
            "top20pct_gmv_share": float(top20.iloc[0]) if len(top20) else np.nan,
        }
        for tier in schema.MAIN_TIERS:
            row[f"median_gmv_per_follower_{tier}"] = describe(g.loc[g["tier"] == tier, "gmv_per_follower"])["median"]
        rows.append(row)
    decimals = {"top20pct_gmv_share": 3}
    decimals.update({f"median_gmv_per_follower_{t}": 4 for t in schema.MAIN_TIERS})
    return _round(pd.DataFrame(rows), decimals)


# ---------------------------------------------------------------------------
# Robustness: does any single creator drive a headline result?
# ---------------------------------------------------------------------------


def headline_results(sample: pd.DataFrame) -> dict[str, float]:
    """The key numbers the report will cite, computed on a sample."""
    out: dict[str, float] = {}
    q1 = q1_concentration(sample).set_index("top_pct_of_creators")["gmv_share"]
    out["Q1 top 20% creators' share of GMV"] = q1.get(20, np.nan)
    for metric, label in [("gpm", "GPM"), ("gmv_per_follower", "GMV per follower")]:
        for tier in schema.MAIN_TIERS:
            out[f"Q2 median {label}: {tier}"] = describe(sample.loc[sample["tier"] == tier, metric])["median"]
    q3 = q3_live_share(sample).set_index("tier")["pooled_live_gmv_share"]
    for tier in schema.MAIN_TIERS:
        out[f"Q3 LIVE share of GMV: {tier}"] = q3.get(tier, np.nan)
    for _, row in q4_posting(sample).query("group == 'All main tiers'").iterrows():
        out[f"Q4 Spearman {row['x']} vs {row['y']}"] = row["spearman_rho"]
    for _, row in q5_correlations(sample).iterrows():
        out[f"Q5 Spearman {row['x']} vs {row['y']}"] = row["spearman_rho"]
    return out


def leave_one_out(sample: pd.DataFrame) -> pd.DataFrame:
    """For each headline result: full-sample value and the min/max after dropping any one creator.

    A wide min-max range means the result leans on a single creator. No handles are
    included, so the table can be published.
    """
    full = headline_results(sample)
    runs = [headline_results(sample.drop(index=idx)) for idx in sample.index]
    rows = []
    for name, value in full.items():
        values = pd.Series([r[name] for r in runs], dtype="float64").dropna()
        rows.append(
            {
                "result": name,
                "full_sample": value,
                "min_dropping_one": values.min() if len(values) else np.nan,
                "max_dropping_one": values.max() if len(values) else np.nan,
                "n_full": int(len(sample)),
            }
        )
    return _round(pd.DataFrame(rows), {"full_sample": 4, "min_dropping_one": 4, "max_dropping_one": 4})


# ---------------------------------------------------------------------------
# Outliers to re-check on the source (per-creator: private output)
# ---------------------------------------------------------------------------


def outliers_private(df: pd.DataFrame) -> pd.DataFrame:
    """Values far outside their tier's range (3 x IQR on a log scale), worth re-checking at the source.

    A flag is not an error: it only means "look again before trusting this number".
    """
    rows = []
    for metric in OUTLIER_METRICS:
        if metric not in df.columns:
            continue
        for tier in schema.MAIN_TIERS:
            t = df[df["tier"] == tier]
            values = pd.to_numeric(t[metric], errors="coerce")
            positive = values[values > 0]
            if len(positive) < 4:
                continue
            logs = np.log10(positive)
            q1, q3 = logs.quantile(0.25), logs.quantile(0.75)
            iqr = q3 - q1
            low, high = q1 - OUTLIER_IQR_MULTIPLIER * iqr, q3 + OUTLIER_IQR_MULTIPLIER * iqr
            median = float(positive.median())
            for idx, value in values.items():
                if pd.isna(value):
                    continue
                if value == 0 and metric == "gmv_30d_usd":
                    reason = "zero GMV"
                elif value <= 0:
                    continue
                elif np.log10(value) > high:
                    reason = "far above tier range"
                elif np.log10(value) < low:
                    reason = "far below tier range"
                else:
                    continue
                rows.append(
                    {
                        "creator_handle": df.at[idx, "creator_handle"],
                        "tier": tier,
                        "metric": metric,
                        "value": value,
                        "tier_median": median,
                        "times_tier_median": value / median if median else np.nan,
                        "reason": reason,
                    }
                )
    out = pd.DataFrame(
        rows,
        columns=["creator_handle", "tier", "metric", "value", "tier_median", "times_tier_median", "reason"],
    )
    return _round(out, {"times_tier_median": 1}).sort_values(["creator_handle", "metric"]).reset_index(drop=True)


def macro_case_study_private(df: pd.DataFrame) -> pd.DataFrame:
    """Per-creator rows for the Macro tier (case-study only; raw values, keep private)."""
    cols = [
        "creator_handle",
        "followers",
        "gmv_30d_usd",
        "gmv_per_follower",
        "gpm",
        "gmv_per_video",
        "live_share",
        "audio_gmv_share",
    ]
    cols = [c for c in cols if c in df.columns]
    return df.loc[df["tier"] == "Macro", cols].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Interval columns for the Q1-Q5 tables. Kept separate from the base functions
# because sensitivity() and leave_one_out() call those many times.
# ---------------------------------------------------------------------------

CI_COLS = ["ci90_low", "ci90_high"]


def _with_ci(table: pd.DataFrame, intervals: list[tuple[float, float]], decimals: int) -> pd.DataFrame:
    out = table.copy()
    out["ci90_low"] = [lo for lo, _ in intervals]
    out["ci90_high"] = [hi for _, hi in intervals]
    return _round(out, {c: decimals for c in CI_COLS})


def q1_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q1_concentration(sample)

    def top_share(p):
        def stat(d):  # same rule as q1_concentration, written with numpy for speed
            gmv = pd.to_numeric(d["gmv_30d_usd"], errors="coerce").dropna().to_numpy(dtype="float64")
            total = gmv.sum()
            if not len(gmv) or total <= 0:
                return np.nan
            k = max(1, math.ceil(p * len(gmv)))
            return float(np.sort(gmv)[::-1][:k].sum() / total)
        return stat

    return _with_ci(table, [bootstrap_ci(sample, top_share(p), columns=["gmv_30d_usd"]) for p in TOP_SHARES], 3)


def q2_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q2_efficiency(sample)
    intervals = [bootstrap_ci(sample[sample["tier"] == r.tier], _median_of(r.metric), columns=[r.metric]) for r in table.itertuples()]
    return _with_ci(table, intervals, 4)


def q2_tier_ratios(sample: pd.DataFrame) -> pd.DataFrame:
    """Ratio of tier medians, e.g. Nano / Mid, with an interval.

    If the whole interval is above 1 (or below 1), the gap between the two tiers
    holds up across resamples; if it crosses 1, the sample cannot tell them apart.
    """
    pairs = [("Nano", "Micro"), ("Micro", "Mid"), ("Nano", "Mid")]
    rows = []
    for metric in ["gmv_per_follower", "gpm"]:
        for a, b in pairs:
            ga, gb = sample[sample["tier"] == a], sample[sample["tier"] == b]
            ma, mb = describe(ga[metric])["median"], describe(gb[metric])["median"]
            lo, hi = bootstrap_ratio_ci(ga, gb, _median_of(metric), columns=[metric])
            rows.append({"metric": metric, "comparison": f"{a} / {b}",
                         "ratio_of_medians": ma / mb if mb else np.nan,
                         "ci90_low": lo, "ci90_high": hi,
                         "interval_excludes_1": bool(lo > 1 or hi < 1) if not np.isnan(lo) else False})
    return _round(pd.DataFrame(rows), {"ratio_of_medians": 2, "ci90_low": 2, "ci90_high": 2})


def q3_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q3_live_share(sample)

    def pooled(d):
        both = d[["live_gmv_30d_usd", "gmv_30d_usd"]].apply(pd.to_numeric, errors="coerce").dropna()
        total = both["gmv_30d_usd"].sum()
        return both["live_gmv_30d_usd"].sum() / total if total > 0 else np.nan

    intervals = [bootstrap_ci(sample[sample["tier"] == t], pooled, columns=["live_gmv_30d_usd", "gmv_30d_usd"]) for t in table["tier"]]
    return _with_ci(table, intervals, 3)


def q4_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q4_posting(sample)
    intervals = []
    for r in table.itertuples():
        g = sample if r.group == "All main tiers" else sample[sample["tier"] == r.group]
        intervals.append(bootstrap_ci(g, _rho_of(r.x, r.y), columns=[r.x, r.y]))
    return _with_ci(table, intervals, 2)


def q5_bands_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q5_price_bands(sample)
    bands = sample["avg_product_price_usd"].map(price_band)
    intervals = [bootstrap_ci(sample[bands == b], _median_of("gmv_30d_usd"), columns=["gmv_30d_usd"]) for b in table["price_band"]]
    return _with_ci(table, intervals, 0)


def q5_spearman_with_ci(sample: pd.DataFrame) -> pd.DataFrame:
    table = q5_correlations(sample)
    return _with_ci(table, [bootstrap_ci(sample, _rho_of(r.x, r.y), columns=[r.x, r.y]) for r in table.itertuples()], 2)



# ---------------------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------------------


def run_analysis(metrics: pd.DataFrame, screening: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """Return {name: table}. Names ending in '_private' must not be published."""
    sample = main_sample(metrics)
    tables = {
        "q1_concentration": q1_with_ci(sample),
        "q1_concentration_curve": concentration_curve(sample),
        "q2_efficiency_by_tier": q2_with_ci(sample),
        "q2_tier_ratios": q2_tier_ratios(sample),
        "q3_live_share_by_tier": q3_with_ci(sample),
        "q4_posting_spearman": q4_with_ci(sample),
        "q5_gmv_by_price_band": q5_bands_with_ci(sample),
        "q5_spearman": q5_spearman_with_ci(sample),
        "sample_overview": _sample_overview(metrics),
        "robustness_leave_one_out": leave_one_out(sample),
        "pareto_curve_private": pareto_curve(sample),
        "outliers_to_recheck_private": outliers_private(sample),
        "macro_case_study_private": macro_case_study_private(metrics),
    }
    if screening is not None:
        tables["sensitivity_check"] = sensitivity(sample, screening)
    return tables


def _sample_overview(metrics: pd.DataFrame) -> pd.DataFrame:
    counts = metrics["tier"].value_counts()
    rows = [
        {
            "tier": t,
            "n": int(counts.get(t, 0)),
            "in_main_comparison": t in schema.MAIN_TIERS,
        }
        for t in schema.TIER_ORDER
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Q7: content type (hand-labeled audio videos)
# ---------------------------------------------------------------------------

# A type gets medians only if it has enough videos AND enough different creators,
# so one prolific creator cannot stand in for a whole content type. Fixed in advance.
Q7_MIN_VIDEOS = 5
Q7_MIN_CREATORS = 3
Q7_METRICS = ["gmv_per_1k_views", "video_gmv_usd"]


def q7_coverage(labeled: pd.DataFrame) -> pd.DataFrame:
    """How many audio videos were labeled, and why some are left out."""
    usable = labeled[labeled["analyzable"]]
    rows = [
        ("audio_videos_in_sheet", len(labeled)),
        ("not_watchable_or_other", int((~labeled["analyzable"]).sum())),
        ("labeled_and_used", len(usable)),
        ("labeled_low_confidence", int((usable["confidence"] == "low").sum())),
        ("creators_with_used_videos", usable["creator_handle"].nunique()),
    ]
    return pd.DataFrame(rows, columns=["item", "count"])


def q7_excluded_check(labeled: pd.DataFrame) -> pd.DataFrame:
    """Were the videos that could not be watched different? (possible selection bias)"""
    rows = []
    for group, g in [("used", labeled[labeled["analyzable"]]), ("not_watchable_or_other", labeled[~labeled["analyzable"]])]:
        d = describe(g["video_gmv_usd"])
        rows.append({"group": group, "n_videos": d["n"], "median_video_gmv_usd": d["median"],
                     "q25": d["q25"], "q75": d["q75"]})
    return _round(pd.DataFrame(rows), {"median_video_gmv_usd": 1, "q25": 1, "q75": 1})


def q7_type_by_tier(labeled: pd.DataFrame) -> pd.DataFrame:
    """Number of used videos per content type and creator tier (shows type/tier overlap)."""
    usable = labeled[labeled["analyzable"]]
    if "tier" not in usable.columns:
        return pd.DataFrame()
    counts = pd.crosstab(usable["content_type"], usable["tier"].astype(str))
    counts = counts.reindex(columns=[t for t in schema.TIER_ORDER if t in counts.columns], fill_value=0)
    return counts.reset_index()


def q7_content_type(labeled: pd.DataFrame) -> pd.DataFrame:
    """Per content type: counts, and medians/IQR when the group is big enough.

    Also reports the median using only high-confidence labels, as a robustness check.
    """
    usable = labeled[labeled["analyzable"]]
    rows = []
    for ctype, g in usable.groupby("content_type", sort=False):
        n_videos, n_creators = len(g), g["creator_handle"].nunique()
        enough = n_videos >= Q7_MIN_VIDEOS and n_creators >= Q7_MIN_CREATORS
        row = {"content_type": ctype, "n_videos": n_videos, "n_creators": n_creators,
               "n_low_confidence": int((g["confidence"] == "low").sum()), "enough_to_compare": enough}
        high = g[g["confidence"] == "high"]
        for m in Q7_METRICS:
            d = describe(g[m]) if enough else {"median": np.nan, "q25": np.nan, "q75": np.nan}
            row[f"{m}_median"] = d["median"]
            row[f"{m}_q25"] = d["q25"]
            row[f"{m}_q75"] = d["q75"]
            row[f"{m}_median_high_conf_only"] = describe(high[m])["median"] if enough else np.nan
        # Videos from the same creator are not independent, so resample creators, not videos.
        lo, hi = bootstrap_ci(g, _median_of("gmv_per_1k_views"), cluster="creator_handle",
                              columns=["gmv_per_1k_views"]) if enough else (np.nan, np.nan)
        row["gmv_per_1k_views_ci90_low"], row["gmv_per_1k_views_ci90_high"] = lo, hi
        rows.append(row)
    table = pd.DataFrame(rows)
    if table.empty:
        return table
    table = table.sort_values(["enough_to_compare", "n_videos"], ascending=False).reset_index(drop=True)
    return _round(table, {c: 1 for c in table.columns if c.startswith(tuple(Q7_METRICS))})


Q7_REFERENCE_TYPE = "unboxing_review"  # the largest group; other types are compared to it


def q7_ratios(labeled: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Median GMV per 1K views of each comparable type divided by the reference type's, with an interval."""
    usable = labeled[labeled["analyzable"]]
    comparable = table.loc[table["enough_to_compare"], "content_type"].tolist()
    if Q7_REFERENCE_TYPE not in comparable:
        return pd.DataFrame(columns=["comparison", "ratio_of_medians", "ci90_low", "ci90_high", "interval_excludes_1"])
    ref = usable[usable["content_type"] == Q7_REFERENCE_TYPE]
    rows = []
    for ctype in comparable:
        if ctype == Q7_REFERENCE_TYPE:
            continue
        g = usable[usable["content_type"] == ctype]
        med_g, med_ref = describe(g["gmv_per_1k_views"])["median"], describe(ref["gmv_per_1k_views"])["median"]
        lo, hi = bootstrap_ratio_ci(g, ref, _median_of("gmv_per_1k_views"), cluster="creator_handle",
                                    columns=["gmv_per_1k_views"])
        rows.append({"comparison": f"{ctype} / {Q7_REFERENCE_TYPE}", "ratio_of_medians": med_g / med_ref,
                     "ci90_low": lo, "ci90_high": hi,
                     "interval_excludes_1": bool(lo > 1 or hi < 1) if not np.isnan(lo) else False})
    return _round(pd.DataFrame(rows), {"ratio_of_medians": 2, "ci90_low": 2, "ci90_high": 2})


def run_q7(labeled: pd.DataFrame) -> dict[str, pd.DataFrame]:
    table = q7_content_type(labeled)
    return {
        "q7_content_type": table,
        "q7_ratio_vs_unboxing": q7_ratios(labeled, table),
        "q7_type_by_tier": q7_type_by_tier(labeled),
        "q7_excluded_check": q7_excluded_check(labeled),
        "q7_label_coverage": q7_coverage(labeled),
        "q7_labeled_videos_private": labeled,
    }
