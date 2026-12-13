# Data Collection Log

> Record exactly how the data was collected so the sampling can be reproduced and audited.
> Raw data (`data/raw/creators.csv`) is NOT committed to this repository.

## 1. Overview

| Item | Value |
|---|---|
| Tool used | FastMoss (Pro plan), Creator Search > Top Selling |
| Collection date(s) | 2026-12-08 (screening) |
| Region / market | US only |
| Category | audio_electronics (headphones, speakers, microphones; music accessories included) — tool path: Phones & Electronics > Audio & Video, 10 subcategories checked (Earphones & Headphones, Speakers, Microphones, MP3 & MP4 Players, CD & DVD Players, Voice Recorders, Radio & Cassette Players, Amplifiers & Mixers, AV Receivers, Audio & Video Accessories); left out: Walkie Talkies, Projectors, Home Cinema Systems |
| Data window | FastMoss "Last 28 days" (fields keep the `_30d` names; window is 28 days) |
| Collected by | Claude via Brett's browser session, following the rules below; Brett spot-checks |

## 2. Filters Used per Tier

| Tier | Follower range | Exact filters applied in tool | # results returned | Sampling interval | # collected |
|---|---|---|---|---|---|
| Nano | 1K – 10K | US, last 28 days, 10 audio subcategories, followers <10K, E-commerce only, Exclude official shops | 5000+ (top 1,000 visible) | 500 screened → 29 at ≥0.5 (48 at ≥0.3) | 12 |
| Micro | 10K – 100K | same, followers 10K-100K | 5000+ (top 1,000 visible) | 1,000 screened → 24 at ≥0.5 (56 at ≥0.3) | 12 |
| Mid | 100K – 1M | same, followers 100K-1M | 5000+ (top 1,000 visible) | 500 screened → 13 at ≥0.5 (19 at ≥0.3) | 12 |
| Macro | 1M+ | same, followers >1M | 5000+ (top 1,000 visible) | 1,000 screened → 2 at ≥0.5 (4 at ≥0.3) | 2 |

## 3. Sampling Method

- Visible range: the Pro plan shows only the first 100 pages (top 1,000 creators, 10 per page). Pages 101+ are blurred behind a paywall and their underlying values are placeholder data; they were NOT used.
- Screening: Nano and Mid: 50 of the 100 visible pages (500 creators spread across ranks 1-1,000): pages 1, 6, 11, ..., 96, plus 3, 8, ..., 98 and 10, 20, ..., 100. Micro and Macro: all 100 pages (1,000 creators), because 500 did not yield 12 at >= 0.5. Screening used only list-page columns (audio GMV, Total GMV, followers).
- Selection rule: qualifying creators are sorted by rank; if more than 12 qualify, take positions floor(i * n / 12) for i = 0..11 (evenly spread, starting from the 1st). If 12 or fewer qualify, take all.
- Screening results: `data/raw/screening_qualified.csv` (all qualifiers) and `data/raw/sample_selected.csv` (final sample). Both are git-ignored.
- Default sort order used: FastMoss "Top Selling" tab, sorted by audio-category Units sold (descending). Sample therefore represents creators within the top 1,000 audio sellers of each tier, not all creators.
- Inclusion rule: at least 1 shoppable video or 1 shoppable LIVE in the past 30 days
- Category rule (audio-focused creators only):
  - Primary: audio-category GMV / total GMV >= 0.5 over the last 28 days, same threshold for all tiers (recorded in `audio_gmv_share`; computed from the FastMoss list columns `GMV` / `Total GMV`)
  - Threshold history: briefly lowered to 0.3 after a small check; after widening the screen, Nano/Micro/Mid each had 12+ creators at >= 0.5, so 0.5 was restored. `screening_qualified.csv` keeps everyone >= 0.3 for a Phase 3 sensitivity check.
  - Fallback (no per-product GMV available): >= 3 of top-5 products by GMV are audio; `audio_gmv_share` left blank, `notes` = `top5: 3/5 audio`
  - Counts as audio: headphones, earbuds, speakers, microphones, audio interfaces, music accessories (cables, tuners, etc.)
  - Does not count: phones, chargers, computer peripherals; ambiguous items judged by main use and noted
  - # creators judged by fallback rule: 0. Every creator had list-page audio GMV and Total GMV, so `audio_gmv_share` is filled for all 72 rows.
