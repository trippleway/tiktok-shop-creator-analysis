"""Derived per-creator metrics (DEV_GUIDE section 3.5).

Rule for every ratio: if the denominator is 0 or missing, or the numerator is
missing, the result is NaN. Never raise, never fill with 0.

Usage:
    python -m src.metrics data/raw/creators.csv            # writes data/processed/creators_metrics.csv
    python -m src.metrics data/sample/synthetic_creators.csv --synthetic
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src import schema
from src.validate import load_and_validate

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SYNTHETIC_DIR = PROJECT_ROOT / "reports" / "_synthetic"

GPM_FROM_VIEWS = "computed_from_views"
GPM_FROM_FASTMOSS = "fastmoss_range_midpoint"

METRIC_COLUMNS = [
    "tier",
    "gpm",
    "gpm_low",
    "gpm_high",
    "gpm_source",
    "gmv_per_follower",
    "gmv_per_video",
    "live_share",
    "aov",
]


def safe_divide(numerator, denominator) -> pd.Series:
    """Element-wise division that returns NaN for a 0/missing denominator or missing numerator."""
    num = pd.to_numeric(pd.Series(numerator), errors="coerce").astype("float64")
    den = pd.to_numeric(pd.Series(denominator), errors="coerce").astype("float64")
    den = den.where(den != 0)  # 0 -> NaN
    return num / den


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    """A column as float, or all-NaN if it does not exist."""
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce").astype("float64")
    return pd.Series(np.nan, index=df.index, dtype="float64")


def add_gpm(df: pd.DataFrame) -> pd.DataFrame:
    """GPM = GMV per 1,000 video views.

    Preferred: computed from video GMV and 28/30-day video views.
    Fallback (FastMoss, where 28-day views are not available): midpoint of the
    tool's "E-com Video GPM" range. `gpm_source` records which one each row used.
    """
    out = df.copy()
    computed = safe_divide(_col(out, "video_gmv_30d_usd"), _col(out, "total_video_views_30d") / 1000)
    low = _col(out, "fm_video_gpm_low_usd")
    high = _col(out, "fm_video_gpm_high_usd")
    midpoint = (low + high) / 2  # NaN if either end is missing

    use_computed = computed.notna()
    use_fm = ~use_computed & midpoint.notna()

    out["gpm"] = np.where(use_computed, computed, midpoint)
    out["gpm_low"] = np.where(use_computed, np.nan, low)
    out["gpm_high"] = np.where(use_computed, np.nan, high)
    out["gpm_source"] = np.select([use_computed, use_fm], [GPM_FROM_VIEWS, GPM_FROM_FASTMOSS], default="")
    out["gpm_source"] = out["gpm_source"].replace("", np.nan)
    return out


def add_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of a validated creators table with all derived metrics added."""
    out = df.copy()
    out["tier"] = _col(out, "followers").map(schema.assign_tier)
    out = add_gpm(out)
    out["gmv_per_follower"] = safe_divide(_col(out, "gmv_30d_usd"), _col(out, "followers"))
    out["gmv_per_video"] = safe_divide(_col(out, "video_gmv_30d_usd"), _col(out, "videos_30d"))
    out["live_share"] = safe_divide(_col(out, "live_gmv_30d_usd"), _col(out, "gmv_30d_usd"))
    out["aov"] = safe_divide(_col(out, "gmv_30d_usd"), _col(out, "items_sold_30d"))
    out["tier"] = pd.Categorical(out["tier"], categories=schema.TIER_ORDER, ordered=True)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the creator CSV and compute derived metrics.")
    parser.add_argument("data", help="path to creators CSV")
    parser.add_argument("--synthetic", action="store_true", help="input is synthetic (dev) data")
    parser.add_argument("--out", type=Path, help="output CSV path (default depends on --synthetic)")
    args = parser.parse_args(argv)

    result = load_and_validate(args.data, synthetic=args.synthetic)
    if not result.ok:
        print(result.report())
        print("\nMetrics were NOT computed because validation failed.")
        return 1

    metrics = add_metrics(result.data)
    default_dir = SYNTHETIC_DIR / "processed" if args.synthetic else PROCESSED_DIR
    out_path = args.out or default_dir / "creators_metrics.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(out_path, index=False)

    label = "SYNTHETIC " if args.synthetic else ""
    print(f"Computed metrics for {len(metrics)} {label}creators -> {out_path}")
    print("\nMissing values per metric (NaN = denominator 0 or input unknown):")
    for col in METRIC_COLUMNS:
        print(f"  {col:<18} {int(metrics[col].isna().sum()):>3} / {len(metrics)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
