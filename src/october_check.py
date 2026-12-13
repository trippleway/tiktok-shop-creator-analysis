"""Robustness check: re-run the main questions on an earlier, pre-holiday window.

The main analysis uses each creator's last 28 days as of 2026-12-08/10, which
includes Black Friday and Cyber Monday. This script uses the same 72 creators
over 2026-10-01 to 2026-10-28, read by hand from FastMoss (see collection_log
section 8):

- data/raw/october_core_raw.json  creator page "Core data" panel (custom dates)
                                   + Video List count for the same dates
- data/raw/october_rank_raw.json  creator rank list (custom dates), searched
                                   per creator, once with the 10 audio
                                   subcategories and once with all categories

Rules kept from the main analysis: tiers come from the December follower count
(October followers are not available), Macro is excluded, medians + 90%
bootstrap intervals, Spearman only, no significance tests.

October-specific choices (fixed before looking at results):
- GMV, video GMV, LIVE GMV, units and video count come from Core data, the same
  panel the December numbers came from.
- Audio share = rank-list audio GMV / rank-list all-category GMV (one source for
  both, because the rank list's "Total GMV" column ignores custom dates).
- Average price = rank-list all-category GMV / units sold.
- No October GPM: Core "Video View" counts views on all of the creator's videos
  (shoppable or not, old or new), while the December GPM is FastMoss's own
  shoppable-video GPM. The two are not comparable, so views are kept only in the
  private file (as `core_video_views_all`) and GPM is left blank.
- Commission is the rate on offer in December (no October value exists).
- Q2-Q5 use only creators with October GMV > 0; Q1 uses all main-tier creators.

    python -m src.october_check
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import analysis as A
from src import schema
from src.metrics import add_metrics

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
TABLES = ROOT / "reports" / "summary_tables"
PRIVATE = ROOT / "data" / "processed"
WINDOW = "2026-10-01~2026-10-28"


def parse_num(text: str | None) -> float:
    """'$12.9K' -> 12900, '-33' -> -33, '13.0M' -> 13000000. Missing -> NaN."""
    if text is None:
        return np.nan
    s = str(text).replace("$", "").replace(",", "").strip()
    if s in ("", "-"):
        return np.nan
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(s[-1].upper())
    return float(s[:-1]) * mult if mult else float(s)


def load_october(creators: pd.DataFrame) -> pd.DataFrame:
    core = json.loads((RAW / "october_core_raw.json").read_text())
    rank = json.loads((RAW / "october_rank_raw.json").read_text())
    rows = []
    for h in creators["creator_handle"]:
        c = core[h]
        if c["core_range"] != WINDOW or c["vid_range"] != WINDOW:
            raise ValueError(f"{h}: wrong date range in october_core_raw.json")
        allc = (rank["all_cat"].get(h) or {}).get("match") or {}
        aud = (rank["audio_10cat"].get(h) or {}).get("match")
        rk_gmv = parse_num(allc.get("gmv"))
        rk_units = parse_num(allc.get("units"))
        rows.append({
            "creator_handle": h,
            "gmv_30d_usd": parse_num(c["gmv"]),
            "video_gmv_30d_usd": parse_num(c["video_gmv"]),
            "live_gmv_30d_usd": parse_num(c["live_gmv"]),
            "items_sold_30d": parse_num(c["units"]),
            "videos_30d": float(c["videos"]),
            "core_video_views_all": parse_num(c["video_views"]),
            "rank_gmv_usd": rk_gmv,
            "rank_units": rk_units,
            # only searched for creators with Core GMV > 0; others stay blank
            "rank_audio_gmv_usd": parse_num(aud.get("gmv")) if aud else np.nan,
        })
    octo = pd.DataFrame(rows)
    keep = ["creator_handle", "followers", "avg_commission_rate", "main_content_type",
            "data_source", "collected_date"]
    octo = creators[keep].merge(octo, on="creator_handle", how="left")
    octo["audio_gmv_share"] = A.np.where(octo["rank_gmv_usd"] > 0,
                                         octo["rank_audio_gmv_usd"] / octo["rank_gmv_usd"], np.nan)
    octo["avg_product_price_usd"] = A.np.where(octo["rank_units"] > 0,
                                               octo["rank_gmv_usd"] / octo["rank_units"], np.nan)
    # main_content_type is a December label; Q3 here only uses the GMV split.
    return add_metrics(octo)


def zero_share_by_tier(octo: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for t in schema.MAIN_TIERS:
        g = octo[octo["tier"] == t]
        rows.append({"tier": t, "n": len(g), "n_with_oct_gmv": int((g["gmv_30d_usd"] > 0).sum()),
                     "share_with_oct_gmv": (g["gmv_30d_usd"] > 0).mean()})
    g = octo[octo["tier"].isin(schema.MAIN_TIERS)]
    rows.append({"tier": "All main tiers", "n": len(g), "n_with_oct_gmv": int((g["gmv_30d_usd"] > 0).sum()),
                 "share_with_oct_gmv": (g["gmv_30d_usd"] > 0).mean()})
    return A._round(pd.DataFrame(rows), {"share_with_oct_gmv": 3})


def source_agreement(octo: pd.DataFrame) -> pd.DataFrame:
    """How well the two FastMoss views agree on October GMV (all 72 creators)."""
    core_pos, rank_pos = octo["gmv_30d_usd"] > 0, octo["rank_gmv_usd"] > 0
    both = octo[core_pos & rank_pos]
    ratio = both["rank_gmv_usd"] / both["gmv_30d_usd"]
    return A._round(pd.DataFrame([{
        "n_creators": len(octo),
        "n_same_zero_status": int((core_pos == rank_pos).sum()),
        "n_both_positive": len(both),
        "median_rank_to_core_ratio": ratio.median(),
        "n_within_10pct": int(((ratio - 1).abs() <= 0.10).sum()),
        "max_ratio": ratio.max(),
        "sum_rank_to_sum_core": both["rank_gmv_usd"].sum() / both["gmv_30d_usd"].sum(),
    }]), {"median_rank_to_core_ratio": 2, "max_ratio": 2, "sum_rank_to_sum_core": 2})


def audio_share_summary(sellers: pd.DataFrame) -> pd.DataFrame:
    s = sellers["audio_gmv_share"]
    return A._round(pd.DataFrame([{
        "n_sellers": len(sellers),
        "n_with_audio_share": int(s.notna().sum()),
        "n_audio_share_ge_0_5": int((s >= 0.5).sum()),
        "n_audio_share_0": int((s == 0).sum()),
        "median_audio_share": s.median(),
    }]), {"median_audio_share": 3})


def _gpf_only(table: pd.DataFrame) -> pd.DataFrame:
    return table[table["metric"] == "gmv_per_follower"].reset_index(drop=True)


def _aov_check(dec: pd.DataFrame, dec_same: pd.DataFrame, oct_sellers: pd.DataFrame) -> pd.DataFrame:
    """Spearman of average selling price (GMV / units) vs GMV, December vs October."""
    rows = []
    for label, d, price in [("December, all 70", dec, "aov"),
                            ("December, the 25 October sellers", dec_same, "aov"),
                            ("October, the 25 October sellers", oct_sellers, "avg_product_price_usd")]:
        r = A.spearman(d[price], d["gmv_30d_usd"])
        lo, hi = A.bootstrap_ci(d, A._rho_of(price, "gmv_30d_usd"), columns=[price, "gmv_30d_usd"])
        rows.append({"window": label, "x": "GMV / units", "y": "gmv_30d_usd", **r, "ci90_low": lo, "ci90_high": hi})
    return A._round(pd.DataFrame(rows), {"spearman_rho": 2, "ci90_low": 2, "ci90_high": 2})


def totals_vs_december(dec: pd.DataFrame, octo: pd.DataFrame) -> pd.DataFrame:
    """Same main-tier creators: total GMV in each window, and whether December's top group sold in October."""
    m = dec[["creator_handle", "gmv_30d_usd"]].merge(
        octo[["creator_handle", "gmv_30d_usd"]], on="creator_handle", suffixes=("_dec", "_oct"))
    sellers = m[m["gmv_30d_usd_oct"] > 0]
    k = max(1, int(np.ceil(0.2 * len(m))))
    top = m.nlargest(k, "gmv_30d_usd_dec")
    return A._round(pd.DataFrame([{
        "n_creators": len(m),
        "total_gmv_dec_usd": m["gmv_30d_usd_dec"].sum(),
        "total_gmv_oct_usd": m["gmv_30d_usd_oct"].sum(),
        "oct_to_dec_ratio": m["gmv_30d_usd_oct"].sum() / m["gmv_30d_usd_dec"].sum(),
        "median_oct_to_dec_among_oct_sellers": (sellers["gmv_30d_usd_oct"] / sellers["gmv_30d_usd_dec"]).median(),
        "dec_top20pct_n": k,
        "dec_top20pct_with_oct_gmv": int((top["gmv_30d_usd_oct"] > 0).sum()),
        "spearman_dec_vs_oct_gmv": A.spearman(m["gmv_30d_usd_dec"], m["gmv_30d_usd_oct"])["spearman_rho"],
    }]), {"total_gmv_dec_usd": 0, "total_gmv_oct_usd": 0, "oct_to_dec_ratio": 3,
          "median_oct_to_dec_among_oct_sellers": 3, "spearman_dec_vs_oct_gmv": 2})