- Tier filter: FastMoss "Total followers" preset buckets (<10K, 10K-100K, 100K-1M, >1M). Final tier is assigned in code from the recorded `followers` value, so boundary cases follow the code, not the tool.
- Nano rule: the tool's <10K bucket includes creators under 1K followers. When the interval lands on a creator with < 1,000 followers, skip them and log it below as `followers < 1K`. Keep counting the interval from the skipped position; do not restart the count.
- Creators skipped and why: none. Selection was made from the list of qualifiers, and no creator in `screening_qualified.csv` (141 rows), the original sample (38) or the expansion (34) has fewer than 1,000 followers, so no selected position had to be skipped.

- Analysis decision: main analysis uses three tiers (Nano, Micro, Mid). It started at n=36 (12 per tier) and was expanded to n=70 (Nano 24, Micro 24, Mid 22) on 2026-12-10; see section 7. The 2 Macro creators are kept only as case notes, excluded from tier comparisons and Q1.

## 4. Field Availability Notes

Detail fields were read from each creator's FastMoss profile page (all panels default to "Last 28 days"), 2026-12-08. Raw page values: `data/raw/detail_raw.jsonl`; final table: `data/raw/creators.csv` (both git-ignored).

| Field | Source on FastMoss profile | Note |
|---|---|---|
| `gmv_30d_usd`, `video_gmv_30d_usd`, `live_gmv_30d_usd` | Market Overview: GMV / Shoppable Video GMV / Ecommerce LIVE GMV | All categories, not audio only |
| `items_sold_30d` | Core data: Last 28 days Units Sold | |
| `videos_30d` | "Total volume of videos posted in last 28 days" | Includes non-shoppable videos; FastMoss does not give a 28-day shoppable-only count |
| `lives_30d` | LIVE Analytics: Number of LIVEs | |
| `total_video_views_30d` | **left blank** | FastMoss "Total Views" covers all videos and is not limited to 28 days, so it cannot be used for GPM |
| `fm_video_gpm_low_usd` / `_high_usd` (extra) | "E-com Video GPM (Last 28 days)" range | Use instead of a self-computed GPM |
| `shoppable_videos_fm` (extra) | Video Analytics: Shoppable Videos | Period unclear (appears cumulative); reference only |
| `engagement_rate` | Video Analytics: Avg. Engagement Rate | Converted from % to 0-1 |
| `avg_product_price_usd` | Promoted Products List, page 1 (top 5 by units) | Units-weighted mean; price ranges use the midpoint |
| `avg_commission_rate` | same list | GMV-weighted mean of listed commission ratios |
| `main_content_type` | derived | live share >= 0.7 → live; <= 0.3 → video; else mixed |
| `seller_origin` | Top collaborative store's region | All 38 top stores in the original sample show "United States" → `local`. After the 2026-12-10 expansion: 71 of 72 `local`, 1 `unknown` |


### Per-video data (for Q7), collected 2026-12-08

File: `data/raw/creator_videos.csv` (raw page values in `data/raw/videos_raw.jsonl`; both git-ignored, never published).

- Source: the "Video List" table on each creator's FastMoss profile, period "Last 28 days", Ads Status "All".
- Order: FastMoss default sort, which is **Units Sold, descending** (checked in the table header).
- Rule: from page 1 of that list, keep only rows whose Video Type is "Shoppable Video", and take the first 3. If fewer than 3 exist, record what exists. "Non-ecommerce Videos" are skipped.
- Fields are copied as shown: caption text, publish date, Video GMV, Views. Units sold and FastMoss's "AD" label go in `notes`.
- A caption that FastMoss shows as empty (only the "AD" label) is left blank.
- Result: 87 videos from 33 creators. 5 creators have no shoppable video posted in the 28-day window (Mid creator A, Mid creator B, Mid creator C, Micro creator A, Micro creator B); their 28-day GMV comes from older videos or LIVE.
- `product_name` / `product_is_audio` (added 2026-12-09): re-read from the "Promoted Product" cell of the same FastMoss Video List (Last 28 days), matched to each existing row by publish date + caption start (list order when two rows tie); every video showed 1 linked product. Names longer than 110 characters are truncated (noted). `product_is_audio` follows DEV_GUIDE 3.1 (headphones, earbuds, speakers, microphones, sound cards = yes; phones, chargers, peripherals, other goods = no; hybrids = unsure with reason; Brett decided 2026-12-09 that the 2 hybrids (speaker stand, Bluetooth sleep bonnet) count as audio = yes). One video (Nano creator A rank 3) was no longer on page 1, so its product is blank.
- `video_url` (added 2026-12-09): each row of the FastMoss Video List links to a FastMoss video page whose ID FastMoss also shows as the TikTok link (checked on one video: the detail page links to tiktok.com/@<handle>/video/<same ID>). The ID was read from that row link and matched to existing rows by publish date + caption start (list order on ties). 85 of 87 rows have a URL; Nano creator B rank 3 and Nano creator C rank 3 were no longer on page 1, so left blank.
- No content-type labels were added here. Brett hand-labels a blind subset before any AI labels.


