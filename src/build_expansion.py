"""Turn the 2026-12-10 FastMoss page reads into project files.

Inputs (all git-ignored, read page by page in Brett's browser session):
  data/raw/sample_expansion_2026-12-10.csv   new creators and their screening values
  data/raw/expansion_detail_raw.jsonl        profile, product list and video list of new creators
  data/raw/products_recheck_orig_raw.jsonl   full product lists of the original 38 creators

Outputs:
  data/raw/creators.csv          new creator rows appended (originals untouched)
  data/raw/creator_videos.csv    new video rows appended (originals untouched)
  data/raw/creator_products.csv  one row per (creator, product) with units, GMV and commission

Field rules match the original collection (data/collection_log.md, section 4):
  avg_product_price_usd = units-weighted mean of the first 5 listed products (price range -> midpoint)
  avg_commission_rate   = GMV-weighted mean commission of the same 5 products
  main_content_type     = live share >= 0.7 -> live, <= 0.3 -> video, else mixed
Run: python -m src.build_expansion
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SEP = "␟"
COLLECTED = "2026-12-10"
WINDOW_NOTE = ("window=FastMoss last 28 days; videos_30d=all videos posted in 28d "
               "(FastMoss does not split shoppable)")

# Products linked to the new videos, judged by DEV_GUIDE 3.1 (audio = headphones, earbuds,
# speakers, microphones, sound cards; peripherals and other goods = no). Hybrids count as
# audio, following Brett's 2026-12-09 decision.
AUDIO_PRODUCT_IDS = {
    "1732588320726225224", "1732320833624772936", "1732038064524726600", "1732213254401790248",
    "1729504111171377120", "1729672189164360236", "1732405074122543706", "1731084063732043853",
    "1732320799562240328", "1730004135355585114", "1730136469530644694", "1732570411958899315",
    "1731385043332599908", "1731739382692483227", "1731281246792028374", "1731849567726178632",
    "1732038195624382792", "1731797686565835048", "1731313922312016180", "1729430076387136161",
    "1731321025487409229", "1732809740394664092", "1732029833615741256", "1729658353063203418",
    "1729524351808214618", "1732723621134963178", "1732219020700783146", "1732863510606877000",
    "1730589034449244237", "1732824425749320170", "1731831718111711943", "1731302104503980957",
    "1731112169340244893",
}
UNSURE_NOTES = {
    "1731831718111711943": "product_is_audio unsure: stringless smart guitar with built-in speaker; "
                           "instrument-speaker hybrid counted as audio (Brett rule 2026-12-09)",
    "1730893638723998303": "product_is_audio unsure: video capture card with microphone; main use is "
                           "video capture (computer peripheral), so no",
    "1731375935814471950": "product_is_audio unsure: video capture card with microphone; main use is "
                           "video capture (computer peripheral), so no",
    "1730946254700712232": "product_is_audio: HDMI capture card is a computer peripheral, so no",
}


def num(text: str | None) -> float | None:
    """'$29.7K' -> 29700.0; '-' or '' -> None."""
    if text is None:
        return None
    s = re.sub(r"[^\d.KMB]", "", text)
    if not s or s in {"K", "M", "B"}:
        return None
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(s[-1])
    return float(s[:-1]) * mult if mult else float(s)


def pct(text: str | None) -> float | None:
    if not text or "%" not in text:
        return None
    return float(text.replace("%", "")) / 100


def parse_price(text: str) -> tuple[float | None, float | None, str]:
    currency = "USD" if text.strip().startswith("$") else re.sub(r"[\d.,\s-]", "", text)[:1] or ""
    parts = [num(p) for p in text.split(" - ")]
    lo = parts[0]
    hi = parts[1] if len(parts) > 1 else lo
    return lo, hi, currency


def parse_products(d: dict, source: str) -> pd.DataFrame:
    rows = []
    for order, p in enumerate(d.get("prod", []), start=1):
        f = p.split(SEP)
        lo, hi, cur = parse_price(f[2])
        rows.append({
            "creator_handle": d["handle"], "list_order": order, "product_id": f[0],
            "product_name": f[1], "price_low": lo, "price_high": hi, "price_currency": cur,
            "units_sold_28d": num(f[3]), "gmv_28d_usd": num(f[4]), "launch_date": f[5] or None,
            "commission_rate": pct(f[6]), "store": f[7] or None,
            "products_listed_fastmoss": int(d["pl_count"]) if d.get("pl_count") else None,
            "source": source, "data_source": "fastmoss", "collected_date": COLLECTED,
        })
    return pd.DataFrame(rows)


def top5_price_and_commission(prods: pd.DataFrame) -> tuple[float | None, float | None]:
    top = prods.sort_values("list_order").head(5)
    usd = top[top["price_currency"] == "USD"].copy()
    usd["mid"] = (usd["price_low"] + usd["price_high"]) / 2
    w = usd["units_sold_28d"].fillna(0)
    price = float((usd["mid"] * w).sum() / w.sum()) if w.sum() > 0 else None
    c = top.dropna(subset=["commission_rate"])
    g = c["gmv_28d_usd"].fillna(0)
    comm = float((c["commission_rate"] * g).sum() / g.sum()) if g.sum() > 0 else None
    return (round(price, 2) if price is not None else None,
            round(comm, 4) if comm is not None else None)


def gpm_range(text: str | None) -> tuple[float | None, float | None]:
    if not text:
        return None, None
    vals = [num(v) for v in text.split("-") if num(v) is not None]
    if not vals or max(vals) == 0:
        return None, None  # "$0" means no shoppable-video views to divide by
    return min(vals), max(vals)


def creator_row(d: dict, screen: pd.Series, prods: pd.DataFrame) -> dict:
    gmv, vgmv, lgmv = num(d["gmv"]), num(d["video_gmv"]), num(d["live_gmv"])
    share = lgmv / gmv if gmv else None
    content = None if share is None else ("live" if share >= 0.7 else "video" if share <= 0.3 else "mixed")
    store = (d.get("s") or [""])[0].split("/")[0]
    origin = "local" if store == "United States" else ("cross_border" if store else "unknown")
    price, comm = top5_price_and_commission(prods) if len(prods) else (None, None)
    lo, hi = gpm_range(d.get("gpm"))
    return {
        "creator_handle": d["handle"], "category": "audio_electronics",
        "followers": num(d["followers"]), "gmv_30d_usd": gmv, "video_gmv_30d_usd": vgmv,
        "live_gmv_30d_usd": lgmv, "items_sold_30d": num(d["units"]), "videos_30d": num(d["posts28"]),
        "lives_30d": num(d["lives"]), "total_video_views_30d": None,
        "engagement_rate": pct(d["er"] + "%") if d.get("er") else None,
        "avg_product_price_usd": price, "avg_commission_rate": comm, "main_content_type": content,
        "audio_gmv_share": screen["audio_gmv_share"], "seller_origin": origin,
        "data_source": "fastmoss", "collected_date": COLLECTED,
        "notes": f"{WINDOW_NOTE}; expansion sample (screened {screen['screened']})",
        "fm_rank_in_tier": int(screen["rank"]), "shoppable_videos_fm": num(d.get("shop_videos")),
        "fm_video_gpm_low_usd": lo, "fm_video_gpm_high_usd": hi,
    }


def video_rows(d: dict) -> list[dict]:
    rows = []
    for rank, v in enumerate(d.get("v", []), start=1):
        cap, date, gmv, views, units, ad, pname, vid, pid = v.split(SEP)
        notes = [f"units_sold={units}", "fastmoss_default_sort=units_sold_desc"]
        if ad:
            notes.append("AD label shown")
        if not cap:
            notes.append("caption empty on FastMoss")
        notes.append("products_linked=1")
        if len(pname) >= 110:
            pname = pname[:110] + "…"
            notes.append("product_name truncated at 110 chars")
        if pid in UNSURE_NOTES:
            notes.append(UNSURE_NOTES[pid])
        rows.append({
            "creator_handle": d["handle"], "video_rank": rank, "video_title": cap or None,
            "video_gmv_usd": num(gmv), "video_views": num(views), "posted_date": date,
            "data_source": "fastmoss", "collected_date": COLLECTED, "notes": "; ".join(notes),
            "product_name": pname, "product_is_audio": "yes" if pid in AUDIO_PRODUCT_IDS else "no",
            "video_url": f"https://www.tiktok.com/@{d['handle']}/video/{vid}" if vid else None,
        })
    return rows


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> None:
    screen = pd.read_csv(RAW / "sample_expansion_2026-12-10.csv").set_index("creator_handle")
    new = _load(RAW / "expansion_detail_raw.jsonl")
    orig = _load(RAW / "products_recheck_orig_raw.jsonl")
    if set(screen.index) != {d["handle"] for d in new}:
        raise ValueError("expansion raw file and sample list do not match")

    creators = pd.read_csv(RAW / "creators.csv")
    videos = pd.read_csv(RAW / "creator_videos.csv")
    handles = set(screen.index)
    if handles & set(creators.loc[creators["collected_date"] != COLLECTED, "creator_handle"]):
        raise ValueError("a new creator is already in creators.csv from an earlier collection")
    creators = creators[~creators["creator_handle"].isin(handles)]  # rerunnable
    videos = videos[~videos["creator_handle"].isin(handles)]

    products = pd.concat([parse_products(d, "expansion") for d in new]
                         + [parse_products(d, "original_recheck") for d in orig], ignore_index=True)
    new_c = [creator_row(d, screen.loc[d["handle"]], products[products["creator_handle"] == d["handle"]])
             for d in new]
    new_v = [r for d in new for r in video_rows(d)]

    creators = pd.concat([creators, pd.DataFrame(new_c)[creators.columns]], ignore_index=True)
    videos = pd.concat([videos, pd.DataFrame(new_v)[videos.columns]], ignore_index=True)
    creators.to_csv(RAW / "creators.csv", index=False)
    videos.to_csv(RAW / "creator_videos.csv", index=False)
    products.to_csv(RAW / "creator_products.csv", index=False)
    print(f"creators: {len(creators)} rows (+{len(new_c)}); videos: {len(videos)} rows (+{len(new_v)}); "
          f"products: {len(products)} rows from {products['creator_handle'].nunique()} creators")


if __name__ == "__main__":
    main()
