"""Load and validate the hand-collected creator CSV (and the optional per-video CSV).

Every problem is reported with the spreadsheet line number, the column and a
plain-language explanation, so it can be fixed directly in the CSV.

Values are never silently "fixed": e.g. a commission rate entered as 15 is
flagged with a hint to change it to 0.15, but it is not converted.

Usage:
    python -m src.validate data/raw/creators.csv
    python -m src.validate data/raw/creators.csv --videos data/raw/creator_videos.csv
    python -m src.validate data/sample/synthetic_creators.csv --synthetic
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from src import schema

ERROR = "ERROR"
WARNING = "WARNING"

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Issue:
    level: str  # ERROR or WARNING
    line: int | None  # spreadsheet line number (header = line 1); None = whole file
    column: str | None
    message: str

    def __str__(self) -> str:
        where = []
        if self.line is not None:
            where.append(f"line {self.line}")
        if self.column is not None:
            where.append(f"column '{self.column}'")
        location = ", ".join(where) if where else "file"
        return f"[{self.level}] {location}: {self.message}"


@dataclass
class ValidationResult:
    data: pd.DataFrame  # parsed data (numbers converted, blanks -> NaN)
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.level == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.level == WARNING]

    @property
    def ok(self) -> bool:
        return not self.errors

    def report(self) -> str:
        if not self.issues:
            return f"OK: {len(self.data)} rows, no problems found."
        # Errors first, then warnings; each group in spreadsheet order (file-level last).
        ordered = sorted(
            self.issues,
            key=lambda i: (i.level != ERROR, i.line is None, i.line or 0),
        )
        lines = [str(i) for i in ordered]
        lines.append(
            f"\nSummary: {len(self.errors)} error(s), {len(self.warnings)} warning(s) "
            f"in {len(self.data)} rows."
        )
        if self.errors:
            lines.append("Fix the errors above in the CSV and run validation again.")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _line(idx: int) -> int:
    """DataFrame row index -> spreadsheet line number (header is line 1)."""
    return int(idx) + 2


def _read_raw(path: str | Path) -> pd.DataFrame:
    """Read every cell as a stripped string so blanks stay distinguishable from 0."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)
    df.columns = [c.strip() for c in df.columns]
    return df.apply(lambda col: col.str.strip())


def _number_hint(raw: str) -> str:
    """Explain why a cell could not be read as a number."""
    if raw.endswith("%"):
        return "remove the % sign and write it as a decimal (e.g. 15% -> 0.15)"
    if re.search(r"[kKmM]$", raw):
        return "write the full number instead of an abbreviation (e.g. 12.5K -> 12500)"
    if "$" in raw:
        return "remove the $ sign"
    if "," in raw:
        return "remove the thousands separators (e.g. 12,500 -> 12500)"
    return "use digits only"


def _check_columns(
    raw: pd.DataFrame,
    expected: list[str],
    issues: list[Issue],
    optional: set[str] | None = None,
) -> None:
    optional = optional or set()
    missing = [c for c in expected if c not in raw.columns and c not in optional]
    extra = [c for c in raw.columns if c not in expected]
    for col in missing:
        issues.append(Issue(ERROR, None, col, "column is missing from the header row."))
    for col in extra:
        issues.append(
            Issue(WARNING, None, col, "unexpected column (not in the data dictionary); it will be ignored.")
        )


def _check_required(raw: pd.DataFrame, required: list[str], issues: list[Issue]) -> None:
    for col in required:
        if col not in raw.columns:
            continue
        for idx in raw.index[raw[col] == ""]:
            issues.append(Issue(ERROR, _line(idx), col, "required value is blank."))