### Spot re-check 2026-12-09 (Nano creator A, Mid creator C)

Re-read both profiles on FastMoss (Last 28 days) one day after collection. creators.csv was not changed.

- **Nano creator A**: page now shows followers 5.3K, GMV $71.9K, Shoppable Video GMV $28.7K, LIVE GMV $43.2K, units 574, LIVEs 120. All within ~2% of stored values, so no mis-copy. However, the top-5 LIVEs by LIVE GMV ($2.4K-$3.3K each, ~100 products per LIVE) list an EUHOMY ice maker as the lead product in 4 of 5, and a DAZONE speaker in 1. LIVE GMV is likely not mostly audio; FastMoss does not split LIVE GMV by category, so the audio share of LIVE GMV cannot be measured. Overall audio_gmv_share is 0.503, just above the 0.5 cut.
- **Mid creator C**: page now shows GMV $8.7K, Video GMV $8.7K, LIVE $0, units 4 (stored 5), GPM $330.41-$446.66 (stored $317.71-$429.49, +4%). Values match. The top product is a $999 MorningBlues SonicGlass speaker (4 units, $2.9K now; 5 units, $3.6K stored). The other 4 listed products have 0 units. FastMoss's own numbers are internally inconsistent: 4-5 units cannot produce $8.7K, and the speaker's units × price ($4.0K-$5.0K) does not equal its listed GMV. The high AOV (~$1,740) is likely an artifact of FastMoss under-counting units, not a real sale price. Treat this creator's AOV as unreliable.

## 5. Spot Check (data accuracy)

- Date: 2026-12-09, done by Brett on FastMoss ("Last 28 days").
- Sample: 5 creators chosen at random with a fixed seed (`python -m src.make_spot_check`, seed 2026), at least one per main tier: Nano creator D, Micro creator C, Micro creator D, Micro creator B, Mid creator D.
- Checked: 9 creator-level fields each (followers, GMV, video GMV, LIVE GMV, units sold, videos, LIVEs, engagement rate, GPM range) plus 1 audio video each (caption, GMV, views, product, audio judgment): 65 checks in total.
- Result: 65 / 65 match. Small differences are expected because the 28-day window moved by about 1 day; none of the differences changed the order of magnitude.
- Note: FastMoss shows Micro creator D's GPM range with the higher value first (e.g., "$45.23-$44.15"); this is how the site displays it, not a copy error. Stored as low-high.
- Checklist file: `data/raw/spot_check.csv` (git-ignored).

## 6. Issues Encountered

- Macro tier: all 1,000 visible creators screened; only 2 met >= 0.5 (4 met >= 0.3). 1M+ accounts are almost all multi-category. Macro n is far below the 8 minimum; see Limitations.
- Pages 101+ show placeholder values behind a paywall; never used.
- A few creators show audio GMV slightly above Total GMV (share > 1.0, e.g., 1.006), due to estimate rounding; kept as-is.


## 7. Sample Expansion and Product Re-check, 2026-12-10

Decided by Brett on 2026-12-10: enlarge the main sample to narrow the confidence intervals, and collect the full product list (with commission) for every creator. Same method as before: pages read one at a time in Brett's own browser session (Claude in Chrome), with pauses between pages. No scraper.

