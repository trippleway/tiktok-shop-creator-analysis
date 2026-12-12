"""Tests for src/metrics.py: zero denominators, missing values, tier boundaries, GPM source."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from src.make_synthetic import make_creators
from src.metrics import GPM_FROM_FASTMOSS, GPM_FROM_VIEWS, add_metrics, safe_divide


def _row(**overrides) -> pd.DataFrame:
    base = {
        "creator_handle": "a",
        "followers": 20_000.0,
        "gmv_30d_usd": 1_000.0,
        "video_gmv_30d_usd": 800.0,
        "live_gmv_30d_usd": 200.0,
        "items_sold_30d": 40.0,
        "videos_30d": 10.0,
        "total_video_views_30d": 100_000.0,
    }
    base.update(overrides)
    return pd.DataFrame([base])


# --------------------------------------------------------------------------- safe_divide


def test_safe_divide_normal_zero_and_missing():
    result = safe_divide([10, 10, np.nan, 10], [2, 0, 5, np.nan])
    assert result[0] == 5
    assert result[1:].isna().all()


def test_safe_divide_zero_numerator_is_zero_not_nan():
    assert safe_divide([0], [5])[0] == 0


# --------------------------------------------------------------------------- each metric


def test_all_metrics_on_a_complete_row():
    m = add_metrics(_row()).iloc[0]
    assert m["tier"] == "Micro"
    assert m["gpm"] == pytest.approx(8.0)  # 800 / (100000/1000)
    assert m["gpm_source"] == GPM_FROM_VIEWS
    assert m["gmv_per_follower"] == pytest.approx(0.05)
    assert m["gmv_per_video"] == pytest.approx(80.0)
    assert m["live_share"] == pytest.approx(0.2)
    assert m["aov"] == pytest.approx(25.0)


@pytest.mark.parametrize(
    "column,metric",
    [
        ("total_video_views_30d", "gpm"),
        ("followers", "gmv_per_follower"),
        ("videos_30d", "gmv_per_video"),
        ("gmv_30d_usd", "live_share"),
        ("items_sold_30d", "aov"),
    ],
)
@pytest.mark.parametrize("bad", [0.0, np.nan])
def test_zero_or_missing_denominator_gives_nan(column, metric, bad):
    m = add_metrics(_row(**{column: bad})).iloc[0]
    assert math.isnan(m[metric])


@pytest.mark.parametrize(
    "column,metric",
    [
        ("video_gmv_30d_usd", "gmv_per_video"),
        ("live_gmv_30d_usd", "live_share"),
        ("gmv_30d_usd", "aov"),
    ],
)
def test_missing_numerator_gives_nan(column, metric):
    m = add_metrics(_row(**{column: np.nan})).iloc[0]
    assert math.isnan(m[metric])


def test_true_zero_live_gmv_gives_zero_share():
    assert add_metrics(_row(live_gmv_30d_usd=0.0)).iloc[0]["live_share"] == 0


def test_missing_columns_do_not_raise():
    df = pd.DataFrame([{"creator_handle": "a", "followers": 5_000.0, "gmv_30d_usd": 100.0}])
    m = add_metrics(df).iloc[0]
    assert m["tier"] == "Nano"
    for col in ["gpm", "gmv_per_video", "live_share", "aov"]:
        assert math.isnan(m[col])


# --------------------------------------------------------------------------- GPM fallback


def test_gpm_uses_fastmoss_midpoint_when_views_missing():
    df = _row(total_video_views_30d=np.nan, fm_video_gpm_low_usd=2.0, fm_video_gpm_high_usd=6.0)
    m = add_metrics(df).iloc[0]
    assert m["gpm"] == pytest.approx(4.0)
    assert m["gpm_low"] == 2.0 and m["gpm_high"] == 6.0
    assert m["gpm_source"] == GPM_FROM_FASTMOSS


def test_gpm_prefers_views_when_both_available():
    df = _row(fm_video_gpm_low_usd=2.0, fm_video_gpm_high_usd=6.0)
    m = add_metrics(df).iloc[0]
    assert m["gpm"] == pytest.approx(8.0)
    assert m["gpm_source"] == GPM_FROM_VIEWS
    assert math.isnan(m["gpm_low"])


def test_gpm_nan_when_range_incomplete_and_no_views():
    df = _row(total_video_views_30d=np.nan, fm_video_gpm_low_usd=2.0, fm_video_gpm_high_usd=np.nan)
    m = add_metrics(df).iloc[0]
    assert math.isnan(m["gpm"]) and pd.isna(m["gpm_source"])


# --------------------------------------------------------------------------- tiers


@pytest.mark.parametrize(
    "followers,tier",
    [(999, None), (1_000, "Nano"), (9_999, "Nano"), (10_000, "Micro"), (100_000, "Mid"), (1_000_000, "Macro")],
)
def test_tier_boundaries(followers, tier):
    result = add_metrics(_row(followers=float(followers))).iloc[0]["tier"]
    if tier is None:
        assert pd.isna(result)
    else:
        assert result == tier


def test_tier_is_ordered_category():
    m = add_metrics(_row())
    assert list(m["tier"].cat.categories) == ["Nano", "Micro", "Mid", "Macro"]


# --------------------------------------------------------------------------- whole synthetic table


def test_synthetic_table_runs_without_errors():
    df = make_creators()
    m = add_metrics(df)
    assert len(m) == 48
    assert (m["tier"].value_counts() == 12).all()
    assert (m["live_share"].dropna().between(0, 1.05)).all()
    assert not np.isinf(m.select_dtypes("number")).any().any()
