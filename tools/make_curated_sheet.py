"""Build a curated, public, view-only Google Sheet of every fresher job we
DISCOVERED (first_seen_at) at/after a given instant — sourced from the DB,
LinkedIn excluded (ToS). Boards give only date-level posted dates, so discovery
time is the precise "new since <time>" signal.

Usage:
    python3 tools/make_curated_sheet.py --since 2026-07-12T15:00:00Z
    python3 tools/make_curated_sheet.py --since 2026-07-12T15:00:00Z --title "..."
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db, db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402


def _rows_since(cfg: Config, since_iso: str):
    """Active fresher non-LinkedIn jobs whose first_seen_at >= since_iso, each
    mapped to the OUTPUT_COLUMNS row shape. Sorted internships-first, then by
    role category, then company — reads well as a curated list."""
    rows, idx = db_query.load_rows_from_db(cfg)  # active + fresher + http link
    src = idx["Notes"]
    conn = db.connect(cfg)
    try:
        allowed = {r[0] for r in conn.execute(
            "SELECT dedup_key FROM jobs WHERE first_seen_at >= ? AND source <> 'linkedin'",
            [since_iso])}
    finally:
        conn.close()
    out = [r for r in rows
           if r[idx["__id"]] in allowed and "src=linkedin" not in (r[src] or "").lower()]
    ot, cat, co = idx["Opportunity Type"], idx["Role Category"], idx["Company"]
    out.sort(key=lambda r: (0 if "intern" in (r[ot] or "").lower() else 1,
                            (r[cat] or "~").lower(), (r[co] or "").lower()))
    return out, idx


def _drive(cfg: Config):
    from googleapiclient.discovery import build
    creds = sheets_writer._load_credentials(cfg)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True,
                    help="ISO instant, e.g. 2026-07-12T15:00:00Z (only jobs first seen at/after)")
    ap.add_argument("--title", default=None)
    args = ap.parse_args()

    cfg = Config(tier_name="curated_sheet").resolve_dates()
    rows, idx = _rows_since(cfg, args.since)
    if not rows:
        print(f"No jobs first seen since {args.since} in the DB.", file=sys.stderr)
        return 2
    title = args.title or f"JobFight — Curated Fresh Jobs & Internships (since {args.since})"
    n_int = sum(1 for r in rows if "intern" in (r[idx["Opportunity Type"]] or "").lower())
    print(f"[curated-sheet] {len(rows)} jobs first seen since {args.since} "
          f"({n_int} internships, {len(rows) - n_int} other) — LinkedIn excluded")

    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title},
              "sheets": [{"properties": {"title": "Jobs", "gridProperties":
                          {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]

    values = [OUTPUT_COLUMNS]
    for r in rows:
        row = [enrich.sanitize_cell(c) for c in r[:len(OUTPUT_COLUMNS)]]
        row[idx["New"]] = "🆕"
        values.append(row)
    svc.spreadsheets().values().update(
        spreadsheetId=sid, range="Jobs!A1", valueInputOption="RAW",
        body={"values": values}).execute()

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

    _drive(cfg).permissions().create(
        fileId=sid, body={"role": "reader", "type": "anyone"}, fields="id").execute()

    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print("\n" + "=" * 60)
    print(f"  CURATED SHEET READY ({len(rows)} jobs)")
    print(f"  {url}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