**New creators (34).** Listed in `data/raw/sample_expansion_2026-12-10.csv`.
- Nano: 12 more, using the same even-spread rule (`floor(i*n/12)`) on the 17 qualifiers (audio share ≥ 0.5) from the 2026-12-08 screening that were not already chosen.
- Micro: all 12 remaining qualifiers from the 2026-12-08 screening.
- Mid: only 10 creators were added. The Mid tier was re-screened on 2026-12-10 across all 1,000 creators FastMoss shows (`screening_mid_rescan_2026-12-10.csv`), and only 10 new creators reached audio share ≥ 0.5.
- Main sample is now **Nano 24, Micro 24, Mid 22**, with Macro still at 2 (case study only), for 72 rows in total.
- The 14 Mid rescan creators with an audio share between 0.3 and 0.5 were added to `screening_qualified.csv` for the sensitivity check.

**Dates.** Profile metrics for the 34 new creators were read on 2026-12-10. The original 38 creators keep their 2026-12-08 values. Both use FastMoss's "Last 28 days" window, but the two windows are shifted by 2 days. `collected_date` records which date applies to each row.

**Product lists (`data/raw/creator_products.csv`).**
- One row per creator and product. Each row has the product id, name, price, units, GMV and launch date for the 28 days, plus the commission rate and store.
- This covers all 72 creators. The originals were re-read on 2026-12-10, so their product rows are 2 days newer than their profile rows.
- Only products with units > 0 were kept. The list stops at 60 products, and two creators reached that limit (Nano creator E with 454 products, Nano creator A with 316). For both, the products kept still cover most of the creator's GMV.
- The commission rate is the "Commission Ratio" FastMoss shows on the creator page. It may be the product's open commission rate, not the rate this creator actually earns. Read it as the rate on offer.
- A few prices are shown in EUR. They are kept as shown, with `price_currency`, and are left out of the USD price average.
- For the new creators, `avg_product_price_usd` and `avg_commission_rate` use the same top-5 rule as the originals (`src/build_expansion.py`).

**Videos.**
- Up to 3 shoppable videos per new creator, the first ones in FastMoss's default order: 87 rows in total.
- I judged `product_is_audio` from the product name using the DEV_GUIDE 3.1 rule, applying Brett's 2026-12-09 decision that hybrids count as audio. Unsure cases are explained in `notes`.
- 48 of these videos are audio products and were appended to `video_labels_manual.xlsx` as V067–V114. The 66 rows already labeled were not changed.

**Notable cases.**
- Mid creator E sells through LIVE only, so has no videos.
- Nano creator F (original sample) now shows "No Data Available" for both products and videos, so its product rows are empty.
- On the first read, Nano creator G returned 5 products. A re-read with a longer paging wait gave 27. Nano creator A went from 20 to 60 the same way.
- Other creators whose product count was a multiple of 5 were checked again. They returned the same count, so those lists were already complete.

**Issues.**
- A CAPTCHA appeared at Mid rank page 67. Brett solved it, and the scan continued with longer pauses.
- The browser extension lost its connection twice. Each time, the saved progress was checked before going on.
- Data was carried from the page to the file through the clipboard (one click per batch, then `pbpaste`). This overwrote Brett's clipboard at those moments.
- Backups of the files as they were before the expansion are in `data/raw/backup_2026-12-10/`.

## 8. October Robustness Check, 2026-12-11

Purpose: the main windows include Black Friday. Same 72 creators, re-read for **2026-10-01 to 2026-10-28**. Analysis: `src/october_check.py` (run by `run_all.py`); public tables `reports/summary_tables/oct_*.csv`.

**What was read, and where.**
- Creator page, "Core data" panel with the custom date picker set to 10-01 to 10-28: units sold, GMV, Video GMV, LIVE GMV, followers gained, Video View. Raw: `data/raw/october_core_raw.json` (git-ignored).
- Creator page, Video List with the same custom dates: number of videos (rows on the last page plus full pages before it). "No Data" = 0 videos. Micro creator A and Mid creator F were re-checked by screenshot: both really show "No data".
- Every entry was checked to carry both date ranges = `2026-10-01~2026-10-28`. Two creators (Nano creator H, Mid creator G) were first saved with the default range after the page layout moved. They were deleted and read again.
- Creator ranking list (Creator > Top Selling), filters US, E-commerce only, Exclude official shops, Dates custom 10-01 to 10-28. Each creator was searched by handle. Raw: `data/raw/october_rank_raw.json` (git-ignored).
  - With the same 10 audio subcategories as the original screening: done for the 25 creators with October Core GMV > 0.
  - With Category = All: done for all 72.

