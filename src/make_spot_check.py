"""Build a spot-check sheet: randomly pick creators and list the values to verify on FastMoss.

The selection is random but reproducible (fixed seed), with at least one creator
from each main tier, so the check is not biased toward easy or familiar accounts.

Output goes to data/raw/ (git-ignored) because it contains raw third-party values.

Usage:
    python -m src.make_spot_check            # 5 creators, seed 2026
    python -m src.make_spot_check --n 8 --seed 7
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import schema

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

# (column in creators.csv, key in detail_raw.jsonl, where to look on the FastMoss profile)
CREATOR_FIELDS = [
    ("followers", "followers", "Profile header: Followers"),
    ("gmv_30d_usd", "gmv", "Market Overview: GMV (Last 28 days)"),
    ("video_gmv_30d_usd", "video_gmv", "Market Overview: Shoppable Video GMV"),
    ("live_gmv_30d_usd", "live_gmv", "Market Overview: Ecommerce LIVE GMV"),
    ("items_sold_30d", "units", "Core data: Units Sold (Last 28 days)"),
    ("videos_30d", "posts28", "Videos posted in last 28 days"),
    ("lives_30d", "lives", "LIVE Analytics: Number of LIVEs"),
    ("engagement_rate", "er", "Video Analytics: Avg. Engagement Rate (%)"),
    ("fm_video_gpm_low_usd", "gpm", "E-com Video GPM range (Last 28 days)"),
]

VIDEO_FIELDS = [
    ("video_title", "Video List: caption"),
    ("video_gmv_usd", "Video List: Video GMV"),
    ("video_views", "Video List: Views"),
    ("product_name", "Video List: linked product"),
    ("product_is_audio", "Your judgment: is the product audio? (yes/no)"),
]


def pick_creators(creators: pd.DataFrame, n: int, seed: int) -> list[str]:
    """One random creator per main tier, then fill the rest at random from the main tiers."""
    rng = np.random.default_rng(seed)
    df = creators.copy()
    df["tier"] = df["followers"].map(schema.assign_tier)
    pool = df[df["tier"].isin(schema.MAIN_TIERS)]
    picked: list[str] = []
    for tier in schema.MAIN_TIERS:
        handles = pool.loc[pool["tier"] == tier, "creator_handle"].tolist()
        if handles and len(picked) < n:
            picked.append(handles[int(rng.integers(len(handles)))])
    rest = [h for h in pool["creator_handle"] if h not in picked]
    extra = rng.choice(rest, size=max(0, min(n - len(picked), len(rest))), replace=False)
    picked.extend(str(h) for h in extra)
    return picked


def _load_detail_raw(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    rows = {}
    for line in path.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            rows[rec.get("handle", "")] = rec
    return rows


def build_sheet(creators: pd.DataFrame, videos: pd.DataFrame, raw: dict[str, dict], picked: list[str]) -> pd.DataFrame:
    rows = []
    tiers = creators.set_index("creator_handle")["followers"].map(schema.assign_tier)
    for handle in picked:
        c = creators.loc[creators["creator_handle"] == handle].iloc[0]
        r = raw.get(handle, {})
        for col, raw_key, where in CREATOR_FIELDS:
            our = c.get(col, "")
            if col == "fm_video_gpm_low_usd":
                our = f"{c.get('fm_video_gpm_low_usd', '')} - {c.get('fm_video_gpm_high_usd', '')}"
            rows.append(
                {
                    "creator_handle": handle,
                    "tier": tiers.get(handle, ""),
                    "check": "creator",
                    "field": col if col != "fm_video_gpm_low_usd" else "gpm_range",
                    "where_on_fastmoss": where,
                    "our_value": our,
                    "as_shown_when_collected": r.get(raw_key, ""),
                    "fastmoss_now": "",
                    "match (yes/no)": "",
                    "your_notes": "",
                }
            )
        # One audio video per creator (if any): check title, numbers and product.
        v = videos[(videos["creator_handle"] == handle) & (videos["product_is_audio"] == "yes")]
        if not v.empty:
            video = v.iloc[0]
            for col, where in VIDEO_FIELDS:
                rows.append(
                    {
                        "creator_handle": handle,
                        "tier": tiers.get(handle, ""),
                        "check": f"video rank {video['video_rank']}",
                        "field": col,
                        "where_on_fastmoss": where,
                        "our_value": video.get(col, ""),
                        "as_shown_when_collected": "",
                        "fastmoss_now": "",
                        "match (yes/no)": "",
                        "your_notes": "",
                    }
                )
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create a FastMoss spot-check sheet.")
    parser.add_argument("--n", type=int, default=5)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)

    creators = pd.read_csv(RAW_DIR / "creators.csv", dtype=str, keep_default_na=False)
    creators["followers"] = pd.to_numeric(creators["followers"])
    videos = pd.read_csv(RAW_DIR / "creator_videos.csv", dtype=str, keep_default_na=False)
    raw = _load_detail_raw(RAW_DIR / "detail_raw.jsonl")

    picked = pick_creators(creators, args.n, args.seed)
    sheet = build_sheet(creators, videos, raw, picked)
    out = RAW_DIR / "spot_check.csv"
    sheet.to_csv(out, index=False, encoding="utf-8-sig")  # utf-8-sig so Excel shows text correctly
    print(f"Picked (seed={args.seed}): {', '.join(picked)}")
    print(f"Wrote {len(sheet)} checks -> {out}")


if __name__ == "__main__":
    main()
