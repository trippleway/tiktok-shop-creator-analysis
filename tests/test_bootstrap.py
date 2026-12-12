"""Tests for the bootstrap intervals (precision of each number, not significance tests)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src import analysis


def _vals(values, **extra):
    return pd.DataFrame({"v": values, **extra})


def test_interval_contains_median_and_is_reproducible():
    df = _vals(np.arange(1, 41, dtype=float))
    lo, hi = analysis.bootstrap_ci(df, analysis._median_of("v"))
    assert lo < 20.5 < hi
    assert (lo, hi) == analysis.bootstrap_ci(df, analysis._median_of("v"))  # fixed seed


def test_constant_data_gives_zero_width_interval():
    lo, hi = analysis.bootstrap_ci(_vals([5.0] * 10), analysis._median_of("v"))
    assert lo == hi == 5.0


def test_too_few_rows_gives_no_interval():
    assert all(np.isnan(analysis.bootstrap_ci(_vals([1.0]), analysis._median_of("v"))))


def test_more_data_gives_narrower_interval():
    rng = np.random.default_rng(0)
    small = _vals(rng.lognormal(size=12))
    big = _vals(rng.lognormal(size=200))
    w_small = np.diff(analysis.bootstrap_ci(small, analysis._median_of("v")))[0]
    w_big = np.diff(analysis.bootstrap_ci(big, analysis._median_of("v")))[0]
    assert w_big < w_small


def test_cluster_bootstrap_is_wider_when_videos_of_one_creator_move_together():
    # 6 creators, 5 near-identical videos each: resampling videos overstates precision.
    rng = np.random.default_rng(1)
    level = rng.lognormal(size=6)
    df = pd.DataFrame({"creator_handle": np.repeat([f"c{i}" for i in range(6)], 5),
                       "v": np.repeat(level, 5) * rng.uniform(0.99, 1.01, 30)})
    naive = np.diff(analysis.bootstrap_ci(df, analysis._median_of("v")))[0]
    clustered = np.diff(analysis.bootstrap_ci(df, analysis._median_of("v"), cluster="creator_handle"))[0]
    assert clustered > naive


def test_ratio_interval_excludes_1_for_clearly_different_groups():
    a, b = _vals(np.linspace(90, 110, 20)), _vals(np.linspace(9, 11, 20))
    lo, hi = analysis.bootstrap_ratio_ci(a, b, analysis._median_of("v"))
    assert 8 < lo and hi < 12


def test_rho_fast_path_matches_spearman():
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"x": rng.normal(size=30), "y": rng.normal(size=30)})
    df.loc[3, "x"] = np.nan
    assert analysis._rho_of("x", "y")(df) == pytest.approx(analysis.spearman(df["x"], df["y"])["spearman_rho"])


def test_q1_fast_path_matches_q1_concentration():
    df = pd.DataFrame({"gmv_30d_usd": [910] + [10] * 9 + [np.nan], "tier": ["Nano"] * 11})
    table = analysis.q1_with_ci(df)
    assert set(analysis.CI_COLS) <= set(table.columns)
    assert (table["ci90_low"] <= table["gmv_share"]).all() and (table["gmv_share"] <= table["ci90_high"]).all()


def test_tier_ratio_table_flags_intervals():
    df = pd.DataFrame({
        "tier": ["Nano"] * 10 + ["Micro"] * 10 + ["Mid"] * 10,
        "gmv_per_follower": list(np.linspace(9, 11, 10)) + list(np.linspace(0.9, 1.1, 10)) + list(np.linspace(0.09, 0.11, 10)),
        "gpm": list(np.linspace(40, 60, 10)) * 3,
    })
    t = analysis.q2_tier_ratios(df).set_index(["metric", "comparison"])
    assert t.loc[("gmv_per_follower", "Nano / Mid"), "interval_excludes_1"]
    assert not t.loc[("gpm", "Nano / Mid"), "interval_excludes_1"]