def _parse_numbers(
    raw: pd.DataFrame,
    int_cols: list[str],
    float_cols: list[str],
    issues: list[Issue],
) -> pd.DataFrame:
    """Convert numeric columns; blanks become NaN. Flag unreadable, negative and non-integer values."""
    parsed = raw.copy()
    for col in int_cols + float_cols:
        if col not in raw.columns:
            continue
        values = []
        for idx, cell in raw[col].items():
            if cell == "":
                values.append(np.nan)
                continue
            try:
                number = float(cell)
            except ValueError:
                issues.append(
                    Issue(ERROR, _line(idx), col, f"'{cell}' is not a number: {_number_hint(cell)}.")
                )
                values.append(np.nan)
                continue
            if np.isnan(number) or np.isinf(number):
                issues.append(Issue(ERROR, _line(idx), col, f"'{cell}' is not a valid number."))
                values.append(np.nan)
                continue
            if number < 0:
                issues.append(
                    Issue(ERROR, _line(idx), col, f"value {cell} is negative; counts and amounts cannot be below 0.")
                )
            if col in int_cols and not float(number).is_integer():
                issues.append(
                    Issue(ERROR, _line(idx), col, f"value {cell} should be a whole number.")
                )
            values.append(number)
        parsed[col] = pd.Series(values, index=raw.index, dtype="float64")
    return parsed


def _check_allowed(raw: pd.DataFrame, col: str, allowed: set[str], issues: list[Issue]) -> None:
    if col not in raw.columns:
        return
    options = ", ".join(sorted(allowed))
    for idx, cell in raw[col].items():
        if cell != "" and cell not in allowed:
            hint = ""
            if cell.lower() in allowed:
                hint = f" (use lowercase: '{cell.lower()}')"
            issues.append(
                Issue(ERROR, _line(idx), col, f"'{cell}' is not allowed; use one of: {options}{hint}.")
            )


def _check_dates(raw: pd.DataFrame, col: str, issues: list[Issue], today: date) -> None:
    if col not in raw.columns:
        return
    for idx, cell in raw[col].items():
        if cell == "":
            continue
        if not _DATE_RE.match(cell):
            issues.append(
                Issue(ERROR, _line(idx), col, f"'{cell}' is not in YYYY-MM-DD format (e.g. 2026-12-08).")
            )
            continue
        try:
            parsed = datetime.strptime(cell, "%Y-%m-%d").date()
        except ValueError:
            issues.append(Issue(ERROR, _line(idx), col, f"'{cell}' is not a real calendar date."))
            continue
        if parsed > today:
            issues.append(Issue(ERROR, _line(idx), col, f"date {cell} is in the future."))


def _check_source(raw: pd.DataFrame, synthetic: bool, issues: list[Issue]) -> None:
    """Keep real and synthetic data strictly apart."""
    if "data_source" not in raw.columns:
        return
    for idx, cell in raw["data_source"].items():
        if cell == "":
            continue
        is_synth = cell == schema.SYNTHETIC_SOURCE
        if is_synth and not synthetic:
            issues.append(
                Issue(
                    ERROR,
                    _line(idx),
                    "data_source",
                    "synthetic (fake) row found in a real dataset; synthetic data must never be "
                    "mixed with real results.",
                )
            )
        elif synthetic and not is_synth:
            issues.append(
                Issue(
                    ERROR,
                    _line(idx),
                    "data_source",
                    f"'{cell}' row found in a synthetic dataset; synthetic files must contain only "
                    "data_source = synthetic.",
                )
            )


def _normalize_handle(handle: str) -> str:
    return handle.strip().lstrip("@").lower()


# ---------------------------------------------------------------------------
# creators.csv
# ---------------------------------------------------------------------------


