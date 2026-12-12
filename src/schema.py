"""Column definitions and tier boundaries shared by validation, metrics and analysis.

Keep this file in sync with DEV_GUIDE.md section 3.4 (data dictionary).
"""

from __future__ import annotations

import math

# ---------------------------------------------------------------------------
# creators.csv
# ---------------------------------------------------------------------------

CREATOR_COLUMNS: list[str] = [
    "creator_handle",
    "category",
    "followers",
    "gmv_30d_usd",
    "video_gmv_30d_usd",
    "live_gmv_30d_usd",
    "items_sold_30d",
    "videos_30d",
    "lives_30d",
    "total_video_views_30d",
    "engagement_rate",
    "avg_product_price_usd",
    "avg_commission_rate",
    "main_content_type",
    "audio_gmv_share",
    "seller_origin",
    "data_source",
    "collected_date",
    "notes",
    # Optional FastMoss-specific extras (see collection_log.md section 4).
    "fm_rank_in_tier",
    "shoppable_videos_fm",
    "fm_video_gpm_low_usd",
    "fm_video_gpm_high_usd",
]

# Extras may be absent (e.g. data from another tool) without an error.
CREATOR_OPTIONAL_COLUMNS: set[str] = {
    "fm_rank_in_tier",
    "shoppable_videos_fm",
    "fm_video_gpm_low_usd",
    "fm_video_gpm_high_usd",
}

CREATOR_REQUIRED: list[str] = [
    "creator_handle",
    "category",
    "followers",
    "gmv_30d_usd",
    "videos_30d",
    "lives_30d",
    "main_content_type",
    "data_source",
    "collected_date",
]

# Numeric columns that must be whole numbers.
CREATOR_INT_COLUMNS: list[str] = [
    "followers",
    "items_sold_30d",
    "videos_30d",
    "lives_30d",
    "total_video_views_30d",
    "fm_rank_in_tier",
    "shoppable_videos_fm",
]

# Numeric columns that may have decimals.
CREATOR_FLOAT_COLUMNS: list[str] = [
    "gmv_30d_usd",
    "video_gmv_30d_usd",
    "live_gmv_30d_usd",
    "engagement_rate",
    "avg_product_price_usd",
    "avg_commission_rate",
    "audio_gmv_share",
    "fm_video_gpm_low_usd",
    "fm_video_gpm_high_usd",
]

# Columns expressed as a 0-1 fraction (NOT a percentage).
CREATOR_FRACTION_COLUMNS: list[str] = [
    "engagement_rate",
    "avg_commission_rate",
    "audio_gmv_share",
]

# audio_gmv_share is a ratio of two third-party estimates, so it can land slightly
# above 1 from rounding (e.g. 1.006). Up to this value it is a warning, kept as-is.
AUDIO_SHARE_NOISE_MAX = 1.05

ALLOWED_VALUES: dict[str, set[str]] = {
    "main_content_type": {"video", "live", "mixed"},
    "seller_origin": {"cross_border", "local", "unknown"},
    # "synthetic" is only accepted when validating in synthetic (dev) mode.
    "data_source": {"kalodata", "fastmoss", "synthetic"},
}

SYNTHETIC_SOURCE = "synthetic"

# Estimates from third-party tools rarely add up exactly; allow 5% slack.
GMV_SPLIT_TOLERANCE = 0.05

# ---------------------------------------------------------------------------
# creator_videos.csv (per-video data for Q7 content-type analysis)
# ---------------------------------------------------------------------------

VIDEO_COLUMNS: list[str] = [
    "creator_handle",
    "video_rank",
    "video_title",
    "video_gmv_usd",
    "video_views",
    "posted_date",
    "data_source",
    "collected_date",
    "notes",
    "product_name",
    "product_is_audio",
    "video_url",
]

# Added after first collection; older files may not have them.
VIDEO_OPTIONAL_COLUMNS: set[str] = {"product_name", "product_is_audio", "video_url"}
PRODUCT_IS_AUDIO_VALUES: set[str] = {"yes", "no", "unsure"}

# video_title is not required: FastMoss sometimes shows an empty caption.
# Blank titles are warned about and excluded from content classification.
VIDEO_REQUIRED: list[str] = [
    "creator_handle",
    "video_rank",
    "data_source",
    "collected_date",
]

VIDEO_INT_COLUMNS: list[str] = ["video_rank", "video_views"]
VIDEO_FLOAT_COLUMNS: list[str] = ["video_gmv_usd"]

# ---------------------------------------------------------------------------
# Follower tiers
# ---------------------------------------------------------------------------

# (name, lower bound inclusive, upper bound exclusive)
TIERS: list[tuple[str, float, float]] = [
    ("Nano", 1_000, 10_000),
    ("Micro", 10_000, 100_000),
    ("Mid", 100_000, 1_000_000),
    ("Macro", 1_000_000, math.inf),
]
TIER_ORDER: list[str] = [name for name, _, _ in TIERS]

# Tiers used in the main comparison (Macro is case-study only; see DEV_GUIDE 3.3).
MAIN_TIERS: list[str] = ["Nano", "Micro", "Mid"]

MIN_CREATORS_PER_TIER = 8


def assign_tier(followers: float | None) -> str | None:
    """Return the follower tier for a follower count.

    Lower bounds are inclusive: exactly 10,000 followers is Micro.
    Returns None for missing values or counts below 1,000.
    """
    if followers is None:
        return None
    try:
        value = float(followers)
    except (TypeError, ValueError):
        return None
    if math.isnan(value):
        return None
    for name, low, high in TIERS:
        if low <= value < high:
            return name
    return None
