"""Check that every number in the playbook and the README matches reports/summary_tables/.

Each claim lists the text as written in the report, and where the number comes from.
The check fails if the text is missing from the report (it was edited) or if the
table value, formatted the same way, no longer gives that text (the data changed).

Usage:
    python -m src.check_report
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "creator_growth_playbook.md"
README = ROOT / "README.md"
TABLES = ROOT / "reports" / "summary_tables"


def pct(v):
    return f"{v * 100:.0f}%"


def pct1(v):
    return f"{v * 100:.1f}%"


def usd0(v):
    return f"${v:,.0f}"


def usd2(v):
    return f"${v:,.2f}"


def usd3(v):
    return f"${v:.3f}"


def usd4(v):
    return f"${v:.4f}"


def num2(v):
    return f"{v:.2f}"


def times(v):
    return f"{v:.0f}"


def integer(v):
    return f"{int(v)}"


@dataclass
class Src:
    table: str
    column: str
    where: dict

    def value(self):
        df = pd.read_csv(TABLES / f"{self.table}.csv")
        for col, val in self.where.items():
            df = df[df[col] == val]
        if len(df) != 1:
            raise LookupError(f"{self.table} {self.where}: {len(df)} rows")
        return df[self.column].iloc[0]


def S(table, column, **where):
    return Src(table, column, where)


# (exact text in the report, [(source, formatter), ...]) - numbers appear in the text in this order
CLAIMS: list[tuple[str, list]] = [
    # Q1
    ("the 14 creators with the highest GMV (20%) produced 75% of it, and only 2 of them are also among the 14 creators",
     [(S("q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("q1_concentration", "gmv_share", top_pct_of_creators=20), pct),
      (S("q1_concentration", "n_also_top_by_followers", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer)]),
    ("(14 of 70) produced **75%** of GMV (90% CI 67% to 79%)",
     [(S("q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("q1_concentration", "of_total_n", top_pct_of_creators=20), integer),
      (S("q1_concentration", "gmv_share", top_pct_of_creators=20), pct),
      (S("q1_concentration", "ci90_low", top_pct_of_creators=20), pct),
      (S("q1_concentration", "ci90_high", top_pct_of_creators=20), pct)]),
    ("Only 2 of these 14 are also among the 14 creators with the most followers",
     [(S("q1_concentration", "n_also_top_by_followers", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer)]),
    ("wider screening pools (72% to 75%)",
     [(S("sensitivity_check", "top20pct_gmv_share", group="all screened creators with share>=0.3"), pct),
      (S("sensitivity_check", "top20pct_gmv_share", group="all screened creators with share>=0.5"), pct)]),
    # Q2
    ("**$1.63** for Nano, **$0.17** for Micro and **$0.021** for Mid",
     [(S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Nano"), usd2),
      (S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Micro"), usd2),
      (S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Mid"), usd3)]),
    ("Nano's median is 78 times Mid's (90% CI 25 to 179 times)",
     [(S("q2_tier_ratios", "ratio_of_medians", metric="gmv_per_follower", comparison="Nano / Mid"), times),
      (S("q2_tier_ratios", "ci90_low", metric="gmv_per_follower", comparison="Nano / Mid"), times),
      (S("q2_tier_ratios", "ci90_high", metric="gmv_per_follower", comparison="Nano / Mid"), times)]),
    ("**$87** for Nano, **$54** for Micro and **$115** for Mid",
     [(S("q2_efficiency_by_tier", "median", metric="gpm", tier="Nano"), usd0),
      (S("q2_efficiency_by_tier", "median", metric="gpm", tier="Micro"), usd0),
      (S("q2_efficiency_by_tier", "median", metric="gpm", tier="Mid"), usd0)]),
    ("(Nano / Micro ratio 1.60, 90% CI 1.11 to 2.62)",
     [(S("q2_tier_ratios", c, metric="gpm", comparison="Nano / Micro"), num2)
      for c in ["ratio_of_medians", "ci90_low", "ci90_high"]]),
    ("(Micro / Mid ratio 0.47, 90% CI 0.22 to 0.74)",
     [(S("q2_tier_ratios", "ratio_of_medians", metric="gpm", comparison="Micro / Mid"), num2),
      (S("q2_tier_ratios", "ci90_low", metric="gpm", comparison="Micro / Mid"), num2),
      (S("q2_tier_ratios", "ci90_high", metric="gpm", comparison="Micro / Mid"), num2)]),
    ("GPM $115, above Micro", [(S("q2_efficiency_by_tier", "median", metric="gpm", tier="Mid"), usd0)]),
    ("earn only $0.021 per follower",
     [(S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Mid"), usd3)]),
    # Q3
    ("In Nano, 32.1% of GMV came from LIVE (90% CI 0% to 48%), but only 3 of 24",
     [(S("q3_live_share_by_tier", "pooled_live_gmv_share", tier="Nano"), pct1),
      (S("q3_live_share_by_tier", "ci90_low", tier="Nano"), pct),
      (S("q3_live_share_by_tier", "ci90_high", tier="Nano"), pct),
      (S("q3_live_share_by_tier", "n_with_any_live_gmv", tier="Nano"), integer),
      (S("q3_live_share_by_tier", "n", tier="Nano"), integer)]),
    ("the share is 18.0%", [(S("q3_live_share_by_tier", "pooled_share_excl_top_live_seller", tier="Nano"), pct1)]),
    ("Micro had 0% and Mid 1.9%",
     [(S("q3_live_share_by_tier", "pooled_live_gmv_share", tier="Micro"), pct),
      (S("q3_live_share_by_tier", "pooled_live_gmv_share", tier="Mid"), pct1)]),
    # Q4
    ("(Spearman ρ = **0.52**, 90% CI 0.35 to 0.66)",
     [(S("q4_posting_spearman", c, y="gmv_30d_usd", group="All main tiers"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("within Nano (ρ = 0.65, 90% CI 0.34 to 0.83)",
     [(S("q4_posting_spearman", c, y="gmv_30d_usd", group="Nano"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("Micro (ρ = 0.60, 90% CI 0.35 to 0.76)",
     [(S("q4_posting_spearman", c, y="gmv_30d_usd", group="Micro"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("in Mid the interval includes zero (ρ = 0.35, 90% CI -0.06 to 0.67)",
     [(S("q4_posting_spearman", c, y="gmv_30d_usd", group="Mid"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("(ρ = **-0.35**, 90% CI -0.51 to -0.18)",
     [(S("q4_posting_spearman", c, y="gmv_per_video", group="All main tiers"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("(Q4: ρ = 0.52)", [(S("q4_posting_spearman", "spearman_rho", y="gmv_30d_usd", group="All main tiers"), num2)]),
    # Q5
    ("Commission rate vs GMV: ρ = **-0.04** (90% CI -0.24 to 0.15)",
     [(S("q5_spearman", c, x="avg_commission_rate", y="gmv_30d_usd"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("Average product price vs GMV: ρ = **0.40** (90% CI 0.21 to 0.56)",
     [(S("q5_spearman", c, x="avg_product_price_usd", y="gmv_30d_usd"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("median GMV of **$11,500** (n=17), vs **$1,950** for the $25-49 band (n=20)",
     [(S("q5_gmv_by_price_band", "median", price_band="$100+"), usd0),
      (S("q5_gmv_by_price_band", "n", price_band="$100+"), integer),
      (S("q5_gmv_by_price_band", "median", price_band="$25-49"), usd0),
      (S("q5_gmv_by_price_band", "n", price_band="$25-49"), integer)]),
    ("(Q5: ρ = -0.04)", [(S("q5_spearman", "spearman_rho", x="avg_commission_rate", y="gmv_30d_usd"), num2)]),
    ("(Q5: ρ = 0.40)", [(S("q5_spearman", "spearman_rho", x="avg_product_price_usd", y="gmv_30d_usd"), num2)]),
    # Q7
    ("Across 103 hand-labeled videos from 52 creators",
     [(S("q7_label_coverage", "count", item="labeled_and_used"), integer),
      (S("q7_label_coverage", "count", item="creators_with_used_videos"), integer)]),
    ("**$54** for unboxing/review (64 videos), **$48** for tutorial/demo (12) and **$31** for music performance (10)",
     [(S("q7_content_type", "gmv_per_1k_views_median", content_type="unboxing_review"), usd0),
      (S("q7_content_type", "n_videos", content_type="unboxing_review"), integer),
      (S("q7_content_type", "gmv_per_1k_views_median", content_type="tutorial_demo"), usd0),
      (S("q7_content_type", "n_videos", content_type="tutorial_demo"), integer),
      (S("q7_content_type", "gmv_per_1k_views_median", content_type="performance_cover"), usd0),
      (S("q7_content_type", "n_videos", content_type="performance_cover"), integer)]),
    ("**$198** per 1,000 views (n=5; ratio to unboxing 3.68, 90% CI 0.71 to 7.84)",
     [(S("q7_content_type", "gmv_per_1k_views_median", content_type="comparison"), usd0),
      (S("q7_content_type", "n_videos", content_type="comparison"), integer)]
     + [(S("q7_ratio_vs_unboxing", c, comparison="comparison / unboxing_review"), num2)
        for c in ["ratio_of_medians", "ci90_low", "ci90_high"]]),
    ("ratio is 0.89 (90% CI 0.59 to 1.95)",
     [(S("q7_ratio_vs_unboxing", c, comparison="tutorial_demo / unboxing_review"), num2)
      for c in ["ratio_of_medians", "ci90_low", "ci90_high"]]),
    ("6 of the 12 tutorial labels are low-confidence",
     [(S("q7_content_type", "n_low_confidence", content_type="tutorial_demo"), integer),
      (S("q7_content_type", "n_videos", content_type="tutorial_demo"), integer)]),
    ("11 of 114 videos could not be used (no longer watchable, or not promoting the product), and their median GMV ($1,600) was higher than the $789",
     [(S("q7_label_coverage", "count", item="not_watchable_or_other"), integer),
      (S("q7_label_coverage", "count", item="audio_videos_in_sheet"), integer),
      (S("q7_excluded_check", "median_video_gmv_usd", group="not_watchable_or_other"), usd0),
      (S("q7_excluded_check", "median_video_gmv_usd", group="used"), usd0)]),
    ("8 of the 10 music-performance videos are from Micro creators",
     [(S("q7_type_by_tier", "Micro", content_type="performance_cover"), integer),
      (S("q7_content_type", "n_videos", content_type="performance_cover"), integer)]),
    ("6 of the 12 tutorial videos are from Mid creators",
     [(S("q7_type_by_tier", "Mid", content_type="tutorial_demo"), integer),
      (S("q7_content_type", "n_videos", content_type="tutorial_demo"), integer)]),
    ("75% of GMV comes from the top 14 creators ranked by GMV, and only 2 of them are among the 14 with the most followers (Q1)",
     [(S("q1_concentration", "gmv_share", top_pct_of_creators=20), pct),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_also_top_by_followers", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer)]),
    # October robustness check (src/october_check.py)
    ("Total October GMV was 3% of the December windows ($31,650 vs $1,064,981). Only 25 of 70 creators",
     [(S("oct_vs_dec_totals", "oct_to_dec_ratio"), pct),
      (S("oct_vs_dec_totals", "total_gmv_oct_usd"), usd0),
      (S("oct_vs_dec_totals", "total_gmv_dec_usd"), usd0),
      (S("oct_sellers_by_tier", "n_with_oct_gmv", tier="All main tiers"), integer),
      (S("oct_sellers_by_tier", "n", tier="All main tiers"), integer)]),
    ("12 of 24 Nano, 8 of 24 Micro and 5 of 22 Mid",
     [x for t in ["Nano", "Micro", "Mid"]
      for x in [(S("oct_sellers_by_tier", "n_with_oct_gmv", tier=t), integer),
                (S("oct_sellers_by_tier", "n", tier=t), integer)]]),
    ("Of the 24 October sellers with ranking-list data, only 9 had audio at 50% or more",
     [(S("oct_audio_share", "n_with_audio_share"), integer),
      (S("oct_audio_share", "n_audio_share_ge_0_5"), integer)]),
    ("the top 20% (14 of 70) produced 97% of October GMV (90% CI 91% to 99%)",
     [(S("oct_q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("oct_q1_concentration", "of_total_n", top_pct_of_creators=20), integer),
      (S("oct_q1_concentration", "gmv_share", top_pct_of_creators=20), pct),
      (S("oct_q1_concentration", "ci90_low", top_pct_of_creators=20), pct),
      (S("oct_q1_concentration", "ci90_high", top_pct_of_creators=20), pct)]),
    ("median $0.091, vs $0.015 for Micro and $0.0080 for Mid; Nano / Mid is 11.39 times (90% CI 1.65 to 281.24)",
     [(S("oct_q2_efficiency_by_tier", "median", tier="Nano"), usd3),
      (S("oct_q2_efficiency_by_tier", "median", tier="Micro"), usd3),
      (S("oct_q2_efficiency_by_tier", "median", tier="Mid"), usd4),
      (S("oct_q2_tier_ratios", "ratio_of_medians", comparison="Nano / Mid"), num2),
      (S("oct_q2_tier_ratios", "ci90_low", comparison="Nano / Mid"), num2),
      (S("oct_q2_tier_ratios", "ci90_high", comparison="Nano / Mid"), num2)]),
    ("More posts still go with more GMV (ρ = 0.69, 90% CI 0.45 to 0.84)",
     [(S("oct_q4_posting_spearman", c, y="gmv_30d_usd", group="All main tiers"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("Commission rate still shows no link to GMV (ρ = -0.04, 90% CI -0.40 to 0.34)",
     [(S("oct_q5_spearman", c, x="avg_commission_rate", y="gmv_30d_usd"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("does not appear in October (ρ = -0.13, 90% CI -0.47 to 0.25)",
     [(S("oct_q4_posting_spearman", c, y="gmv_per_video", group="All main tiers"), num2)
      for c in ["spearman_rho", "ci90_low", "ci90_high"]]),
    ("LIVE (Q3) rests on 1 Nano creator in October",
     [(S("oct_q3_live_share_by_tier", "n_with_any_live_gmv", tier="Nano"), integer)]),
    ("for 70 of 72 creators. For creators with sales in both, the ranking list's GMV was a median 1.04 times the creator page's, up to 3.43 times. With only 5 Mid sellers",
     [(S("oct_source_agreement", "n_same_zero_status"), integer),
      (S("oct_source_agreement", "n_creators"), integer),
      (S("oct_source_agreement", "median_rank_to_core_ratio"), num2),
      (S("oct_source_agreement", "max_ratio"), num2),
      (S("oct_sellers_by_tier", "n_with_oct_gmv", tier="Mid"), integer)]),
    ("but only 25 of the 70 creators sold anything in October",
     [(S("oct_sellers_by_tier", "n_with_oct_gmv", tier="All main tiers"), integer),
      (S("oct_sellers_by_tier", "n", tier="All main tiers"), integer)]),
    # October-list pool (src/october_pool.py)
    ("which gave 149 creators with 1K+ followers",
     [(S("oct_pool_overview", "n_listed", tier="All main tiers"), integer)]),
    ("Only 1 of the 149 is in the main sample",
     [(S("oct_pool_overview", "n_in_main_sample", tier="All main tiers"), integer),
      (S("oct_pool_overview", "n_listed", tier="All main tiers"), integer)]),
    ("Only 19 of the 149 had audio at 50% or more of October GMV (9 Nano, 9 Micro, 1 Mid)",
     [(S("oct_pool_overview", "n_share_ge_0_5", tier="All main tiers"), integer),
      (S("oct_pool_overview", "n_listed", tier="All main tiers"), integer)]
     + [(S("oct_pool_overview", "n_share_ge_0_5", tier=t), integer) for t in ["Nano", "Micro", "Mid"]]),
    ("the top 20% produced 89% of October GMV (90% CI 66% to 93%)",
     [(S("oct_pool_comparison", c, group="October-list pool, audio share >= 0.5"), pct) for c in ["top20pct_gmv_share", "top20_ci90_low", "top20_ci90_high"]]),
    ("(median $0.65 vs $0.24), but the interval for the ratio, 2.71 times (90% CI 0.93 to 20.19)",
     [(S("oct_pool_comparison", "median_gmv_per_follower_Nano", group="October-list pool, audio share >= 0.5"), usd2),
      (S("oct_pool_comparison", "median_gmv_per_follower_Micro", group="October-list pool, audio share >= 0.5"), usd2)]
     + [(S("oct_pool_comparison", c, group="October-list pool, audio share >= 0.5"), num2)
        for c in ["nano_to_micro_ratio", "nano_to_micro_ci90_low", "nano_to_micro_ci90_high"]]),
    ("because only 1 Mid creator on the October list was audio-focused",
     [(S("oct_pool_comparison", "n_Mid", group="October-list pool, audio share >= 0.5"), integer)]),
    ("(19 audio-focused creators, only 1 of them Mid)",
     [(S("oct_pool_comparison", "n", group="October-list pool, audio share >= 0.5"), integer),
      (S("oct_pool_comparison", "n_Mid", group="October-list pool, audio share >= 0.5"), integer)]),
    # Sample
    ("I analyzed 70 US TikTok Shop creators",
     [(S("q1_concentration", "of_total_n", top_pct_of_creators=20), integer)]),
    ("24 Nano, 24 Micro and 22 Mid creators",
     [(S("sample_overview", "n", tier=t), integer) for t in ["Nano", "Micro", "Mid"]]),
    ("Mid (100K-1M): all 22 qualifying creators", [(S("sample_overview", "n", tier="Mid"), integer)]),
    ("Only 2 Macro creators", [(S("sample_overview", "n", tier="Macro"), integer)]),
    ("70 creators (24 Nano, 24 Micro, 22 Mid)",
     [(S("q1_concentration", "of_total_n", top_pct_of_creators=20), integer)]
     + [(S("sample_overview", "n", tier=t), integer) for t in ["Nano", "Micro", "Mid"]]),
]

# README key findings (README.md) - same sources as the report
README_CLAIMS: list[tuple[str, list]] = [
    ("(14 of 70) produced 75% of GMV (90% CI 67% to 79%). Only 2 of these 14",
     [(S("q1_concentration", "n_creators", top_pct_of_creators=20), integer),
      (S("q1_concentration", "of_total_n", top_pct_of_creators=20), integer),
      (S("q1_concentration", "gmv_share", top_pct_of_creators=20), pct),
      (S("q1_concentration", "ci90_low", top_pct_of_creators=20), pct),
      (S("q1_concentration", "ci90_high", top_pct_of_creators=20), pct),
      (S("q1_concentration", "n_also_top_by_followers", top_pct_of_creators=20), integer),
      (S("q1_concentration", "n_creators", top_pct_of_creators=20), integer)]),
    ("$1.63 for Nano, $0.17 for Micro and $0.021 for Mid",
     [(S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Nano"), usd2),
      (S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Micro"), usd2),
      (S("q2_efficiency_by_tier", "median", metric="gmv_per_follower", tier="Mid"), usd3)]),
    ("Mid ($115) is above Micro ($54)",
     [(S("q2_efficiency_by_tier", "median", metric="gpm", tier="Mid"), usd0),
      (S("q2_efficiency_by_tier", "median", metric="gpm", tier="Micro"), usd0)]),
    ("(Spearman ρ = 0.52 with total GMV, ρ = -0.35 with GMV per posted video)",
     [(S("q4_posting_spearman", "spearman_rho", y="gmv_30d_usd", group="All main tiers"), num2),
      (S("q4_posting_spearman", "spearman_rho", y="gmv_per_video", group="All main tiers"), num2)]),
    ("(ρ = -0.04), while higher-priced products go with higher GMV (ρ = 0.40)",
     [(S("q5_spearman", "spearman_rho", x="avg_commission_rate", y="gmv_30d_usd"), num2),
      (S("q5_spearman", "spearman_rho", x="avg_product_price_usd", y="gmv_30d_usd"), num2)]),
    ("Nano 1K-10K followers (24), Micro 10K-100K (24), Mid 100K-1M (22)",
     [(S("sample_overview", "n", tier=t), integer) for t in ["Nano", "Micro", "Mid"]]),
    ("Macro (1M+) had only 2 qualifying creators", [(S("sample_overview", "n", tier="Macro"), integer)]),
    ("**70 US TikTok Shop creators",
     [(S("q1_concentration", "of_total_n", top_pct_of_creators=20), integer)]),
]

NUMBER = re.compile(r"-?\$?\d[\d,]*\.?\d*%?")


def check(report_text: str, claims: list[tuple[str, list]] | None = None) -> list[str]:
    problems = []
    for text, sources in (CLAIMS if claims is None else claims):
        if text not in report_text:
            problems.append(f"text not found in report: {text!r}")
            continue
        written = [n for n in NUMBER.findall(text)]
        expected = [fmt(src.value()) for src, fmt in sources]
        # every expected number must appear in the claim text, in order
        pos = 0
        for e in expected:
            idx = text.find(e, pos)
            if idx < 0:
                problems.append(f"{text!r}: table gives {e}, report numbers are {written}")
                break
            pos = idx + len(e)
    return problems


def main() -> int:
    failed = False
    for name, path, claims in [("Report", REPORT, CLAIMS), ("README", README, README_CLAIMS)]:
        problems = check(path.read_text(), claims)
        if problems:
            failed = True
            print(f"{name} does not match the summary tables:")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"OK ({name}): {len(claims)} claims checked, all numbers match reports/summary_tables/.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