def validate_creators(
    raw: pd.DataFrame,
    synthetic: bool = False,
    today: date | None = None,
) -> ValidationResult:
    """Validate a creators table read as strings (see `_read_raw`)."""
    today = today or date.today()
    issues: list[Issue] = []

    _check_columns(raw, schema.CREATOR_COLUMNS, issues, optional=schema.CREATOR_OPTIONAL_COLUMNS)
    if raw.empty:
        issues.append(Issue(ERROR, None, None, "the file has no data rows."))
        return ValidationResult(raw.copy(), issues)

    _check_required(raw, schema.CREATOR_REQUIRED, issues)
    parsed = _parse_numbers(raw, schema.CREATOR_INT_COLUMNS, schema.CREATOR_FLOAT_COLUMNS, issues)

    # Fractions must be 0-1. Values like 15 are probably percentages: hint, don't convert.
    for col in schema.CREATOR_FRACTION_COLUMNS:
        if col not in parsed.columns:
            continue
        for idx, value in parsed[col].items():
            if pd.isna(value) or 0 <= value <= 1:
                continue
            if value < 0:
                continue  # already reported as negative
            if col == "audio_gmv_share" and value <= schema.AUDIO_SHARE_NOISE_MAX:
                issues.append(
                    Issue(
                        WARNING,
                        _line(idx),
                        col,
                        f"value {value:g} is slightly above 1, most likely rounding in the tool's "
                        "estimates; kept as-is.",
                    )
                )
                continue
            hint = ""
            if value <= 100:
                hint = f" It looks like a percentage; change it to {value / 100:g}."
            issues.append(
                Issue(ERROR, _line(idx), col, f"value {value:g} must be a decimal between 0 and 1.{hint}")
            )

    # video GMV + live GMV should not clearly exceed total GMV.
    split_cols = {"gmv_30d_usd", "video_gmv_30d_usd", "live_gmv_30d_usd"}
    if split_cols.issubset(parsed.columns):
        for idx, row in parsed.iterrows():
            total = row["gmv_30d_usd"]
            parts = [row["video_gmv_30d_usd"], row["live_gmv_30d_usd"]]
            known = [p for p in parts if not pd.isna(p)]
            if pd.isna(total) or not known:
                continue
            split_sum = sum(known)
            if split_sum > total * (1 + schema.GMV_SPLIT_TOLERANCE) and split_sum > 0:
                issues.append(
                    Issue(
                        ERROR,
                        _line(idx),
                        "video_gmv_30d_usd / live_gmv_30d_usd",
                        f"video GMV + live GMV = {split_sum:,.0f}, which is more than 5% above total GMV "
                        f"({total:,.0f}). Check that the numbers were copied correctly.",
                    )
                )

    # FastMoss GPM range: low must not exceed high.
    if {"fm_video_gpm_low_usd", "fm_video_gpm_high_usd"}.issubset(parsed.columns):
        for idx, row in parsed.iterrows():
            low, high = row["fm_video_gpm_low_usd"], row["fm_video_gpm_high_usd"]
            if not pd.isna(low) and not pd.isna(high) and low > high:
                issues.append(
                    Issue(
                        ERROR,
                        _line(idx),
                        "fm_video_gpm_low_usd / fm_video_gpm_high_usd",
                        f"GPM low ({low:g}) is greater than GPM high ({high:g}); check the order.",
                    )
                )

    for col, allowed in schema.ALLOWED_VALUES.items():
        _check_allowed(raw, col, allowed, issues)
    _check_dates(raw, "collected_date", issues, today)
    _check_source(raw, synthetic, issues)

    # Duplicate handles (case-insensitive, ignoring a leading @).
    if "creator_handle" in raw.columns:
        norm = raw["creator_handle"].map(_normalize_handle)
        seen: dict[str, int] = {}
        for idx, handle in norm.items():
            if handle == "":
                continue
            if handle in seen:
                issues.append(
                    Issue(
                        ERROR,
                        _line(idx),
                        "creator_handle",
                        f"'{raw.at[idx, 'creator_handle']}' is a duplicate of line {seen[handle]}.",
                    )
                )
            else:
                seen[handle] = _line(idx)

    # Tier assignment and tier size warnings.
    if "followers" in parsed.columns:
        parsed["tier"] = parsed["followers"].map(schema.assign_tier)
        for idx, followers in parsed["followers"].items():
            if not pd.isna(followers) and followers < schema.TIERS[0][1]:
                issues.append(
                    Issue(
                        WARNING,
                        _line(idx),
                        "followers",
                        f"{followers:,.0f} followers is below the Nano minimum (1,000); this creator "
                        "will not be placed in any tier.",
                    )
                )
        counts = parsed["tier"].value_counts()
        for tier in schema.TIER_ORDER:
            n = int(counts.get(tier, 0))
            if n < schema.MIN_CREATORS_PER_TIER:
                note = ""
                if tier not in schema.MAIN_TIERS:
                    note = " (expected: Macro is case-study only, see DEV_GUIDE 3.3)"
                issues.append(
                    Issue(
                        WARNING,
                        None,
                        "tier",
                        f"{tier} tier has only {n} creator(s); at least "
                        f"{schema.MIN_CREATORS_PER_TIER} are needed for tier comparisons{note}.",
                    )
                )

    return ValidationResult(parsed, issues)


