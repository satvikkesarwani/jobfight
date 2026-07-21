"""Sync the master Google Sheet to the backend DB.

The master sheet is a LIVE MIRROR of every active fresher job we hold — one row
per job, idempotently upserted by apply-link so re-running never duplicates a
job. Run it after any scraping pipeline to keep the sheet current.

  python3 tools/sync_master_sheet.py                 # sync (creates sheet first time)
  python3 tools/sync_master_sheet.py --include-linkedin   # also include LinkedIn (ToS-gray)

State: the master sheet id is remembered in .jobfight_master_sheet_id.
LinkedIn rows are EXCLUDED by default — the sheet is a shareable link and
republishing LinkedIn listings breaches their ToS. Use --include-linkedin to
override (personal use only).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402

STATE = REPO / ".jobfight_master_sheet_id"
TITLE = "JobFight — All Fresh Jobs & Internships (Master)"


def _create_master(svc, cfg: Config) -> str:
    created = svc.spreadsheets().create(
        body={"properties": {"title": TITLE},
              "sheets": [{"properties": {"title": cfg.worksheet_name,
                          "gridProperties": {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]
    # header + bold brand style
    svc.spreadsheets().values().update(
        spreadsheetId=sid, range=f"{cfg.worksheet_name}!A1", valueInputOption="RAW",
        body={"values": [OUTPUT_COLUMNS]}).execute()
    svc.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [
        {"repeatCell": {
            "range": {"sheetId": sheet0, "startRowIndex": 0, "endRowIndex": 1},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.059, "green": 0.145, "blue": 0.251},
                "textFormat": {"foregroundColor": {"red": 1, "green": 1, "blue": 1},
                               "bold": True}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)"}},
    ]}).execute()
    # share: anyone with the link can VIEW (read-only)
    from googleapiclient.discovery import build
    drive = build("drive", "v3", credentials=sheets_writer._load_credentials(cfg),
                  cache_discovery=False)
    drive.permissions().create(fileId=sid, body={"role": "reader", "type": "anyone"},
                               fields="id").execute()
    STATE.write_text(sid)
    print(f"[master] created master sheet {sid}")
    return sid


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-linkedin", action="store_true",
                    help="include LinkedIn rows (ToS-gray; personal use only)")
    args = ap.parse_args()

    cfg = Config(tier_name="master").resolve_dates()  # worksheet_name defaults 'Jobs'
    rows, idx = db_query.load_rows_from_db(cfg)  # active + fresher + http link
    if not args.include_linkedin:
        rows = [r for r in rows if "linkedin" not in (r[idx["Notes"]] or "").lower()]
    if not rows:
        print("No jobs to sync.", file=sys.stderr)
        return 2

    svc = sheets_writer._service(cfg)
    sid = STATE.read_text().strip() if STATE.exists() else ""
    if sid:
        # Verify it still exists / is reachable; recreate if not.
        try:
            svc.spreadsheets().get(spreadsheetId=sid, fields="spreadsheetId").execute()
        except Exception:  # noqa: BLE001
            print("[master] stored sheet unreachable — creating a new one")
            sid = ""
    if not sid:
        sid = _create_master(svc, cfg)
    sheets_writer._ensure_header(svc, sid, cfg, OUTPUT_COLUMNS)

    apply_idx = OUTPUT_COLUMNS.index("Official Apply Link")
    existing = sheets_writer._read_existing_links(svc, sid, cfg, OUTPUT_COLUMNS, apply_idx)
    last = sheets_writer._col_letter(len(OUTPUT_COLUMNS))

    appends, updates, seen = [], [], set()
    for r in rows:
        link = (r[apply_idx] or "").strip()
        if not link or link in seen:
            continue
        seen.add(link)
        cells = [enrich.sanitize_cell(c) for c in r[:len(OUTPUT_COLUMNS)]]
        cells[idx["New"]] = ""  # 'New' is meaningless on a living master mirror
        if link in existing:
            rownum = existing[link]
            updates.append({"range": f"{cfg.worksheet_name}!A{rownum}:{last}{rownum}",
                            "values": [cells]})
        else:
            appends.append(cells)

    C = 500
    for i in range(0, len(updates), C):
        svc.spreadsheets().values().batchUpdate(
            spreadsheetId=sid,
            body={"valueInputOption": "RAW", "data": updates[i:i + C]}).execute()
    for i in range(0, len(appends), C):
        svc.spreadsheets().values().append(
            spreadsheetId=sid, range=f"{cfg.worksheet_name}!A1",
            valueInputOption="RAW", insertDataOption="INSERT_ROWS",
            body={"values": appends[i:i + C]}).execute()

    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print(f"[master] synced: {len(appends)} new, {len(updates)} updated, "
          f"{len(rows)} total in DB (LinkedIn {'included' if args.include_linkedin else 'excluded'})")
    print(f"[master] {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
