"""Run the whole pipeline: validate -> metrics -> summary tables -> charts.

    python run_all.py --data data/raw/creators.csv
    python run_all.py --data data/sample/synthetic_creators.csv --synthetic

Real runs write public outputs to reports/figures/ and reports/summary_tables/,
and per-creator outputs to data/processed/ (git-ignored).
Synthetic runs write everything under reports/_synthetic/ (git-ignored) and
watermark every chart, so fake data can never overwrite or pass for real results.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from src.analysis import run_analysis, run_q7
from src.charts import ChartContext, chart_q7, make_all_charts
from src.labels import join_labels, load_labels
from src.metrics import add_metrics
from src.validate import load_and_validate

ROOT = Path(__file__).resolve().parent
DEFAULT_SCREENING = ROOT / "data" / "raw" / "screening_qualified.csv"
DEFAULT_VIDEOS = ROOT / "data" / "raw" / "creator_videos.csv"
DEFAULT_LABELS = ROOT / "data" / "raw" / "video_labels_manual.xlsx"
SOURCE_NAMES = {"fastmoss": "FastMoss", "kalodata": "Kalodata", "synthetic": "SYNTHETIC"}


def output_dirs(synthetic: bool) -> dict[str, Path]:
    if synthetic:
        base = ROOT / "reports" / "_synthetic"
        return {"figures": base / "figures", "tables": base / "summary_tables", "private": base / "processed"}
    return {
        "figures": ROOT / "reports" / "figures",
        "tables": ROOT / "reports" / "summary_tables",
        "private": ROOT / "data" / "processed",
    }


def source_note(metrics: pd.DataFrame, synthetic: bool) -> str:
    if synthetic:
        return "Source: SYNTHETIC test data, not real"
    sources = sorted({SOURCE_NAMES.get(s, s) for s in metrics["data_source"].dropna()})
    dates = sorted(metrics["collected_date"].dropna().unique())
    when = dates[0] if len(dates) == 1 else f"{dates[0]} to {dates[-1]}"
    return f"Source: {' / '.join(sources)} third-party estimates (last 28 days), collected {when}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the full creator analysis pipeline.")
    parser.add_argument("--data", required=True, help="creators CSV")
    parser.add_argument("--synthetic", action="store_true", help="input is synthetic (dev) data")
    parser.add_argument("--screening", type=Path, default=None,
                        help="screening list for the sensitivity check (default: data/raw/screening_qualified.csv)")
    parser.add_argument("--labels", type=Path, default=None,
                        help="hand-labeled content types for Q7 (default: data/raw/video_labels_manual.xlsx)")
    parser.add_argument("--videos", type=Path, default=None,
                        help="per-video data for Q7 (default: data/raw/creator_videos.csv)")
    args = parser.parse_args(argv)

    # 1. Validate
    result = load_and_validate(args.data, synthetic=args.synthetic)
    print(result.report())
    if not result.ok:
        print("\nStopped: fix the validation errors first.")
        return 1

    # 2. Metrics
    metrics = add_metrics(result.data)
    dirs = output_dirs(args.synthetic)
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(dirs["private"] / "creators_metrics.csv", index=False)

    # 3. Summary tables (sensitivity check only for real data)
    screening = None
    screening_path = args.screening or (None if args.synthetic else DEFAULT_SCREENING)
    if screening_path is not None and Path(screening_path).exists():
        screening = pd.read_csv(screening_path)
    tables = run_analysis(metrics, screening)
    for name, table in tables.items():
        folder = dirs["private"] if name.endswith("_private") else dirs["tables"]
        table.to_csv(folder / f"{name}.csv", index=False)

    # 4. Charts
    ctx = ChartContext(source_note=source_note(metrics, args.synthetic), synthetic=args.synthetic)
    charts = make_all_charts(metrics, tables, ctx, dirs["figures"])

    # 5. Q7 content type (real data only: there are no synthetic hand labels)
    labels_path = args.labels or (None if args.synthetic else DEFAULT_LABELS)
    videos_path = args.videos or (None if args.synthetic else DEFAULT_VIDEOS)
    if labels_path is not None and Path(labels_path).exists() and videos_path is not None and Path(videos_path).exists():
        videos = pd.read_csv(videos_path, dtype=str, keep_default_na=False)
        labeled = join_labels(load_labels(labels_path), videos)
        labeled = labeled.merge(metrics[["creator_handle", "tier"]].astype({"tier": str}), on="creator_handle", how="left")
        q7_tables = run_q7(labeled)
        for name, table in q7_tables.items():
            folder = dirs["private"] if name.endswith("_private") else dirs["tables"]
            table.to_csv(folder / f"{name}.csv", index=False)
        charts.append(chart_q7(labeled, q7_tables["q7_content_type"], ctx, dirs["figures"] / "q7_content_type.png"))
    else:
        print("\nQ7 skipped: no hand-labeled content types found.")

    # 6. October robustness check (real data only, needs the October raw files)
    october_files = [ROOT / "data" / "raw" / f for f in ("october_core_raw.json", "october_rank_raw.json")]
    if not args.synthetic and all(f.exists() for f in october_files):
        from src.october_check import run as run_october
        for name, table in run_october().items():
            folder = dirs["private"] if name.endswith("_private") else dirs["tables"]
            table.to_csv(folder / f"{name}.csv", index=False)
        print("\nOctober robustness check written (oct_*.csv).")
        if (ROOT / "data" / "raw" / "october_pool_raw.json").exists():
            from src.october_pool import run as run_pool
            for name, table in run_pool().items():
                folder = dirs["private"] if name.endswith("_private") else dirs["tables"]
                table.to_csv(folder / f"{name}.csv", index=False)
            print("October-list pool check written (oct_pool_*.csv).")

    label = "SYNTHETIC " if args.synthetic else ""
    print(f"\nDone ({label}data, {len(metrics)} creators).")
    print(f"  Summary tables -> {dirs['tables']}")
    print(f"  Charts ({len(charts)}) -> {dirs['figures']}")
    print(f"  Per-creator outputs (private) -> {dirs['private']}")
    outliers = tables["outliers_to_recheck_private"]
    if not outliers.empty:
        print(f"\n{len(outliers)} value(s) flagged to re-check at the source "
              f"(see {dirs['private'] / 'outliers_to_recheck_private.csv'}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
