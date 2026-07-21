"""Build a public Google Sheet of fresher jobs/internships by category.

The workbook mirrors the category-summary layout used for public daily drops:
Summary, All Jobs, then one tab per canonical category. LinkedIn rows are
excluded so the output remains safe to share.

Usage:
    python3 tools/make_posted_category_sheet.py --date 2026-07-18
    python3 tools/make_posted_category_sheet.py --start-date 2026-07-19 --end-date 2026-07-20
    python3 tools/make_posted_category_sheet.py --since-first-seen 2026-07-20T04:29:20Z
    python3 tools/make_posted_category_sheet.py --all-active --save-master-state
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import category_taxonomy, db, db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402


HEADER_BG = {"red": 0.059, "green": 0.145, "blue": 0.251}
WHITE = {"red": 1, "green": 1, "blue": 1}


def _safe_title(name: str) -> str:
    title = name.replace("/", "-").replace("\\", "-")
    for ch in "[]:*?":
        title = title.replace(ch, "-")
    return title[:99]


def _is_internship(row: list[str], idx: dict) -> bool:
    return "intern" in (row[idx["Opportunity Type"]] or "").lower()


def _category_rows(
    cfg: Config,
    start_day: str | None = None,
    end_day: str | None = None,
    since_first_seen: str | None = None,
):
    rows, idx = db_query.load_rows_from_db(
        cfg,
        posted_start=start_day,
        posted_end=end_day,
        since_iso=since_first_seen,
    )
    src = idx["Notes"]
    rows = [
        r for r in rows
        if (not start_day or start_day <= (r[idx["Date Posted"]] or "")[:10] <= end_day)
        and "src=linkedin" not in (r[src] or "").lower()
    ]

    conn = db.connect(cfg)
    try:
        params = []
        date_clause = ""
        if start_day:
            date_clause = "AND substr(j.posted_at, 1, 10) BETWEEN ? AND ?"
            params = [start_day, end_day]
        elif since_first_seen:
            date_clause = "AND j.first_seen_at >= ?"
            params = [since_first_seen]
        assignment_rows = conn.execute(
            f"""
            SELECT j.dedup_key, a.category_slug, a.bucket
            FROM job_category_assignments a
            JOIN jobs j ON j.id = a.job_id
            WHERE j.status = 'active'
              AND j.is_fresher = 1
              AND j.source <> 'linkedin'
              AND j.apply_url LIKE 'http%'
              AND a.primary_category = 1
              {date_clause}
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    assignments = defaultdict(list)
    for item in assignment_rows:
        assignments[item["dedup_key"]].append((item["category_slug"], item["bucket"]))

    by_category = {slug: {"internship": [], "fresher_job": []}
                   for slug, _ in category_taxonomy.CATEGORIES}
    for row in rows:
        dedup_key = row[idx["__id"]]
        row_assignments = assignments.get(dedup_key)
        if not row_assignments:
            bucket = "internship" if _is_internship(row, idx) else "fresher_job"
            row_assignments = [("other", bucket)]
        for slug, bucket in row_assignments:
            if slug not in by_category:
                continue
            if bucket not in by_category[slug]:
                bucket = "internship" if _is_internship(row, idx) else "fresher_job"
            by_category[slug][bucket].append(row)

    rows.sort(key=lambda r: (
        0 if _is_internship(r, idx) else 1,
        (r[idx["Role Category"]] or "~").lower(),
        (r[idx["Company"]] or "").lower(),
        (r[idx["Role"]] or "").lower(),
    ))
    for buckets in by_category.values():
        for bucket_rows in buckets.values():
            bucket_rows.sort(key=lambda r: (
                0 if _is_internship(r, idx) else 1,
                (r[idx["Company"]] or "").lower(),
                (r[idx["Role"]] or "").lower(),
            ))
    return rows, idx, by_category


