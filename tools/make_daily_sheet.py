"""Build a clean, public, view-only Google Sheet of jobs posted on a given day,
sourced entirely from the DB. LinkedIn rows are excluded (ToS) so the sheet is
safe to share on LinkedIn. Prints the shareable URL.

Usage:
    python3 tools/make_daily_sheet.py                 # today (UTC)
    python3 tools/make_daily_sheet.py --date 2026-07-12
    python3 tools/make_daily_sheet.py --date 2026-07-12 --title "..."
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402


def _rows_for_date(cfg: Config, day: str, since_first_seen: str = None):
    """All active fresher, non-LinkedIn jobs whose Date Posted == day.
    If `since_first_seen` (ISO) is given, restrict to jobs we DISCOVERED at/after
    that instant — used for 'newly found since 4:30pm' windows (boards give only
    date-level posted dates, so discovery time is the precise recency signal)."""
    rows, idx = db_query.load_rows_from_db(cfg)  # active + fresher + http link
    dp, src = idx["Date Posted"], idx["Notes"]
    allowed = None
    if since_first_seen:
        from pipelines.common import db
        conn = db.connect(cfg)
        try:
            allowed = {r[0] for r in conn.execute(
                "SELECT dedup_key FROM jobs WHERE first_seen_at >= ?",
                [since_first_seen])}
        finally:
            conn.close()
    out = []
    for r in rows:
        if (r[dp] or "")[:10] != day:
            continue
        if "src=linkedin" in (r[src] or "").lower():  # exclude LinkedIn (ToS)
            continue
        if allowed is not None and r[idx["__id"]] not in allowed:
            continue
        out.append(r)
    # Internships first, then by company — reads well as a public list.
    ot = idx["Opportunity Type"]; co = idx["Company"]
    out.sort(key=lambda r: (0 if "intern" in (r[ot] or "").lower() else 1,
                            (r[co] or "").lower()))
    return out, idx


def _drive(cfg: Config):
    from googleapiclient.discovery import build
    creds = sheets_writer._load_credentials(cfg)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat())
    ap.add_argument("--title", default=None)
    ap.add_argument("--since-first-seen", default=None,
                    help="ISO instant; only jobs discovered at/after this (e.g. 2026-07-12T16:30:00)")
    args = ap.parse_args()
    day = args.date
    title = args.title or f"JobFight — Fresh Jobs & Internships · {day}"

    cfg = Config(tier_name="daily_sheet").resolve_dates()
    rows, idx = _rows_for_date(cfg, day, since_first_seen=args.since_first_seen)
    if not rows:
        print(f"No jobs posted on {day} matching the filter in the DB.", file=sys.stderr)
        return 2
    win = f" (discovered ≥ {args.since_first_seen})" if args.since_first_seen else ""
    print(f"[daily-sheet] {len(rows)} jobs posted {day}{win} (LinkedIn excluded)")

    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title},
              "sheets": [{"properties": {"title": "Jobs", "gridProperties":
                          {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]

    # Header + sanitized data (neutralise any =,+,-,@ formula-injection in cells).
    values = [OUTPUT_COLUMNS]
    for r in rows:
        row = [enrich.sanitize_cell(c) for c in r[:len(OUTPUT_COLUMNS)]]
        row[idx["New"]] = "🆕"
        values.append(row)
    svc.spreadsheets().values().update(
        spreadsheetId=sid, range="Jobs!A1", valueInputOption="RAW",
        body={"values": values}).execute()

    # Presentation: bold header, brand fill, auto-size columns.
    svc.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [
        {"repeatCell": {
            "range": {"sheetId": sheet0, "startRowIndex": 0, "endRowIndex": 1},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.059, "green": 0.145, "blue": 0.251},
                "textFormat": {"foregroundColor": {"red": 1, "green": 1, "blue": 1},
                               "bold": True}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)"}},
        {"autoResizeDimensions": {"dimensions": {
            "sheetId": sheet0, "dimension": "COLUMNS",
            "startIndex": 0, "endIndex": len(OUTPUT_COLUMNS)}}},
    ]}).execute()

    # Share: anyone with the link can VIEW (read-only) — safe to post publicly.
    _drive(cfg).permissions().create(
        fileId=sid, body={"role": "reader", "type": "anyone"},
        fields="id").execute()

    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print("\n" + "=" * 60)
    print(f"  PUBLIC SHEET READY ({len(rows)} jobs, {day})")
    print(f"  {url}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
