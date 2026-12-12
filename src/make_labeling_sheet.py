"""Build the Excel sheet Brett uses to hand-label each audio video's content type.

Labeling is "blind": the sheet shows only what is needed to find and watch the video
(creator, link, date, caption, product). GMV and views are left out so performance
cannot influence the label.

Output: data/raw/video_labels_manual.xlsx (git-ignored: contains third-party captions).
Re-running keeps nothing: if labels were already entered, the script refuses to overwrite.
Use --append after new videos are collected: it keeps every existing row and label and adds
only audio videos whose (creator_handle, video_rank) is not in the sheet yet.

Usage:
    python -m src.make_labeling_sheet
    python -m src.make_labeling_sheet --append  # add new videos, keep existing labels
    python -m src.make_labeling_sheet --force   # overwrite an existing sheet
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIDEOS = PROJECT_ROOT / "data" / "raw" / "creator_videos.csv"
OUT = PROJECT_ROOT / "data" / "raw" / "video_labels_manual.xlsx"

# Content types, defined BEFORE labeling. Order = dropdown order.
CONTENT_TYPES: list[tuple[str, str, str]] = [
    ("unboxing_review", "Opens or shows the product and gives an opinion on features or quality.",
     "Creator unboxes earbuds and says what they like about the sound."),
    ("tutorial_demo", "Shows how to set up or use the product, or a sound test / feature demo.",
     "Connecting a lapel mic to a phone and recording a test clip."),
    ("comparison", "Compares two or more products side by side.",
     "Two speakers played back to back, asks which sounds better."),
    ("lifestyle_skit", "Product appears in an everyday scene, story, skit or joke; selling is secondary.",
     "Wearing headphones at the gym; couple skit with a gift speaker."),
    ("performance_cover", "Music performance or cover where the product is used (singing, karaoke, playing).",
     "Singing a song cover into a karaoke mic."),
    ("promo_deal", "Mainly a sales pitch: price, discount, code, 'link below', Black Friday.",
     "Talking to camera: 'This is 50% off today, code SAVE3.'"),
    ("other", "None of the above, or cannot tell. Explain in notes.", "Video unavailable or unrelated."),
]
CONFIDENCE = ["high", "low"]

FONT = "Arial"
HEADER_FILL = PatternFill("solid", start_color="1F1F1F")
INPUT_FILL = PatternFill("solid", start_color="FFF2B3")  # light yellow = cells Brett fills in
THIN = Side(style="thin", color="D0D0D0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _has_labels(path: Path) -> bool:
    if not path.exists():
        return False
    ws = load_workbook(path)["Label"]
    header = [c.value for c in ws[1]]
    col = header.index("content_type") + 1
    return any(ws.cell(row=r, column=col).value for r in range(2, ws.max_row + 1))


def load_videos(path: Path = VIDEOS) -> pd.DataFrame:
    v = pd.read_csv(path, dtype=str, keep_default_na=False)
    v = v[v["product_is_audio"] == "yes"].copy()
    v = v.sort_values(["creator_handle", "video_rank"]).reset_index(drop=True)
    v.insert(0, "label_id", [f"V{i:03d}" for i in range(1, len(v) + 1)])
    return v


def _instructions(wb: Workbook, n_videos: int, has_urls: bool) -> None:
    ws = wb.active
    ws.title = "Instructions"
    bold = Font(name=FONT, bold=True, size=11)
    normal = Font(name=FONT, size=10)
    rows = [
        ("How to label (Q7: content type)", bold),
        (f"1. Go to the 'Label' tab. There are {n_videos} audio-product videos.", normal),
        ("2. Open the link, find the video" + ("" if has_urls else " on the creator's profile by posted date and caption")
         + ", and watch it.", normal),
        ("3. Fill ONLY the yellow cells: content_type (dropdown), confidence (high/low), notes (optional).", normal),
        ("4. Pick the ONE type that best describes the video as a whole. If two fit, choose the main one "
         "and mention the other in notes.", normal),
        ("5. Use 'low' confidence when unsure, and 'other' + a note if the video is gone or unrelated.", normal),
        ("6. Do not look up GMV or views while labeling (keeps the labels blind).", normal),
        ("", normal),
        ("Content types (fixed before labeling - do not change mid-way)", bold),
    ]
    for r, (text, font) in enumerate(rows, start=1):
        ws.cell(row=r, column=1, value=text).font = font
    start = len(rows) + 1
    for c, h in enumerate(["content_type", "definition", "example"], start=1):
        cell = ws.cell(row=start, column=c, value=h)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for i, (name, definition, example) in enumerate(CONTENT_TYPES, start=start + 1):
        for c, value in enumerate([name, definition, example], start=1):
            cell = ws.cell(row=i, column=c, value=value)
            cell.font = Font(name=FONT, size=10, bold=(c == 1))
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = BORDER
    ex = start + len(CONTENT_TYPES) + 2
    ws.cell(row=ex, column=1, value="Example of a filled row (format only, not a real video):").font = bold
    example_cells = ["content_type = tutorial_demo", "confidence = high",
                     "notes = shows pairing steps, then a short sound test"]
    for c, value in enumerate(example_cells, start=1):
        cell = ws.cell(row=ex + 1, column=c, value=value)
        cell.font = normal
        cell.fill = INPUT_FILL
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 70
    ws.column_dimensions["C"].width = 55


def _write_rows(ws, v: pd.DataFrame, has_urls: bool, first_row: int) -> None:
    for r, row in enumerate(v.itertuples(index=False), start=first_row):
        url = getattr(row, "video_url", "") if has_urls else ""
        is_video_link = bool(url)
        if not url:
            url = f"https://www.tiktok.com/@{row.creator_handle}"  # profile page; find video by date + caption
        values = [row.label_id, row.creator_handle, int(row.video_rank),
                  "Open video" if is_video_link else "Open profile",
                  row.posted_date, row.video_title or "(no caption)", row.product_name, "", "", ""]
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name=FONT, size=10)
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=c in (6, 7, 10), vertical="top")
        link = ws.cell(row=r, column=4)
        link.hyperlink = url
        link.font = Font(name=FONT, size=10, color="0563C1", underline="single")
        for c in (8, 9, 10):
            ws.cell(row=r, column=c).fill = INPUT_FILL


def _add_validation(ws, first: int, last: int) -> None:
    dv_type = DataValidation(type="list", formula1='"' + ",".join(n for n, _, _ in CONTENT_TYPES) + '"',
                             allow_blank=True, showErrorMessage=True,
                             errorTitle="Not a content type", error="Pick a value from the dropdown list.")
    dv_conf = DataValidation(type="list", formula1='"' + ",".join(CONFIDENCE) + '"', allow_blank=True,
                             showErrorMessage=True)
    ws.add_data_validation(dv_type)
    ws.add_data_validation(dv_conf)
    dv_type.add(f"H{first}:H{last}")
    dv_conf.add(f"I{first}:I{last}")


def _label_sheet(wb: Workbook, v: pd.DataFrame, has_urls: bool) -> None:
    ws = wb.create_sheet("Label")
    headers = ["label_id", "creator_handle", "video_rank", "link", "posted_date", "caption", "product_name",
               "content_type", "confidence", "notes"]
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = Font(name=FONT, bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center")
    _write_rows(ws, v, has_urls, first_row=2)
    last = len(v) + 1
    _add_validation(ws, 2, last)
    widths = {"A": 9, "B": 22, "C": 7, "D": 13, "E": 12, "F": 55, "G": 40, "H": 20, "I": 11, "J": 40}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A1:J{last}"


def append_new(path: Path = OUT) -> int:
    """Add audio videos not yet in the sheet; existing rows and labels are left untouched."""
    wb = load_workbook(path)
    ws = wb["Label"]
    header = [c.value for c in ws[1]]
    ih, ir, iid = header.index("creator_handle"), header.index("video_rank"), header.index("label_id")
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if r[iid]]
    have = {(r[ih], int(r[ir])) for r in rows}
    next_id = max(int(str(r[iid])[1:]) for r in rows) + 1 if rows else 1
    v = load_videos().drop(columns="label_id")
    v = v[[(h, int(k)) not in have for h, k in zip(v["creator_handle"], v["video_rank"])]].copy()
    if v.empty:
        print("No new audio videos to add.")
        return 0
    v.insert(0, "label_id", [f"V{i:03d}" for i in range(next_id, next_id + len(v))])
    first = len(rows) + 2
    has_urls = "video_url" in v.columns and (v["video_url"] != "").any()
    _write_rows(ws, v.reset_index(drop=True), has_urls, first_row=first)
    last = first + len(v) - 1
    _add_validation(ws, first, last)
    ws.auto_filter.ref = f"A1:J{last}"
    total = len(rows) + len(v)
    wb["Instructions"].cell(row=2, column=1,
                            value=f"1. Go to the 'Label' tab. There are {total} audio-product videos.")
    wb.save(path)
    print(f"Appended {len(v)} videos ({v['label_id'].iloc[0]}-{v['label_id'].iloc[-1]}) -> {path}; "
          f"{len(rows)} existing rows kept")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the blind content-type labeling sheet.")
    parser.add_argument("--force", action="store_true", help="overwrite even if labels were entered")
    parser.add_argument("--append", action="store_true", help="add new videos, keep existing rows")
    args = parser.parse_args(argv)
    if args.append:
        return append_new()

    if _has_labels(OUT) and not args.force:
        print(f"{OUT} already has labels; not overwriting (use --force).")
        return 1
    v = load_videos()
    has_urls = "video_url" in v.columns and (v["video_url"] != "").any()
    wb = Workbook()
    _instructions(wb, len(v), has_urls)
    _label_sheet(wb, v, has_urls)
    wb.active = wb.sheetnames.index("Label")
    wb.save(OUT)
    n_links = int((v["video_url"] != "").sum()) if has_urls else 0
    print(f"Wrote {len(v)} videos -> {OUT} ({n_links} direct video links, others link to the profile)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
