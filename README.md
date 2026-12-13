# TikTok Shop Creator Growth: US Audio Electronics

What separates high-GMV creators from the rest, and what can a Creator Manager do about it? This project looks at **70 US TikTok Shop creators who mainly sell audio electronics** (headphones, speakers, microphones), compares three follower tiers, and turns the results into three testable growth programs.

**Read the report:** [Creator Growth Playbook](reports/creator_growth_playbook.md)

**Interactive dashboard:** [trippleway.github.io/tiktok-shop-creator-analysis](https://trippleway.github.io/tiktok-shop-creator-analysis/). Filter the results by tier, read every summary table, or ask a question in plain English. Claude answers "Ask the data" questions from the summary tables only and names the tables it used.

## Key findings

- **A few creators drive most of the GMV.** The top 20% of creators ranked by GMV (14 of 70) produced 75% of GMV (90% CI 67% to 79%). Only 2 of these 14 are also among the 14 creators with the most followers.
- **Smaller creators earn more per follower; Mid creators convert views well.** Median 28-day GMV per follower is $1.63 for Nano, $0.17 for Micro and $0.021 for Mid. Per 1,000 video views, Mid ($115) is above Micro ($54).
- **More posts go with more GMV, but less per post** (Spearman ρ = 0.52 with total GMV, ρ = -0.35 with GMV per posted video).
- **Commission rate shows no link to GMV** (ρ = -0.04), while higher-priced products go with higher GMV (ρ = 0.40).
- **Robustness:** the main windows include Black Friday. A pre-holiday re-read (1-28 October) and a smaller pool drawn from October lists point the same way on concentration and per-follower efficiency. Mid's strong conversion could only be checked for December.

All results are associations in a small sample, not causes. The recommendations are framed as tests to run.

![Q1: GMV concentration](reports/figures/q1_gmv_concentration.png)

![Q2: efficiency by tier](reports/figures/q2_efficiency_by_tier.png)

![Q4: posting volume vs GMV](reports/figures/q4_posting_vs_gmv.png)

## Questions

| # | Question | Main output |
|---|---|---|
| Q1 | How concentrated is GMV across creators? | Pareto curve, top-20% share |
| Q2 | How do GMV per follower and GMV per 1,000 views (GPM) differ by tier? | Tier medians and ratios |
| Q3 | How much GMV comes from LIVE vs video? | LIVE share by tier |
| Q4 | Does posting volume go with GMV? | Spearman correlations |
| Q5 | Do product price and commission rate go with GMV? | Price bands, Spearman correlations |
| Q7 | Which content type (unboxing, tutorial, comparison...) earns most per view? | Hand-labeled videos |

(Q6, on cross-border sellers, was dropped: every creator's main store was US-registered, so there was no comparison group.)

## Data and method

- **Source:** [FastMoss](https://www.fastmoss.com), a third-party TikTok Shop analytics tool. Every value is a FastMoss estimate, not official TikTok data.
- **Collection:** read by hand, page by page, in a browser. No scraping and no internal APIs. Every step and decision is logged in [`data/collection_log.md`](data/collection_log.md).
- **Sample:** creators from FastMoss's US "Top Selling" lists for 10 audio subcategories, with at least 50% of 28-day GMV from audio. Tiers: Nano 1K-10K followers (24), Micro 10K-100K (24), Mid 100K-1M (22). Macro (1M+) had only 2 qualifying creators and is excluded from comparisons.
- **Statistics:** medians, Spearman correlations and 90% bootstrap intervals. No significance tests.
- **Number check:** every number in the report is tied to a cell in `reports/summary_tables/` and checked automatically (`python -m src.check_report`).

**Raw data is not included.** FastMoss's terms do not allow redistributing it, so this repository only has aggregated tables and charts. Creator handles are not published.

## Limitations

- Third-party estimates; a spot check confirmed the values were copied correctly, not that FastMoss is accurate.
- 70 creators, one category, one market, 28-day windows that include Black Friday.
- Creators come from top-seller lists, so creators with few sales are missing.
- Associations only: for example, creators who post more may already have more demand.

See the report for the full list.

## Repository layout

```
reports/
  creator_growth_playbook.md   the report
  figures/                     charts (real data)
  summary_tables/              aggregated tables behind every number in the report
src/
  validate.py, metrics.py      input checks and derived metrics
  analysis.py, charts.py       Q1-Q5 analysis and charts
  labels.py                    Q7 hand-labeled content types
  october_check.py             October re-read of the same creators
  october_pool.py              October-list pool check
  check_report.py              ties report numbers to the tables
  build_dashboard.py           builds the dashboard and the Ask the data tables
  dashboard_template.html      dashboard page template
  make_synthetic.py            synthetic test data (development only)
data/
  collection_log.md            how the data was collected
  raw/creators_template.csv    blank input template (real data is git-ignored)
  sample/                      synthetic test data, every row marked SYNTHETIC
docs/index.html                interactive dashboard (GitHub Pages; aggregates only)
worker/                        Cloudflare Worker for "Ask the data" (setup in worker/README.md)
tests/                         pytest suite
run_all.py                     runs the whole pipeline
DEV_GUIDE.md                   development plan and decisions (in Chinese)
```

## How to run

Tested with Python 3.13.

```bash
pip install -r requirements.txt
```

Run the pipeline on the synthetic test data (the only data in this repository). Charts carry a "SYNTHETIC DATA - NOT REAL" watermark and go to `reports/_synthetic/`, which is git-ignored:

```bash
python run_all.py --data data/sample/synthetic_creators.csv --synthetic
```

Run the tests:

```bash
python -m pytest -q
```

With the real data in `data/raw/` (not included), `python run_all.py --data data/raw/creators.csv` rebuilds every table and chart, and `python -m src.check_report` confirms the report still matches them. The pipeline refuses to mix synthetic and real rows.

Rebuild the dashboard from the summary tables:

```bash
python -m src.build_dashboard
```
