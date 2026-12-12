"""Generate SYNTHETIC creator data for developing and testing the pipeline.

!!! This data is FAKE. It exists only to exercise the code. !!!
It must never appear in final results, charts or the report.

Safeguards:
- every row has data_source = "synthetic" (rejected by validation in real mode)
- every handle starts with "synthetic_"
- output file names contain "synthetic"

Usage:
    python -m src.make_synthetic            # writes to data/sample/
    python -m src.make_synthetic --seed 7
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src import schema

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "sample"

N_PER_TIER = 12
VIDEOS_PER_CREATOR = 3
COLLECTED_DATE = "2026-12-01"
NOTE = "SYNTHETIC - NOT REAL"

# Rough log-uniform follower ranges per tier (kept inside tier bounds).
_FOLLOWER_RANGE = {
    "Nano": (1_000, 9_999),
    "Micro": (10_000, 99_999),
    "Mid": (100_000, 999_999),
    "Macro": (1_000_000, 5_000_000),
}

# Placeholder title templates for testing the per-video file. Not real captions.
_TITLE_TEMPLATES = [
    "[synthetic] unboxing test title {n}",
    "[synthetic] how-to test title {n}",
    "[synthetic] comparison test title {n}",
    "[synthetic] skit test title {n}",
    "[synthetic] deal test title {n}",
]


def _maybe_blank(rng: np.random.Generator, value, p_blank: float):
    """Blank out optional values sometimes so missing-data handling gets exercised."""
    return np.nan if rng.random() < p_blank else value


def make_creators(seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for tier in schema.TIER_ORDER:
        low, high = _FOLLOWER_RANGE[tier]
        for i in range(1, N_PER_TIER + 1):
            followers = int(np.exp(rng.uniform(np.log(low), np.log(high))))
            # GMV loosely scales with followers, with heavy right skew.
            gmv = float(round(followers * rng.lognormal(mean=0.0, sigma=1.2) * 0.5, 2))
            content = rng.choice(["video", "live", "mixed"], p=[0.6, 0.15, 0.25])
            if content == "video":
                live_share = 0.0
            elif content == "live":
                live_share = rng.uniform(0.7, 1.0)
            else:
                live_share = rng.uniform(0.2, 0.7)
            # Splits sum to at most the total (estimates may fall slightly short).
            coverage = rng.uniform(0.9, 1.0)
            live_gmv = round(gmv * live_share * coverage, 2)
            video_gmv = round(gmv * (1 - live_share) * coverage, 2)
            videos = int(rng.integers(1, 60))
            lives = 0 if content == "video" else int(rng.integers(1, 20))
            price = float(round(rng.uniform(10, 150), 2))
            items = int(max(1, gmv / price))
            views = int(videos * followers * rng.uniform(0.05, 2.0))

            rows.append(
                {
                    "creator_handle": f"synthetic_{tier.lower()}_{i:02d}",
                    "category": "audio_electronics",
                    "followers": followers,
                    "gmv_30d_usd": gmv,
                    "video_gmv_30d_usd": _maybe_blank(rng, video_gmv, 0.1),
                    "live_gmv_30d_usd": _maybe_blank(rng, live_gmv, 0.1),
                    "items_sold_30d": _maybe_blank(rng, items, 0.1),
                    "videos_30d": videos,
                    "lives_30d": lives,
                    "total_video_views_30d": _maybe_blank(rng, views, 0.1),
                    "engagement_rate": _maybe_blank(rng, round(rng.uniform(0.01, 0.12), 4), 0.2),
                    "avg_product_price_usd": _maybe_blank(rng, price, 0.1),
                    "avg_commission_rate": _maybe_blank(rng, round(rng.uniform(0.05, 0.25), 3), 0.2),
                    "main_content_type": content,
                    "audio_gmv_share": round(rng.uniform(0.5, 1.0), 3),
                    "seller_origin": rng.choice(["cross_border", "local", "unknown"], p=[0.4, 0.4, 0.2]),
                    "data_source": schema.SYNTHETIC_SOURCE,
                    "collected_date": COLLECTED_DATE,
                    "notes": NOTE,
                }
            )
    df = pd.DataFrame(rows, columns=schema.CREATOR_COLUMNS)
    # Integer columns with blanks: keep as nullable ints so the CSV shows "123", not "123.0".
    for col in schema.CREATOR_INT_COLUMNS:
        df[col] = df[col].astype("Int64")
    return df


def make_videos(creators: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 1)
    rows = []
    n = 0
    for _, creator in creators.iterrows():
        for rank in range(1, VIDEOS_PER_CREATOR + 1):
            n += 1
            template = _TITLE_TEMPLATES[int(rng.integers(len(_TITLE_TEMPLATES)))]
            day = int(rng.integers(3, 29))
            rows.append(
                {
                    "creator_handle": creator["creator_handle"],
                    "video_rank": rank,
                    "video_title": template.format(n=n),
                    "video_gmv_usd": round(float(rng.lognormal(5, 1.5)), 2),
                    "video_views": int(rng.lognormal(9, 1.5)),
                    "posted_date": f"2026-11-{day:02d}",
                    "data_source": schema.SYNTHETIC_SOURCE,
                    "collected_date": COLLECTED_DATE,
                    "notes": NOTE,
                }
            )
    return pd.DataFrame(rows, columns=schema.VIDEO_COLUMNS)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Write SYNTHETIC test data (not real).")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    creators = make_creators(args.seed)
    videos = make_videos(creators, args.seed)

    creators_path = args.out_dir / "synthetic_creators.csv"
    videos_path = args.out_dir / "synthetic_creator_videos.csv"
    creators.to_csv(creators_path, index=False)
    videos.to_csv(videos_path, index=False)
    print(f"Wrote {len(creators)} SYNTHETIC creators -> {creators_path}")
    print(f"Wrote {len(videos)} SYNTHETIC videos   -> {videos_path}")


if __name__ == "__main__":
    main()
