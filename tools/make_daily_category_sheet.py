"""Create a public Google Sheet for one posted date, split by DB category tabs.

The sheet is sourced from the shared DB and excludes LinkedIn rows so it is safe
to share publicly. Rows remain sorted newest-first using the DB reader order.

Usage:
    python3 tools/make_daily_category_sheet.py --date 2026-07-16
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db, db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402

EXTRA_COLUMNS = ["DB Categories"]
COLUMNS = OUTPUT_COLUMNS + EXTRA_COLUMNS
TAB_NAME_LIMIT = 90


def _quote_range(tab: str) -> str:
    return "'" + tab.replace("'", "''") + "'!A1"


def _safe_tab_name(name: str, used: set[str]) -> str:
    cleaned = re.sub(r"[\[\]\*\?/\\:]", "-", name).strip() or "Category"
    cleaned = cleaned[:TAB_NAME_LIMIT]
    base = cleaned
    n = 2
    while cleaned in used:
        suffix = f" {n}"
        cleaned = (base[: TAB_NAME_LIMIT - len(suffix)] + suffix).strip()
        n += 1
    used.add(cleaned)
    return cleaned


def _drive(cfg: Config):
    from googleapiclient.discovery import build

    creds = sheets_writer._load_credentials(cfg)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _rows_for_date(cfg: Config, day: str) -> tuple[list[list[str]], dict]:
    rows, idx = db_query.load_rows_from_db(cfg, posted_start=day, posted_end=day)
    src = idx["Notes"]
    out = []
    for row in rows:
        if "src=linkedin" in (row[src] or "").lower():
            continue
        out.append(row)
    return out, idx


def _category_map(cfg: Config, day: str) -> dict[str, list[dict[str, str]]]:
    conn = db.connect(cfg)
    try:
        records = conn.execute(
            """
            SELECT j.dedup_key, c.slug, c.name, a.bucket
            FROM jobs j
            JOIN job_category_assignments a ON a.job_id = j.id
            JOIN job_categories c ON c.slug = a.category_slug
            WHERE j.status = 'active'
              AND j.is_fresher = 1
              AND substr(j.posted_at, 1, 10) = ?
              AND j.apply_url LIKE 'http%'
              AND lower(j.source) NOT LIKE '%linkedin%'
            ORDER BY c.name
            """,
            [day],
        ).fetchall()
    finally:
        conn.close()

    by_job: dict[str, list[dict[str, str]]] = defaultdict(list)
    for rec in records:
        by_job[rec["dedup_key"]].append(
            {"slug": rec["slug"], "name": rec["name"], "bucket": rec["bucket"]}
        )
    return by_job


def _row_with_categories(row: list[str], idx: dict, categories: list[dict[str, str]]) -> list[str]:
    visible = [enrich.sanitize_cell(c) for c in row[: len(OUTPUT_COLUMNS)]]
    visible[idx["New"]] = "NEW"
    names = ", ".join(cat["name"] for cat in categories) or "Uncategorized"
    return visible + [enrich.sanitize_cell(names)]


def _tab_color(i: int) -> dict[str, float]:
    palette = [
        {"red": 0.047, "green": 0.204, "blue": 0.310},
        {"red": 0.122, "green": 0.353, "blue": 0.255},
        {"red": 0.427, "green": 0.263, "blue": 0.118},
        {"red": 0.318, "green": 0.224, "blue": 0.408},
        {"red": 0.435, "green": 0.114, "blue": 0.149},
        {"red": 0.114, "green": 0.322, "blue": 0.478},
    ]
    return palette[i % len(palette)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    parser.add_argument("--title", default=None)
    args = parser.parse_args()

    day = args.date
    title = args.title or f"JobFight - Fresh Jobs & Internships by Category - {day}"
    cfg = Config(tier_name="daily_category_sheet").resolve_dates()

    rows, idx = _rows_for_date(cfg, day)
    if not rows:
        print(f"No jobs posted on {day} matching the filter in the DB.", file=sys.stderr)
        return 2

    categories_by_job = _category_map(cfg, day)
    rows_by_category: dict[str, list[list[str]]] = defaultdict(list)
    category_names: dict[str, str] = {}
    category_bucket_counts: dict[str, Counter] = defaultdict(Counter)

    all_values = [COLUMNS]
    for row in rows:
        job_key = row[idx["__id"]]
        cats = categories_by_job.get(job_key, [])
        rendered = _row_with_categories(row, idx, cats)
        all_values.append(rendered)
        if not cats:
            rows_by_category["uncategorized"].append(rendered)
            category_names["uncategorized"] = "Uncategorized"
            category_bucket_counts["uncategorized"][row[idx["Opportunity Type"]]] += 1
            continue
        for cat in cats:
            rows_by_category[cat["slug"]].append(rendered)
            category_names[cat["slug"]] = cat["name"]
            category_bucket_counts[cat["slug"]][cat["bucket"]] += 1

    summary_rows = [["Category", "Internships", "Fresher/Junior Jobs", "Total"]]
    ordered_slugs = sorted(
        rows_by_category,
        key=lambda slug: (-len(rows_by_category[slug]), category_names.get(slug, slug)),
    )
    for slug in ordered_slugs:
        counts = category_bucket_counts[slug]
        internships = counts.get("internship", 0)
        fresher_jobs = counts.get("fresher_job", 0)
        summary_rows.append([category_names.get(slug, slug), internships, fresher_jobs, len(rows_by_category[slug])])

    used_names: set[str] = set()
    tab_for_slug: dict[str, str] = {}
    sheet_specs = [
        {"properties": {"title": "Summary", "gridProperties": {"frozenRowCount": 1}}},
        {"properties": {"title": "All Jobs", "gridProperties": {"frozenRowCount": 1}}},
    ]
    used_names.update({"Summary", "All Jobs"})
    for slug in ordered_slugs:
        tab = _safe_tab_name(category_names.get(slug, slug), used_names)
        tab_for_slug[slug] = tab
        sheet_specs.append({"properties": {"title": tab, "gridProperties": {"frozenRowCount": 1}}})

    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title}, "sheets": sheet_specs},
        fields="spreadsheetId,sheets.properties",
    ).execute()
    spreadsheet_id = created["spreadsheetId"]
    sheet_ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in created["sheets"]}

    writes = [
        {"range": _quote_range("Summary"), "values": summary_rows},
        {"range": _quote_range("All Jobs"), "values": all_values},
    ]
    for slug in ordered_slugs:
        writes.append(
            {
                "range": _quote_range(tab_for_slug[slug]),
                "values": [COLUMNS] + rows_by_category[slug],
            }
        )
    svc.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "RAW", "data": writes},
    ).execute()

    requests = []
    for i, title_name in enumerate(sheet_ids):
        sid = sheet_ids[title_name]
        requests.extend(
            [
                {
                    "repeatCell": {
                        "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": {"red": 0.059, "green": 0.145, "blue": 0.251},
                                "textFormat": {
                                    "foregroundColor": {"red": 1, "green": 1, "blue": 1},
                                    "bold": True,
                                },
                            }
                        },
                        "fields": "userEnteredFormat(backgroundColor,textFormat)",
                    }
                },
                {
                    "autoResizeDimensions": {
                        "dimensions": {
                            "sheetId": sid,
                            "dimension": "COLUMNS",
                            "startIndex": 0,
                            "endIndex": len(COLUMNS),
                        }
                    }
                },
                {
                    "updateSheetProperties": {
                        "properties": {"sheetId": sid, "tabColor": _tab_color(i)},
                        "fields": "tabColor",
                    }
                },
            ]
        )
    svc.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()

    _drive(cfg).permissions().create(
        fileId=spreadsheet_id,
        body={"role": "reader", "type": "anyone"},
        fields="id",
    ).execute()

    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"
    internships = sum(1 for r in rows if "intern" in (r[idx["Opportunity Type"]] or "").lower())
    fresher_jobs = len(rows) - internships
    print(f"[daily-category-sheet] {len(rows)} jobs posted {day} (LinkedIn excluded)")
    print(f"[daily-category-sheet] {internships} internships, {fresher_jobs} fresher/junior jobs")
    print(f"[daily-category-sheet] {len(ordered_slugs)} category tabs")
    print(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