def _drive(cfg: Config):
    from googleapiclient.discovery import build

    creds = sheets_writer._load_credentials(cfg)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _write_values(svc, sid: str, sheet_name: str, values: list[list[str]]) -> None:
    if not values:
        values = [[""]]
    svc.spreadsheets().values().update(
        spreadsheetId=sid,
        range=f"'{sheet_name}'!A1",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()


def _job_values(rows: list[list[str]], idx: dict) -> list[list[str]]:
    values = [OUTPUT_COLUMNS]
    for row in rows:
        cells = [enrich.sanitize_cell(c) for c in row[:len(OUTPUT_COLUMNS)]]
        cells[idx["New"]] = "NEW"
        values.append(cells)
    return values


def _format_requests(sheet_id: int, cols: int, rows: int) -> list[dict]:
    rows = max(rows, 1)
    return [
        {"repeatCell": {
            "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
            "cell": {"userEnteredFormat": {
                "backgroundColor": HEADER_BG,
                "textFormat": {"foregroundColor": WHITE, "bold": True},
                "horizontalAlignment": "CENTER",
            }},
            "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)",
        }},
        {"updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
            "fields": "gridProperties.frozenRowCount",
        }},
        {"setBasicFilter": {
            "filter": {"range": {
                "sheetId": sheet_id,
                "startRowIndex": 0,
                "endRowIndex": rows,
                "startColumnIndex": 0,
                "endColumnIndex": cols,
            }},
        }},
        {"autoResizeDimensions": {
            "dimensions": {
                "sheetId": sheet_id,
                "dimension": "COLUMNS",
                "startIndex": 0,
                "endIndex": cols,
            },
        }},
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="YYYY-MM-DD posted date")
    ap.add_argument("--start-date", default=None, help="YYYY-MM-DD posted start date")
    ap.add_argument("--end-date", default=None, help="YYYY-MM-DD posted end date")
    ap.add_argument("--since-first-seen", default=None,
                    help="ISO timestamp; include jobs discovered at/after this instant")
    ap.add_argument("--all-active", action="store_true",
                    help="include every active fresher non-LinkedIn job in the DB")
    ap.add_argument("--save-master-state", action="store_true",
                    help="write the created sheet id to .jobfight_master_sheet_id")
    ap.add_argument("--title", default=None)
    args = ap.parse_args()

    modes = sum(bool(x) for x in (args.all_active, args.date, args.start_date, args.since_first_seen))
    if modes != 1:
        ap.error("provide exactly one of --all-active, --date, --start-date, or --since-first-seen")
    if args.date and (args.start_date or args.end_date or args.since_first_seen):
        ap.error("pass either --date, --start-date/--end-date, or --since-first-seen")
    if args.since_first_seen and args.end_date:
        ap.error("--end-date only works with --start-date")
    if args.all_active:
        start_day = end_day = None
        since_first_seen = None
        label = "All Active"
    elif args.date:
        start_day = end_day = args.date
        since_first_seen = None
        label = start_day
    elif args.since_first_seen:
        start_day = end_day = None
        since_first_seen = args.since_first_seen
        label = f"New Since {since_first_seen}"
    else:
        start_day = args.start_date
        end_day = args.end_date or args.start_date
        since_first_seen = None
        if not start_day or not end_day:
            ap.error("provide --all-active, --date, or --start-date with optional --end-date")
        if start_day > end_day:
            ap.error("--start-date must be <= --end-date")
        label = start_day if start_day == end_day else f"{start_day} to {end_day}"
    if not args.all_active and not since_first_seen and (not start_day or not end_day):
        ap.error("provide --date, or --start-date with optional --end-date")

    cfg = Config(tier_name="posted_category_sheet").resolve_dates()
    rows, idx, by_category = _category_rows(
        cfg,
        start_day=start_day,
        end_day=end_day,
        since_first_seen=since_first_seen,
    )
    if not rows:
        print(f"No active fresher jobs/internships posted on {label}.", file=sys.stderr)
        return 2

    title = args.title or f"JobFight - Fresh Jobs & Internships by Category - {label}"
    sheets = [{"properties": {"title": "Summary", "gridProperties": {"frozenRowCount": 1}}},
              {"properties": {"title": "All Jobs", "gridProperties": {"frozenRowCount": 1}}}]
    for _, name in category_taxonomy.CATEGORIES:
        sheets.append({"properties": {"title": _safe_title(name),
                                      "gridProperties": {"frozenRowCount": 1}}})

    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title}, "sheets": sheets},
        fields="spreadsheetId,sheets.properties(sheetId,title)",
    ).execute()
    sid = created["spreadsheetId"]
    sheet_ids = {
        s["properties"]["title"]: s["properties"]["sheetId"]
        for s in created["sheets"]
    }

    summary = [["Category", "Internships", "Fresher/Junior Jobs", "Total"]]
    for slug, name in category_taxonomy.CATEGORIES:
        internships = len(by_category[slug]["internship"])
        fresher_jobs = len(by_category[slug]["fresher_job"])
        summary.append([name, internships, fresher_jobs, internships + fresher_jobs])
    summary[1:] = sorted(summary[1:], key=lambda r: (-int(r[3]), r[0].lower()))

    _write_values(svc, sid, "Summary", summary)
    _write_values(svc, sid, "All Jobs", _job_values(rows, idx))
    for slug, name in category_taxonomy.CATEGORIES:
        tab = _safe_title(name)
        cat_rows = by_category[slug]["internship"] + by_category[slug]["fresher_job"]
        _write_values(svc, sid, tab, _job_values(cat_rows, idx))

    requests = []
    requests.extend(_format_requests(sheet_ids["Summary"], 4, len(summary)))
    requests.extend(_format_requests(sheet_ids["All Jobs"], len(OUTPUT_COLUMNS), len(rows) + 1))
    for _, name in category_taxonomy.CATEGORIES:
        tab = _safe_title(name)
        count = len(svc.spreadsheets().values().get(
            spreadsheetId=sid, range=f"'{tab}'!A:A").execute().get("values", []))
        requests.extend(_format_requests(sheet_ids[tab], len(OUTPUT_COLUMNS), count))

    svc.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": requests}).execute()
    _drive(cfg).permissions().create(
        fileId=sid,
        body={"role": "reader", "type": "anyone"},
        fields="id",
    ).execute()
    if args.save_master_state:
        (REPO / ".jobfight_master_sheet_id").write_text(sid)

    total_internships = sum(int(r[1]) for r in summary[1:])
    total_jobs = sum(int(r[2]) for r in summary[1:])
    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print("\n" + "=" * 72)
    print(f"  POSTED CATEGORY SHEET READY: {label}")
    print(f"  Unique rows in All Jobs: {len(rows)}")
    print(f"  Category assignments: {total_internships} internships, {total_jobs} fresher/junior jobs")
    print(f"  {url}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