def run() -> dict[str, pd.DataFrame]:
    creators = pd.read_csv(RAW / "creators.csv")
    octo = load_october(creators)
    main = A.main_sample(octo)
    sellers = main[main["gmv_30d_usd"] > 0].copy()

    dec = A.main_sample(add_metrics(creators))
    dec_same = dec[dec["creator_handle"].isin(sellers["creator_handle"])]

    tables = {
        "oct_sellers_by_tier": zero_share_by_tier(octo),
        "oct_vs_dec_totals": totals_vs_december(dec, main),
        "oct_source_agreement": source_agreement(octo),
        "oct_audio_share": audio_share_summary(sellers),
        "oct_q1_concentration": A.q1_with_ci(main),
        "oct_q1_concentration_curve": A.concentration_curve(main),
        "oct_q2_efficiency_by_tier": _gpf_only(A.q2_with_ci(sellers)),
        "oct_q2_tier_ratios": _gpf_only(A.q2_tier_ratios(sellers)),
        "oct_q3_live_share_by_tier": A.q3_with_ci(sellers)[
            ["tier", "n", "pooled_live_gmv_share", "n_with_any_live_gmv", "ci90_low", "ci90_high"]],
        "oct_q4_posting_spearman": A.q4_with_ci(sellers),
        "oct_q5_gmv_by_price_band": A.q5_bands_with_ci(sellers),
        "oct_q5_spearman": A.q5_spearman_with_ci(sellers),
        # Same creators, December window: separates "October is different" from
        # "the October sellers are a different subset".
        "oct_same_creators_dec_q2": _gpf_only(A.q2_with_ci(dec_same)),
        # October price is GMV / units, so compare it with December GMV / units (aov).
        "oct_price_definition_check": _aov_check(dec, dec_same, sellers),
    }
    tables["october_creators_private"] = octo
    return tables


def main() -> int:
    tables = run()
    TABLES.mkdir(parents=True, exist_ok=True)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    for name, t in tables.items():
        out = PRIVATE if name.endswith("_private") else TABLES
        t.to_csv(out / f"{name}.csv", index=False)
    for name, t in tables.items():
        if not name.endswith("_private"):
            print(f"\n== {name}\n{t.to_string(index=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
