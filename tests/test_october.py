import math

import pytest

from src.october_check import parse_num


@pytest.mark.parametrize("text, expected", [
    ("$12.9K", 12900.0),
    ("$0", 0.0),
    ("-33", -33.0),
    ("13.0M", 13_000_000.0),
    ("$1,064.50", 1064.5),
    ("361", 361.0),
])
def test_parse_num(text, expected):
    assert parse_num(text) == pytest.approx(expected)


@pytest.mark.parametrize("text", [None, "", "-"])
def test_parse_num_missing_stays_blank(text):
    # missing values stay blank (NaN), never 0
    assert math.isnan(parse_num(text))


# --- October-list pool (src/october_pool.py). SYNTHETIC test data only. ---
import json

import numpy as np
import pandas as pd

from src import october_pool


def _synthetic_pool_file(tmp_path):
    raw = {
        "window": "2026-10-01~2026-10-28",
        "audio_pool": {"Nano": {"1": [
            {"rank": "1", "creator": "Synthetic A @syn_a", "units": "10", "gmv": "$600", "followers": "5.0K"},
            {"rank": "2", "creator": "Synthetic B @syn_b", "units": "5", "gmv": "$100", "followers": "800"},
            {"rank": "3", "creator": "Synthetic C @syn_c", "units": "5", "gmv": "$100", "followers": "2.0K"},
        ]}},
        "all_cat": {"syn_a": {"match": {"gmv": "$1.0K", "units": "20"}},
                    "syn_b": {"match": {"gmv": "$100", "units": "5"}},
                    "syn_c": {"match": None}},
    }
    f = tmp_path / "pool.json"
    f.write_text(json.dumps(raw))
    return f


def test_load_pool_share_tier_and_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(october_pool, "POOL_FILE", _synthetic_pool_file(tmp_path))
    pool = october_pool.load_pool().set_index("creator_handle")
    assert pool.loc["syn_a", "audio_gmv_share"] == pytest.approx(0.6)
    assert pool.loc["syn_a", "tier"] == "Nano"
    assert pool.loc["syn_b", "tier"] is None or pd.isna(pool.loc["syn_b", "tier"])  # under 1K: no tier
    # no all-category match: GMV and share stay blank, never 0
    assert np.isnan(pool.loc["syn_c", "gmv_30d_usd"])
    assert np.isnan(pool.loc["syn_c", "audio_gmv_share"])


def test_summary_row_blanks_tiers_with_one_creator():
    # SYNTHETIC: 3 Nano, 3 Micro, 1 Mid
    d = pd.DataFrame({
        "creator_handle": [f"syn_{i}" for i in range(7)],
        "tier": ["Nano"] * 3 + ["Micro"] * 3 + ["Mid"],
        "followers": [5e3, 6e3, 7e3, 2e4, 3e4, 4e4, 2e5],
        "gmv_30d_usd": [500.0, 900.0, 1400.0, 800.0, 900.0, 1200.0, 100.0],
    })
    d["gmv_per_follower"] = d["gmv_30d_usd"] / d["followers"]
    d["gpm"] = np.nan
    row = october_pool._summary_row("synthetic", d, "Oct 1-28")
    assert row["n_Mid"] == 1
    assert np.isnan(row["median_gmv_per_follower_Mid"])
    assert np.isnan(row["nano_to_mid_ratio"]) and np.isnan(row["nano_to_mid_ci90_low"])
    assert not np.isnan(row["nano_to_micro_ratio"])