# ---------------------------------------------------------------------------
# creator_videos.csv
# ---------------------------------------------------------------------------


def validate_videos(
    raw: pd.DataFrame,
    creator_handles: set[str] | None = None,
    synthetic: bool = False,
    today: date | None = None,
) -> ValidationResult:
    """Validate the per-video table used for content-type analysis (Q7)."""
    today = today or date.today()
    issues: list[Issue] = []

    _check_columns(raw, schema.VIDEO_COLUMNS, issues, optional=schema.VIDEO_OPTIONAL_COLUMNS)
    if raw.empty:
        issues.append(Issue(ERROR, None, None, "the file has no data rows."))
        return ValidationResult(raw.copy(), issues)

    _check_required(raw, schema.VIDEO_REQUIRED, issues)
    parsed = _parse_numbers(raw, schema.VIDEO_INT_COLUMNS, schema.VIDEO_FLOAT_COLUMNS, issues)
    _check_allowed(raw, "data_source", schema.ALLOWED_VALUES["data_source"], issues)
    _check_dates(raw, "collected_date", issues, today)
    _check_dates(raw, "posted_date", issues, today)
    _check_allowed(raw, "product_is_audio", schema.PRODUCT_IS_AUDIO_VALUES, issues)
    _check_source(raw, synthetic, issues)

    if "video_title" in raw.columns:
        for idx in raw.index[raw["video_title"] == ""]:
            issues.append(
                Issue(
                    WARNING,
                    _line(idx),
                    "video_title",
                    "title is blank (the tool showed no caption); this video will be left out of "
                    "content-type classification.",
                )
            )

    if {"creator_handle", "video_rank"}.issubset(raw.columns):
        seen: dict[tuple[str, str], int] = {}
        for idx, row in raw.iterrows():
            handle = _normalize_handle(row["creator_handle"])
            if handle == "":
                continue
            key = (handle, row["video_rank"])
            if key in seen:
                issues.append(
                    Issue(
                        ERROR,
                        _line(idx),
                        "video_rank",
                        f"creator '{row['creator_handle']}' already has video_rank "
                        f"{row['video_rank']} on line {seen[key]}.",
                    )
                )
            else:
                seen[key] = _line(idx)
            if creator_handles is not None and handle not in creator_handles:
                issues.append(
                    Issue(
                        ERROR,
                        _line(idx),
                        "creator_handle",
                        f"'{row['creator_handle']}' is not in the creators file.",
                    )
                )

    return ValidationResult(parsed, issues)


# ---------------------------------------------------------------------------
# File-level entry points
# ---------------------------------------------------------------------------


def load_and_validate(path: str | Path, synthetic: bool = False) -> ValidationResult:
    return validate_creators(_read_raw(path), synthetic=synthetic)


def load_and_validate_videos(
    path: str | Path,
    creators: pd.DataFrame | None = None,
    synthetic: bool = False,
) -> ValidationResult:
    handles = None
    if creators is not None and "creator_handle" in creators.columns:
        handles = set(creators["creator_handle"].map(_normalize_handle))
    return validate_videos(_read_raw(path), creator_handles=handles, synthetic=synthetic)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the creator CSV before analysis.")
    parser.add_argument("data", help="path to creators CSV")
    parser.add_argument("--videos", help="optional path to per-video CSV")
    parser.add_argument("--synthetic", action="store_true", help="validate a synthetic (dev) file")
    args = parser.parse_args(argv)

    print(f"Checking {args.data} ...")
    result = load_and_validate(args.data, synthetic=args.synthetic)
    print(result.report())
    ok = result.ok

    if args.videos:
        print(f"\nChecking {args.videos} ...")
        videos = load_and_validate_videos(args.videos, creators=result.data, synthetic=args.synthetic)
        print(videos.report())
        ok = ok and videos.ok

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
