"""Light sample check: would October rank lists have picked a similar group?

The main sample (and the October re-read in src/october_check.py) uses creators
chosen from holiday-season rank lists. This script asks a narrower question:
if creators are picked from the *October* rank lists instead, do the two
headline patterns (Q1 concentration, Q2 GMV per follower by tier) look alike?

Data: data/raw/october_pool_raw.json, read by hand from FastMoss on 2026-12-12
(see collection_log section 9):

- audio_pool  creator rank list, 2026-10-01 to 2026-10-28, US, the same 10 audio
              subcategories as the main screening, E-commerce only, Exclude
              official shops, one Total-followers bucket per tier, sorted by
              audio units sold. Pages 1, 21, 41, 61 and 81 per tier (50 rows).
- all_cat     the same rank list, same dates, Category = All, searched per
              creator: October all-category GMV and units.

Rules fixed before looking at results:
- Audio share = audio GMV / all-category GMV, both from the rank list for the
  same October dates (the "Total GMV" column ignores custom dates).
- Qualifies if audio share >= 0.5 (same cut as the main screening); the 0.3
  cut is shown as well.
- Tier from the follower count shown on the list (today's count, as in the
  main analysis). Creators under 1K followers have no tier and are left out.
- Q1 and Q2 use October all-category GMV, as the main analysis uses
  all-category GMV. Medians + 90% bootstrap intervals; no significance tests.
- The pool is a spread of list pages, not a systematic sample from a fixed
  qualifying list, so it is a rough check of the sample, not a second sample.

    python -m src.october_pool
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import analysis as A
from src import schema
from src.october_check import WINDOW, parse_num

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
TABLES = ROOT / "reports" / "summary_tables"
PRIVATE = ROOT / "data" / "processed"
POOL_FILE = RAW / "october_pool_raw.json"
SHARE_CUTS = (0.5, 0.3)
MIN_N_TIER = 2  # same floor the bootstrap uses for an interval


def load_pool() -> pd.DataFrame:
    raw = json.loads(POOL_FILE.read_text())
    if raw["window"] != WINDOW:
        raise ValueError(f"october_pool_raw.json: window is {raw['window']}, expected {WINDOW}")
    rows = []
    for list_tier, pages in raw["audio_pool"].items():
        for page, recs in pages.items():
            for r in recs:
                h = r["creator"][r["creator"].rfind("@") + 1:]
                allc = (raw["all_cat"].get(h) or {}).get("match") or {}
                rows.append({
                    "creator_handle": h,
                    "list_tier": list_tier,
                    "list_page": int(page),
                    "list_rank": int(r["rank"]),
                    "followers": parse_num(r["followers"]),
                    "audio_units": parse_num(r["units"]),
                    "audio_gmv_usd": parse_num(r["gmv"]),
                    "gmv_30d_usd": parse_num(allc.get("gmv")),
                    "items_sold_30d": parse_num(allc.get("units")),
                })
    pool = pd.DataFrame(rows)
    pool["tier"] = pool["followers"].map(schema.assign_tier)
    pool["audio_gmv_share"] = np.where(pool["gmv_30d_usd"] > 0,
                                       pool["audio_gmv_usd"] / pool["gmv_30d_usd"], np.nan)
    pool["gmv_per_follower"] = pool["gmv_30d_usd"] / pool["followers"].where(pool["followers"] > 0)
    pool["gpm"] = np.nan  # not collected for the pool; kept so the shared Q2 helpers run
    return pool


def pool_overview(pool: pd.DataFrame, sample_handles: set[str]) -> pd.DataFrame:
    rows = []
    for t in schema.MAIN_TIERS + ["All main tiers"]:
        g = pool[pool["tier"].isin(schema.MAIN_TIERS)] if t == "All main tiers" else pool[pool["tier"] == t]
        rows.append({
            "tier": t,
            "n_listed": len(g),
            "n_share_ge_0_5": int((g["audio_gmv_share"] >= 0.5).sum()),
            "n_share_ge_0_3": int((g["audio_gmv_share"] >= 0.3).sum()),
            "median_audio_share": g["audio_gmv_share"].median(),
            "n_in_main_sample": int(g["creator_handle"].isin(sample_handles).sum()),
        })
    rows.append({"tier": "Under 1K followers (no tier)", "n_listed": int(pool["tier"].isna().sum()),
                 "n_share_ge_0_5": np.nan, "n_share_ge_0_3": np.nan, "median_audio_share": np.nan,
                 "n_in_main_sample": np.nan})
    return A._round(pd.DataFrame(rows), {"median_audio_share": 3})


def _summary_row(label: str, d: pd.DataFrame, gmv_note: str) -> dict:
    d = A.main_sample(d)
    q1 = A.q1_with_ci(d)
    q1 = q1[q1["top_pct_of_creators"] == 20].iloc[0]
    row = {"group": label, "gmv_window": gmv_note, "n": len(d),
           "top20pct_gmv_share": q1["gmv_share"], "top20_ci90_low": q1["ci90_low"],
           "top20_ci90_high": q1["ci90_high"]}
    n = {t: int((d["tier"] == t).sum()) for t in schema.MAIN_TIERS}
    for t in schema.MAIN_TIERS:
        row[f"n_{t}"] = n[t]
        # a median of fewer than MIN_N_TIER creators is left blank, not reported
        row[f"median_gmv_per_follower_{t}"] = (A.describe(d.loc[d["tier"] == t, "gmv_per_follower"])["median"]
                                               if n[t] >= MIN_N_TIER else np.nan)
    ratios = A.q2_tier_ratios(d)
    for a, b in [("Nano", "Micro"), ("Nano", "Mid")]:
        r = ratios[(ratios["metric"] == "gmv_per_follower") & (ratios["comparison"] == f"{a} / {b}")].iloc[0]
        ok = n[a] >= MIN_N_TIER and n[b] >= MIN_N_TIER
        key = f"{a.lower()}_to_{b.lower()}"
        row.update({f"{key}_ratio": r["ratio_of_medians"] if ok else np.nan,
                    f"{key}_ci90_low": r["ci90_low"] if ok else np.nan,
                    f"{key}_ci90_high": r["ci90_high"] if ok else np.nan})
    return row


def comparison(pool: pd.DataFrame, dec: pd.DataFrame, oct_sellers: pd.DataFrame) -> pd.DataFrame:
    """Q1 top-20% share and Q2 GMV per follower, main sample vs the October pool."""
    rows = [
        _summary_row("Main sample (holiday lists)", dec, "Dec (last 28 days)"),
        _summary_row("Main sample, October sellers", oct_sellers, "Oct 1-28"),
    ]
    for cut in SHARE_CUTS:
        rows.append(_summary_row(f"October-list pool, audio share >= {cut}",
                                 pool[pool["audio_gmv_share"] >= cut], "Oct 1-28"))
    decimals = {"top20pct_gmv_share": 3, "top20_ci90_low": 3, "top20_ci90_high": 3}
    decimals.update({f"{k}_{c}": 2 for k in ("nano_to_micro", "nano_to_mid")
                     for c in ("ratio", "ci90_low", "ci90_high")})
    decimals.update({f"median_gmv_per_follower_{t}": 4 for t in schema.MAIN_TIERS})
    return A._round(pd.DataFrame(rows), decimals)


def run() -> dict[str, pd.DataFrame]:
    from src.metrics import add_metrics
    from src.october_check import load_october

    creators = pd.read_csv(RAW / "creators.csv")
    dec = A.main_sample(add_metrics(creators))
    octo = A.main_sample(load_october(creators))
    oct_sellers = octo[octo["gmv_30d_usd"] > 0]
    pool = load_pool()
    return {
        "oct_pool_overview": pool_overview(pool, set(creators["creator_handle"])),
        "oct_pool_comparison": comparison(pool, dec, oct_sellers),
        "october_pool_private": pool,
    }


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
