"""Tests for Q7: reading hand labels, joining them to videos, and the content-type table."""

from __future__ import annotations

import pandas as pd
import pytest
from openpyxl import Workbook

from src import analysis
from src.labels import join_labels, load_labels

HEADER = ["label_id", "creator_handle", "video_rank", "link", "posted_date", "caption", "product_name",
          "content_type", "confidence", "notes"]


def _sheet(tmp_path, rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Label"
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    path = tmp_path / "labels.xlsx"
    wb.save(path)
    return path


def _row(i, handle, rank, ctype, conf="high", notes=""):
    return [f"V{i:03d}", handle, rank, "Open video", "2026-11-20", "cap", "prod", ctype, conf, notes]


def test_load_labels_normalizes_case_and_spaces(tmp_path):
    df = load_labels(_sheet(tmp_path, [_row(1, "a", 1, " Tutorial_Demo ", "HIGH")]))
    assert df.loc[0, "content_type"] == "tutorial_demo" and df.loc[0, "confidence"] == "high"


@pytest.mark.parametrize("ctype,conf,msg", [
    ("", "high", "blank"),
    ("vlog", "high", "unknown content_type"),
    ("tutorial_demo", "maybe", "unknown confidence"),
    ("tutorial_demo", "", "confidence is blank"),
])
def test_load_labels_rejects_bad_values(tmp_path, ctype, conf, msg):
    with pytest.raises(ValueError, match=msg):
        load_labels(_sheet(tmp_path, [_row(1, "a", 1, ctype, conf)]))


def test_other_needs_no_confidence(tmp_path):
    df = load_labels(_sheet(tmp_path, [_row(1, "a", 1, "other", "", "unavailable")]))
    assert df.loc[0, "content_type"] == "other"


def _videos():
    return pd.DataFrame({"creator_handle": ["a", "a", "b"], "video_rank": ["1", "2", "1"],
                         "video_gmv_usd": ["100", "50", "30"], "video_views": ["2000", "0", ""],
                         "posted_date": ["2026-11-20"] * 3})


def test_join_computes_gmv_per_1k_views_and_keeps_missing_as_nan(tmp_path):
    labels = load_labels(_sheet(tmp_path, [_row(1, "a", 1, "tutorial_demo"), _row(2, "a", 2, "promo_deal"),
                                           _row(3, "b", 1, "other", "")]))
    j = join_labels(labels, _videos())
    assert j.loc[0, "gmv_per_1k_views"] == pytest.approx(50.0)
    assert pd.isna(j.loc[1, "gmv_per_1k_views"])  # 0 views -> NaN, never 0
    assert j["analyzable"].tolist() == [True, True, False]


def test_join_fails_on_label_without_video(tmp_path):
    labels = load_labels(_sheet(tmp_path, [_row(1, "zzz", 1, "tutorial_demo")]))
    with pytest.raises(ValueError, match="no matching video"):
        join_labels(labels, _videos())


def _labeled(spec):
    """spec: list of (content_type, creator, gmv_per_1k, confidence)."""
    return pd.DataFrame({
        "content_type": [s[0] for s in spec], "creator_handle": [s[1] for s in spec],
        "gmv_per_1k_views": [s[2] for s in spec], "video_gmv_usd": [s[2] * 10 for s in spec],
        "confidence": [s[3] for s in spec], "analyzable": [s[0] != "other" for s in spec],
    })


def test_q7_min_group_rule_hides_medians_for_small_groups():
    spec = [("unboxing_review", f"c{i % 3}", v, "high") for i, v in enumerate([10, 20, 30, 40, 50])]
    spec += [("comparison", f"c{i}", 99, "high") for i in range(4)]          # 4 videos: too few
    spec += [("promo_deal", "solo", v, "high") for v in [1, 2, 3, 4, 5, 6]]  # 1 creator: too few
    t = analysis.q7_content_type(_labeled(spec)).set_index("content_type")
    assert t.loc["unboxing_review", "enough_to_compare"]
    assert t.loc["unboxing_review", "gmv_per_1k_views_median"] == 30
    for small in ["comparison", "promo_deal"]:
        assert not t.loc[small, "enough_to_compare"]
        assert pd.isna(t.loc[small, "gmv_per_1k_views_median"])


def test_q7_excludes_other_and_reports_high_confidence_median():
    spec = [("tutorial_demo", f"c{i}", v, c) for i, (v, c) in
            enumerate([(10, "low"), (20, "low"), (30, "high"), (40, "high"), (50, "high")])]
    spec += [("other", "x", 1000, "")]
    labeled = _labeled(spec)
    t = analysis.q7_content_type(labeled)
    assert "other" not in t["content_type"].tolist()
    row = t.iloc[0]
    assert row.gmv_per_1k_views_median == 30 and row.gmv_per_1k_views_median_high_conf_only == 40
    assert row.n_low_confidence == 2
    cov = analysis.q7_coverage(labeled).set_index("item")["count"]
    assert cov["not_watchable_or_other"] == 1 and cov["labeled_and_used"] == 5
