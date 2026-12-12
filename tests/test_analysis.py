"""Tests for src/analysis.py and the run_all pipeline."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_all
from src import analysis
from src.make_synthetic import make_creators
from src.metrics import add_metrics


def _df(gmv, tiers=None, **cols):
    n = len(gmv)
    data = {"creator_handle": [f"c{i}" for i in range(n)], "gmv_30d_usd": gmv,
            "tier": tiers or ["Nano"] * n}
    data.update(cols)
    return pd.DataFrame(data)


def test_q1_known_values():
    # 10 creators: one has 910, nine have 10 each -> total 1000
    table = analysis.q1_concentration(_df([910] + [10] * 9))
    top10 = table.loc[table.top_pct_of_creators == 10].iloc[0]
    assert top10.n_creators == 1 and top10.gmv_share == pytest.approx(0.91)
    top50 = table.loc[table.top_pct_of_creators == 50].iloc[0]
    assert top50.n_creators == 5 and top50.gmv_share == pytest.approx(0.95)


def test_q1_rounds_up_creator_count():
    table = analysis.q1_concentration(_df([5, 4, 3, 2, 1, 1, 1]))  # 20% of 7 = 1.4 -> 2
    assert table.loc[table.top_pct_of_creators == 20, "n_creators"].iloc[0] == 2


def test_q1_overlap_with_follower_top():
    # top 2 by GMV: c0, c1; top 2 by followers: c1, c2 -> overlap 1
    df = _df([100, 90, 5, 1, 1, 1, 1, 1, 1, 1], followers=[10, 900, 1000, 1, 1, 1, 1, 1, 1, 1])
    table = analysis.q1_concentration(df)
    assert table.loc[table.top_pct_of_creators == 20, "n_also_top_by_followers"].iloc[0] == 1
    assert math.isnan(analysis.q1_concentration(_df([5, 4, 3])).n_also_top_by_followers.iloc[0])


def test_describe_uses_median_and_ignores_nan():
    d = analysis.describe(pd.Series([1, 2, 3, 100, np.nan]))
    assert d["n"] == 4 and d["median"] == 2.5


def test_spearman_needs_enough_rows():
    small = analysis.spearman(pd.Series([1, 2, 3]), pd.Series([3, 2, 1]))
    assert small["n"] == 3 and math.isnan(small["spearman_rho"])
    ok = analysis.spearman(pd.Series([1, 2, 3, 4, 5]), pd.Series([10, 20, 30, 40, 50]))
    assert ok["spearman_rho"] == pytest.approx(1.0)


def test_spearman_drops_missing_pairs():
    r = analysis.spearman(pd.Series([1, 2, 3, 4, 5, np.nan]), pd.Series([5, 4, 3, 2, 1, 9]))
    assert r["n"] == 5 and r["spearman_rho"] == pytest.approx(-1.0)


@pytest.mark.parametrize("price,band", [(0, "<$25"), (24.99, "<$25"), (25, "$25-49"), (50, "$50-99"),
                                        (99.99, "$50-99"), (100, "$100+"), (np.nan, None)])
def test_price_band_boundaries(price, band):
    assert analysis.price_band(price) == band


def test_main_sample_excludes_macro():
    df = _df([1, 2, 3], tiers=["Nano", "Mid", "Macro"])
    assert list(analysis.main_sample(df)["tier"]) == ["Nano", "Mid"]


def test_q3_pooled_share():
    df = _df([100, 100], tiers=["Nano", "Nano"], live_gmv_30d_usd=[50, 0], live_share=[0.5, 0.0],
             main_content_type=["mixed", "video"])
    row = analysis.q3_live_share(df).set_index("tier").loc["Nano"]
    assert row.pooled_live_gmv_share == pytest.approx(0.25)
    assert row.n_with_any_live_gmv == 1 and row.n_video_led == 1 and row.n_mixed == 1


def test_outlier_flags_extreme_value():
    gmv = [1000, 1100, 900, 1050, 950, 1000, 1_000_000]
    df = _df(gmv, tiers=["Nano"] * 7)
    out = analysis.outliers_private(df)
    assert list(out["creator_handle"]) == ["c6"]
    assert out["reason"].iloc[0] == "far above tier range"


def test_public_tables_have_no_handles():
    metrics = add_metrics(make_creators())
    tables = analysis.run_analysis(metrics)
    for name, table in tables.items():
        if not name.endswith("_private"):
            assert "creator_handle" not in table.columns, name


def test_sensitivity_runs_on_screening_format():
    metrics = add_metrics(make_creators())
    scr = pd.DataFrame({"tier": "nano", "rank": range(10), "creator_handle": [f"s{i}" for i in range(10)],
                        "followers": [5000] * 10, "audio_gmv_28d_usd": [100] * 10,
                        "total_gmv_28d_usd": [200] * 10, "audio_gmv_share": [0.3, 0.6] * 5})
    table = analysis.sensitivity(analysis.main_sample(metrics), scr)
    assert list(table["n"]) == [36, 5, 10]


def test_run_all_synthetic_writes_only_to_synthetic_folder(tmp_path, monkeypatch):
    data = tmp_path / "synthetic_creators.csv"
    make_creators().to_csv(data, index=False)
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    assert run_all.main(["--data", str(data), "--synthetic"]) == 0
    figures = list((tmp_path / "reports" / "_synthetic" / "figures").glob("*.png"))
    assert len(figures) == 5
    assert not (tmp_path / "reports" / "figures").exists()
    assert (tmp_path / "reports" / "_synthetic" / "summary_tables" / "q1_concentration.csv").exists()


def test_run_all_refuses_synthetic_data_in_real_mode(tmp_path, monkeypatch):
    data = tmp_path / "synthetic_creators.csv"
    make_creators().to_csv(data, index=False)
    monkeypatch.setattr(run_all, "ROOT", tmp_path)
    assert run_all.main(["--data", str(data)]) == 1
    assert not (tmp_path / "reports").exists()


def test_q3_share_without_top_live_seller():
    df = _df([100, 100, 100], tiers=["Nano"] * 3, live_gmv_30d_usd=[90, 10, 0],
             live_share=[0.9, 0.1, 0.0], main_content_type=["live", "video", "video"])
    row = analysis.q3_live_share(df).set_index("tier").loc["Nano"]
    assert row.pooled_live_gmv_share == pytest.approx(round(100 / 300, 3))
    assert row.pooled_share_excl_top_live_seller == pytest.approx(0.05)  # 10 / 200


def test_q3_excl_is_nan_when_no_live():
    df = _df([100, 100], tiers=["Nano"] * 2, live_gmv_30d_usd=[0, 0], live_share=[0, 0],
             main_content_type=["video", "video"])
    assert math.isnan(analysis.q3_live_share(df).set_index("tier").loc["Nano"].pooled_share_excl_top_live_seller)


def test_leave_one_out_range_contains_full_value_and_shows_influence():
    sample = analysis.main_sample(add_metrics(make_creators()))
    table = analysis.leave_one_out(sample).set_index("result")
    # A median always stays between the leave-one-out medians.
    # (Q1 need not: dropping a creator changes how many make up the "top 20%".)
    row = table.loc["Q2 median GMV per follower: Nano"]
    assert row.min_dropping_one <= row.full_sample <= row.max_dropping_one
    assert row.n_full == 36
    assert "creator_handle" not in table.reset_index().columns
