"""Tests for src/validate.py: every rule in DEV_GUIDE Phase 1 must be caught."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src import schema
from src.make_synthetic import make_creators, make_videos
from src.validate import ERROR, WARNING, _read_raw, load_and_validate, validate_creators, validate_videos

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 8)


def _as_raw(df: pd.DataFrame) -> pd.DataFrame:
    """Mimic _read_raw: every cell a string, blanks as ''."""
    return df.astype(object).where(df.notna(), "").astype(str).replace({"<NA>": ""})


def _real_rows(n_per_tier: int = 8) -> pd.DataFrame:
    """A clean, 'real-mode' table built from synthetic rows with a real data_source."""
    df = make_creators(seed=1)
    df = df.groupby(df["creator_handle"].str.split("_").str[1]).head(n_per_tier).reset_index(drop=True)
    df["data_source"] = "fastmoss"
    return _as_raw(df)


def _find(result, level=ERROR, column=None, line=None, text=None):
    return [
        i
        for i in result.issues
        if i.level == level
        and (column is None or i.column == column)
        and (line is None or i.line == line)
        and (text is None or text in i.message)
    ]


# --------------------------------------------------------------------------- clean data


def test_clean_real_data_passes():
    result = validate_creators(_real_rows(), today=TODAY)
    assert result.ok, result.report()


def test_synthetic_file_passes_in_synthetic_mode():
    raw = _as_raw(make_creators())
    result = validate_creators(raw, synthetic=True, today=TODAY)
    assert result.ok, result.report()
    assert len(result.data) == 48


# --------------------------------------------------------------------------- individual rules


def test_required_blank_is_error_with_line_number():
    raw = _real_rows()
    raw.loc[3, "gmv_30d_usd"] = ""
    result = validate_creators(raw, today=TODAY)
    assert _find(result, column="gmv_30d_usd", line=5, text="blank")


def test_optional_blank_is_fine_and_becomes_nan():
    raw = _real_rows()
    raw.loc[0, "engagement_rate"] = ""
    result = validate_creators(raw, today=TODAY)
    assert result.ok
    assert pd.isna(result.data.loc[0, "engagement_rate"])


def test_zero_is_kept_as_zero_not_blank():
    raw = _real_rows()
    raw.loc[0, "lives_30d"] = "0"
    result = validate_creators(raw, today=TODAY)
    assert result.data.loc[0, "lives_30d"] == 0


def test_negative_number_is_error():
    raw = _real_rows()
    raw.loc[2, "videos_30d"] = "-3"
    result = validate_creators(raw, today=TODAY)
    assert _find(result, column="videos_30d", line=4, text="negative")


@pytest.mark.parametrize("col", ["engagement_rate", "avg_commission_rate", "audio_gmv_share"])
def test_percentage_gets_hint_and_is_not_converted(col):
    raw = _real_rows()
    raw.loc[1, col] = "15"
    result = validate_creators(raw, today=TODAY)
    issues = _find(result, column=col, line=3)
    assert issues and "0.15" in issues[0].message
    assert result.data.loc[1, col] == 15  # NOT silently converted


def test_fraction_above_100_has_no_percent_hint():
    raw = _real_rows()
    raw.loc[1, "avg_commission_rate"] = "250"
    issues = _find(validate_creators(raw, today=TODAY), column="avg_commission_rate")
    assert issues and "percentage" not in issues[0].message


def test_split_within_5_percent_is_ok():
    raw = _real_rows()
    raw.loc[0, ["gmv_30d_usd", "video_gmv_30d_usd", "live_gmv_30d_usd"]] = ["1000", "600", "440"]  # 4% over
    assert validate_creators(raw, today=TODAY).ok


def test_split_more_than_5_percent_over_is_error():
    raw = _real_rows()
    raw.loc[0, ["gmv_30d_usd", "video_gmv_30d_usd", "live_gmv_30d_usd"]] = ["1000", "700", "400"]  # 10% over
    result = validate_creators(raw, today=TODAY)
    assert _find(result, line=2, text="more than 5%")


def test_split_with_one_part_missing_still_checked():
    raw = _real_rows()
    raw.loc[0, ["gmv_30d_usd", "video_gmv_30d_usd", "live_gmv_30d_usd"]] = ["1000", "1200", ""]
    assert _find(validate_creators(raw, today=TODAY), line=2, text="more than 5%")


def test_duplicate_handle_case_and_at_sign():
    raw = _real_rows()
    raw.loc[5, "creator_handle"] = "@" + raw.loc[0, "creator_handle"].upper()
    result = validate_creators(raw, today=TODAY)
    issues = _find(result, column="creator_handle", line=7, text="duplicate of line 2")
    assert issues


def test_tier_below_8_warns():
    raw = _real_rows(n_per_tier=8)
    raw = raw[~raw["creator_handle"].str.startswith("synthetic_micro")].reset_index(drop=True)
    result = validate_creators(raw, today=TODAY)
    assert result.ok  # a warning, not an error
    assert _find(result, level=WARNING, column="tier", text="Micro tier has only 0")
    assert not _find(result, level=WARNING, column="tier", text="Nano tier")


def test_macro_warning_mentions_case_study():
    raw = _real_rows()
    raw = raw[~raw["creator_handle"].str.startswith("synthetic_macro")].reset_index(drop=True)
    issues = _find(validate_creators(raw, today=TODAY), level=WARNING, text="Macro tier")
    assert issues and "case-study" in issues[0].message


def test_non_numeric_gets_specific_hint():
    raw = _real_rows()
    raw.loc[0, "followers"] = "12.5K"
    raw.loc[1, "gmv_30d_usd"] = "$1,200"
    raw.loc[2, "engagement_rate"] = "5%"
    result = validate_creators(raw, today=TODAY)
    assert "abbreviation" in _find(result, column="followers", line=2)[0].message
    assert "$" in _find(result, column="gmv_30d_usd", line=3)[0].message
    assert "% sign" in _find(result, column="engagement_rate", line=4)[0].message


def test_whole_number_columns_reject_decimals():
    raw = _real_rows()
    raw.loc[0, "videos_30d"] = "3.5"
    assert _find(validate_creators(raw, today=TODAY), column="videos_30d", text="whole number")


def test_bad_enum_values_and_case_hint():
    raw = _real_rows()
    raw.loc[0, "main_content_type"] = "Video"
    raw.loc[1, "seller_origin"] = "overseas"
    result = validate_creators(raw, today=TODAY)
    assert "lowercase" in _find(result, column="main_content_type", line=2)[0].message
    assert _find(result, column="seller_origin", line=3)


def test_bad_and_future_dates():
    raw = _real_rows()
    raw.loc[0, "collected_date"] = "2026/12/05"
    raw.loc[1, "collected_date"] = "2026-02-30"
    raw.loc[2, "collected_date"] = "2027-01-01"
    result = validate_creators(raw, today=TODAY)
    assert _find(result, column="collected_date", line=2, text="YYYY-MM-DD")
    assert _find(result, column="collected_date", line=3, text="real calendar date")
    assert _find(result, column="collected_date", line=4, text="future")


def test_missing_column_is_error():
    raw = _real_rows().drop(columns=["videos_30d"])
    assert _find(validate_creators(raw, today=TODAY), column="videos_30d", text="missing")


def test_synthetic_rows_rejected_in_real_mode():
    raw = _as_raw(make_creators())
    result = validate_creators(raw, synthetic=False, today=TODAY)
    assert _find(result, column="data_source", text="synthetic")


def test_real_rows_rejected_in_synthetic_mode():
    raw = _real_rows()
    assert _find(validate_creators(raw, synthetic=True, today=TODAY), column="data_source")


def test_below_1000_followers_warns():
    raw = _real_rows()
    raw.loc[0, "followers"] = "800"
    result = validate_creators(raw, today=TODAY)
    assert _find(result, level=WARNING, column="followers", line=2)
    assert pd.isna(result.data.loc[0, "tier"])


# --------------------------------------------------------------------------- the bad fixture file


def test_bad_fixture_file_catches_every_planted_error():
    result = load_and_validate(FIXTURES / "bad_creators.csv")
    errors = result.errors
    lines_with_errors = {i.line for i in errors}
    # line 2 is the only clean row
    assert 2 not in lines_with_errors
    assert {3, 4, 5, 6, 7, 8, 9}.issubset(lines_with_errors)
    assert _find(result, column="creator_handle", line=3, text="blank")
    assert _find(result, column="gmv_30d_usd", line=4, text="negative")
    assert _find(result, column="avg_commission_rate", line=5, text="0.15")
    assert _find(result, line=6, text="more than 5%")
    assert _find(result, column="creator_handle", line=7, text="duplicate")
    assert _find(result, column="followers", line=8, text="abbreviation")
    for col in ["main_content_type", "seller_origin", "data_source", "collected_date"]:
        assert _find(result, column=col, line=9), col


def test_read_raw_keeps_blanks_as_empty_strings():
    raw = _read_raw(FIXTURES / "bad_creators.csv")
    assert raw.loc[1, "live_gmv_30d_usd"] == ""


# --------------------------------------------------------------------------- videos file


def _videos_raw():
    creators = make_creators()
    return creators, _as_raw(make_videos(creators))


def test_synthetic_videos_pass():
    creators, raw = _videos_raw()
    handles = set(creators["creator_handle"])
    assert validate_videos(raw, creator_handles=handles, synthetic=True, today=TODAY).ok


def test_video_unknown_creator_and_duplicate_rank():
    creators, raw = _videos_raw()
    raw.loc[0, "creator_handle"] = "someone_else"
    raw.loc[2, "video_rank"] = raw.loc[1, "video_rank"]
    handles = set(creators["creator_handle"])
    result = validate_videos(raw, creator_handles=handles, synthetic=True, today=TODAY)
    assert _find(result, column="creator_handle", line=2, text="not in the creators file")
    assert _find(result, column="video_rank", line=4, text="already has")


# --------------------------------------------------------------------------- tiers


@pytest.mark.parametrize(
    "followers,tier",
    [
        (999, None),
        (1_000, "Nano"),
        (9_999, "Nano"),
        (10_000, "Micro"),
        (99_999, "Micro"),
        (100_000, "Mid"),
        (999_999, "Mid"),
        (1_000_000, "Macro"),
        (None, None),
        (float("nan"), None),
    ],
)
def test_assign_tier_boundaries(followers, tier):
    assert schema.assign_tier(followers) == tier


# --------------------------------------------------------------------------- rules added after the first real-data run


def test_audio_share_slightly_above_1_is_warning_not_error():
    raw = _real_rows()
    raw.loc[0, "audio_gmv_share"] = "1.006"
    result = validate_creators(raw, today=TODAY)
    assert result.ok
    assert _find(result, level=WARNING, column="audio_gmv_share", line=2, text="rounding")
    assert result.data.loc[0, "audio_gmv_share"] == pytest.approx(1.006)  # kept as-is


def test_audio_share_clearly_above_1_is_still_error():
    raw = _real_rows()
    raw.loc[0, "audio_gmv_share"] = "1.2"
    assert _find(validate_creators(raw, today=TODAY), column="audio_gmv_share", line=2)


def test_commission_slightly_above_1_is_still_error():
    raw = _real_rows()
    raw.loc[0, "avg_commission_rate"] = "1.01"
    assert _find(validate_creators(raw, today=TODAY), column="avg_commission_rate", line=2)


def test_fastmoss_extra_columns_are_known_and_parsed():
    raw = _real_rows()
    raw["fm_rank_in_tier"] = "3"
    raw["shoppable_videos_fm"] = "12"
    raw["fm_video_gpm_low_usd"] = "1.5"
    raw["fm_video_gpm_high_usd"] = "3.0"
    result = validate_creators(raw, today=TODAY)
    assert result.ok and not _find(result, level=WARNING, text="unexpected column")
    assert result.data.loc[0, "fm_video_gpm_high_usd"] == 3.0


def test_fastmoss_extras_may_be_absent():
    assert not _find(validate_creators(_real_rows(), today=TODAY), text="missing")


def test_gpm_low_above_high_is_error():
    raw = _real_rows()
    raw["fm_video_gpm_low_usd"] = "1"
    raw["fm_video_gpm_high_usd"] = "2"
    raw.loc[0, ["fm_video_gpm_low_usd", "fm_video_gpm_high_usd"]] = ["5", "2"]
    assert _find(validate_creators(raw, today=TODAY), line=2, text="greater than GPM high")


def test_blank_video_title_is_warning():
    creators, raw = _videos_raw()
    raw.loc[0, "video_title"] = ""
    result = validate_videos(raw, creator_handles=set(creators["creator_handle"]), synthetic=True, today=TODAY)
    assert result.ok
    assert _find(result, level=WARNING, column="video_title", line=2, text="left out")


def test_product_columns_optional_and_checked():
    creators, raw = _videos_raw()
    handles = set(creators["creator_handle"])
    # absent: fine
    assert validate_videos(raw, creator_handles=handles, synthetic=True, today=TODAY).ok
    # present with a bad value: error
    raw["product_name"] = "test product"
    raw["product_is_audio"] = "yes"
    raw.loc[0, "product_is_audio"] = "maybe"
    result = validate_videos(raw, creator_handles=handles, synthetic=True, today=TODAY)
    assert _find(result, column="product_is_audio", line=2)
    assert len(result.errors) == 1