**Decisions and why.**
- The ranking list's "Total GMV" column does **not** follow a custom date range. It stays on the last 28 days (Mid creator G: October GMV $12.8K, Total GMV $62.5K, the December figure). So October audio share = ranking-list audio GMV / ranking-list all-category GMV, both from the same list and the same dates. The original screening's use of Total GMV was fine, because it used the default last-28-days window: Total GMV matched the creator page's 28-day GMV (median ratio 1.00).
- The Promoted Products list has no custom dates, so the December price rule (top-5 products) cannot be applied to October. The code computes ranking-list GMV / units as a stand-in (`oct_price_definition_check.csv`, `oct_q5_gmv_by_price_band.csv`), but the report does not cite it: that is AOV, which Brett decided on 2026-12-09 to keep out of the report (DEV_GUIDE Phase 3 decision 4).
- No October GPM. The Core "Video View" counts views on all the creator's videos, while December GPM is FastMoss's shoppable-video GPM. They are not comparable. Views are kept only in the private file.
- Commission: only the current rate exists, so the December value is reused.
- Tiers use December followers. October followers are not shown.
- Q2-Q5 use the 25 creators with October GMV > 0. Q1 uses all 70 main-tier creators.

**Source agreement.** The ranking list and the creator page agree on zero vs non-zero October GMV for 70 of 72 creators (exceptions: Micro creator A $39 on the page / $0 in the list; Nano creator I $0 / $16). For the 24 with both > 0, ranking-list GMV is a median 1.04 times the page value; 12 are within 10%. The largest gaps are Micro creator D (3.4x) and Micro creator E (2.3x). The page value for Micro creator E was re-read and confirmed (22 units). FastMoss rounds values to 0.1K above $1,000.

**Issues.**
- No CAPTCHA appeared.
- Data went from the page to the files via the clipboard (one click each for the two files), which overwrote Brett's clipboard at those moments.

## 9. October-list Pool (light sample check), 2026-12-12

Purpose: section 8 re-reads the same creators, who were chosen from holiday-season lists, so it tests the period but not the sample. This check draws creators from the **October** rank lists instead and asks whether Q1 (concentration) and Q2 (GMV per follower by tier) look alike. Brett chose this light check over a full re-sample, which could not be finished before the FastMoss trial ends. Analysis: `src/october_pool.py` (run by `run_all.py`); public tables `reports/summary_tables/oct_pool_*.csv`.

**What was read.** Raw: `data/raw/october_pool_raw.json` (git-ignored).
- Creator ranking list (Creator > Top Selling), Dates custom 2026-10-01 to 10-28, US, the same 10 audio subcategories as the original screening, E-commerce only, Exclude official shops, plus one Total-followers bucket per tier (<10K, 10K-100K, 100K-1M). Sorted by Units sold (descending, the default). Pages 1, 21, 41, 61 and 81 per tier (ranks 1-10, 201-210, 401-410, 601-610, 801-810): 150 rows, 150 different creators. All pages are inside the free top 1,000.
- The same list with Category = All and the follower filter cleared (dates still October), searched by handle for each of the 150: October all-category GMV and units. All 150 searches matched the handle exactly.

**Rules fixed before looking at results.** Audio share = audio GMV / all-category GMV, both from the ranking list for the same dates. Qualifies at share >= 0.5 (0.3 also shown). Tier from the follower count on the list; 1 creator under 1K followers has no tier and is left out (149 remain). Q1 and Q2 use October all-category GMV. A tier median or ratio built on fewer than 2 creators is left blank.

**Results (`oct_pool_overview.csv`, `oct_pool_comparison.csv`).**
- Overlap with the main sample: 1 of 149 (a Mid creator with audio share 0.20, so not a qualifier). Its numbers matched the 2026-12-11 reading exactly (94 units, $2.2K all-category, $438.47 audio).
- Share >= 0.5: 19 of 149 (Nano 9, Micro 9, Mid 1). Median audio share: Nano 0.27, Micro 0.17, Mid 0.03.
- Q1 among the 19: top 20% produced 89% of October GMV (90% CI 66% to 93%).
- Q2 among the 19: median GMV per follower Nano $0.65, Micro $0.24. Nano / Micro 2.71 (90% CI 0.93 to 20.19). Mid has 1 creator, so it is not compared.

**Issues.**
- No CAPTCHA appeared.
- Data went from the page to the file via the clipboard (two clicks), which overwrote Brett's clipboard at those moments.
