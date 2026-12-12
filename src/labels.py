"""Read Brett's hand labels (Q7) and join them to the per-video data.

The labeling sheet is built by src/make_labeling_sheet.py and filled in by hand
(the person watches each video; GMV and views are hidden while labeling).

Rules:
- content_type must be one of the predefined types; anything else is an error.
- "other" is kept in the data but excluded from the Q7 comparison. In this sample
  every "other" is a video that could no longer be watched.
- No label is ever guessed or filled in by code.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.make_labeling_sheet import CONFIDENCE, CONTENT_TYPES
from src.metrics import safe_divide

CONTENT_TYPE_NAMES = [name for name, _, _ in CONTENT_TYPES]
EXCLUDED_TYPES = {"other"}
LABEL_COLUMNS = ["label_id", "creator_handle", "video_rank", "content_type", "confidence", "notes"]


def load_labels(path: Path | str) -> pd.DataFrame:
    """Read the Label tab and check every value. Raises ValueError on problems."""
    raw = pd.read_excel(path, sheet_name="Label", dtype=str)
    missing = [c for c in LABEL_COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError(f"Label sheet is missing columns: {missing}")
    df = raw[LABEL_COLUMNS].copy()
    for col in ["content_type", "confidence", "notes"]:
        df[col] = df[col].fillna("").str.strip()
    df["content_type"] = df["content_type"].str.lower()
    df["confidence"] = df["confidence"].str.lower()
    df["video_rank"] = pd.to_numeric(df["video_rank"], errors="raise").astype(int)

    problems = []
    for row in df.itertuples(index=False):
        if row.content_type == "":
            problems.append(f"{row.label_id}: content_type is blank")
        elif row.content_type not in CONTENT_TYPE_NAMES:
            problems.append(f"{row.label_id}: unknown content_type '{row.content_type}'")
        if row.confidence and row.confidence not in CONFIDENCE:
            problems.append(f"{row.label_id}: unknown confidence '{row.confidence}'")
        if row.content_type not in EXCLUDED_TYPES and row.content_type and not row.confidence:
            problems.append(f"{row.label_id}: confidence is blank")
    if df.duplicated(["creator_handle", "video_rank"]).any():
        problems.append("duplicate (creator_handle, video_rank) rows")
    if problems:
        raise ValueError("Label sheet problems:\n  " + "\n  ".join(problems))
    return df


def join_labels(labels: pd.DataFrame, videos: pd.DataFrame) -> pd.DataFrame:
    """Attach GMV and views to each label and compute GMV per 1K views."""
    v = videos.copy()
    v["video_rank"] = pd.to_numeric(v["video_rank"], errors="coerce").astype("Int64")
    lab = labels.copy()
    lab["video_rank"] = lab["video_rank"].astype("Int64")
    out = lab.merge(
        v[["creator_handle", "video_rank", "video_gmv_usd", "video_views", "posted_date"]],
        on=["creator_handle", "video_rank"], how="left", validate="one_to_one", indicator=True,
    )
    unmatched = out[out["_merge"] != "both"]
    if not unmatched.empty:
        raise ValueError(f"{len(unmatched)} label(s) have no matching video: "
                         f"{unmatched['label_id'].tolist()}")
    out = out.drop(columns="_merge")
    out["video_gmv_usd"] = pd.to_numeric(out["video_gmv_usd"], errors="coerce")
    out["video_views"] = pd.to_numeric(out["video_views"], errors="coerce")
    out["gmv_per_1k_views"] = safe_divide(out["video_gmv_usd"], out["video_views"]).to_numpy() * 1000
    out["analyzable"] = ~out["content_type"].isin(EXCLUDED_TYPES)
    return out
