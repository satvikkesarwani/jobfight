"""B2B lead list: companies ACTIVELY HIRING, aggregated from the DB (one row per
company), as a public view-only Google Sheet — sellable to recruiters/SDRs/founders.

Aggregates all active, non-LinkedIn jobs by company: open-role count, ATS/source,
a live apply/careers link, sample roles, locations, category mix, recency.

    python3 tools/make_hiring_companies_sheet.py                    # all companies
    python3 tools/make_hiring_companies_sheet.py --role engineer    # only companies hiring for a keyword
    python3 tools/make_hiring_companies_sheet.py --min-roles 2 --title "..."
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import Config  # noqa: E402

HEADER = ["Company", "Open Roles", "Hiring For (Categories)", "Opportunity Types",
          "Sample Roles", "Top Locations", "Remote?", "ATS / Source",
          "Apply / Careers Link", "Latest Posting Seen"]


def _dedup_keep_order(items, n=None):
    seen, out = set(), []
    for x in items:
        x = (x or "").strip()
        if x and x.lower() not in seen:
            seen.add(x.lower()); out.append(x)
        if n and len(out) >= n:
            break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", default=None, help="only companies with a role title matching this keyword")
    ap.add_argument("--min-roles", type=int, default=1, help="min open roles to include a company")
    ap.add_argument("--title", default=None)
    args = ap.parse_args()

    cfg = Config(tier_name="hiring_companies").resolve_dates()
    conn = db.connect(cfg)
    try:
        where = ["status='active'", "source <> 'linkedin'", "apply_url LIKE 'http%'",
                 "company IS NOT NULL", "TRIM(company) <> ''"]
        params: list = []
        if args.role:
            where.append("LOWER(title) LIKE ?")
            params.append(f"%{args.role.lower()}%")
        sql = (f"SELECT company, title, role_category, opportunity_type, location_raw, "
               f"work_mode, remote_flag, source, apply_url, first_seen_at "
               f"FROM jobs WHERE {' AND '.join(where)}")
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    # aggregate by normalized company name
    agg = defaultdict(lambda: {"name": "", "titles": [], "cats": [], "types": [],
                               "locs": [], "sources": [], "apply": [], "remote": 0,
                               "count": 0, "latest": ""})
    for r in rows:
        key = re.sub(r"\s+", " ", (r["company"] or "").strip()).lower()
        a = agg[key]
        a["name"] = a["name"] or r["company"].strip()
        a["count"] += 1
        a["titles"].append(r["title"])
        a["cats"].append(r["role_category"])
        a["types"].append(r["opportunity_type"])
        a["locs"].append(r["location_raw"])
        a["sources"].append(r["source"])
        a["apply"].append(r["apply_url"])
        a["remote"] += 1 if (r["remote_flag"] or (r["work_mode"] or "").lower() == "remote") else 0
        fs = (r["first_seen_at"] or "")[:10]
        if fs > a["latest"]:
            a["latest"] = fs

    companies = [a for a in agg.values() if a["count"] >= args.min_roles]
    companies.sort(key=lambda a: (a["count"], a["latest"]), reverse=True)
    if not companies:
        print("No companies matched.", file=sys.stderr)
        return 2

    values = [HEADER]
    for a in companies:
        remote_lbl = ("All remote" if a["remote"] == a["count"]
                      else f"{a['remote']}/{a['count']} remote" if a["remote"] else "Onsite/Hybrid")
        values.append([enrich.sanitize_cell(x) for x in [
            a["name"],
            str(a["count"]),
            ", ".join(_dedup_keep_order(a["cats"], 3)),
            ", ".join(_dedup_keep_order(a["types"], 3)),
            " | ".join(_dedup_keep_order(a["titles"], 3)),
            " | ".join(_dedup_keep_order(a["locs"], 3)),
            remote_lbl,
            ", ".join(_dedup_keep_order(a["sources"], 3)),
            a["apply"][0],
            a["latest"],
        ]])

    title = args.title or (f"JobFight — {len(companies)} Companies Actively Hiring"
                           + (f" ({args.role.title()})" if args.role else "")
                           + " · Careers Links + ATS")
    print(f"[hiring-companies] {len(companies)} companies, "
          f"{sum(a['count'] for a in companies)} open roles"
          + (f" (role~'{args.role}')" if args.role else ""))

    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title},
              "sheets": [{"properties": {"title": "Companies", "gridProperties":
                          {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]

    svc.spreadsheets().values().update(
        spreadsheetId=sid, range="Companies!A1", valueInputOption="RAW",
        body={"values": values}).execute()
    svc.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [
        {"repeatCell": {
            "range": {"sheetId": sheet0, "startRowIndex": 0, "endRowIndex": 1},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.059, "green": 0.145, "blue": 0.251},
                "textFormat": {"foregroundColor": {"red": 1, "green": 1, "blue": 1}, "bold": True}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)"}},
        {"autoResizeDimensions": {"dimensions": {
            "sheetId": sheet0, "dimension": "COLUMNS", "startIndex": 0, "endIndex": len(HEADER)}}},
    ]}).execute()

    from googleapiclient.discovery import build
    creds = sheets_writer._load_credentials(cfg)
    build("drive", "v3", credentials=creds, cache_discovery=False).permissions().create(
        fileId=sid, body={"role": "reader", "type": "anyone"}, fields="id").execute()

    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print("\n" + "=" * 60)
    print(f"  HIRING-COMPANIES LEAD LIST READY ({len(companies)} companies)")
    print(f"  {url}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
