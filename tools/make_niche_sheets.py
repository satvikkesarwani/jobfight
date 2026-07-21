"""Build several curated, public, view-only Google Sheets — one per niche —
from ALL active fresher non-LinkedIn jobs in the DB. Each sheet is shareable/
sellable (e.g. on Gumroad). Title-based filters (like the mailer) avoid the
classifier's Role-Category gaps.

    python3 tools/make_niche_sheets.py                 # build all niches
    python3 tools/make_niche_sheets.py --only sde,aiml # subset
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_query, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402

# --- niche definitions: key -> (sheet title, row predicate over a getter g) --- #
_SDE = re.compile(r"\b(software|developer|engineer|sde|backend|back ?end|frontend|"
                  r"front ?end|full ?stack|web developer|programmer|java|python developer|"
                  r"node\.?js|react|android|ios|devops|qa|test engineer)\b", re.I)
_AIML = re.compile(r"\b(a\.?i\.?|ml|machine learning|deep learning|data scien\w*|"
                   r"computer vision|nlp|llm|gen ?ai|generative ai|mlops|neural|"
                   r"artificial intelligence|data engineer|ai/ml)\b", re.I)
_DA = re.compile(r"\b(data analyst|data analytics|business analyst|business intelligence|"
                 r"bi analyst|power ?bi|tableau|reporting analyst|mis|data analysis|analytics)\b", re.I)
_INTERN = re.compile(r"\bintern(ship)?\b", re.I)


def _is_intern(g) -> bool:
    return bool(_INTERN.search(g("Role")) or "intern" in (g("Opportunity Type") or "").lower())


NICHES = {
    "sde": ("JobFight — SDE & Software Developer Jobs + Internships (Fresher, Direct Apply Links)",
            lambda g: bool(_SDE.search(g("Role"))) or g("Role Category") == "Software Engineering"),
    "aiml": ("JobFight — AI / ML & Data Science Jobs + Internships (Fresher, Direct Apply Links)",
             lambda g: bool(_AIML.search(g("Role"))) or g("Role Category") == "Data / AI/ML"),
    "data-analyst": ("JobFight — Data Analyst & Analytics Jobs + Internships (Fresher, Direct Apply Links)",
                     lambda g: bool(_DA.search(g("Role")))),
    "internships": ("JobFight — ALL Fresher Internships (1000+ Roles, Direct Apply Links, Updated Daily)",
                    _is_intern),
    "fresher-all": ("JobFight — ALL Fresher Jobs & Internships (Every Role, Direct Apply Links, Updated Daily)",
                    lambda g: True),
}


def _getter(row, idx):
    return lambda c: (row[idx[c]] if c in idx and idx[c] < len(row) else "").strip()


def _drive(cfg):
    from googleapiclient.discovery import build
    creds = sheets_writer._load_credentials(cfg)
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _build_sheet(cfg, svc, title, rows, idx) -> str:
    created = svc.spreadsheets().create(
        body={"properties": {"title": title},
              "sheets": [{"properties": {"title": "Jobs", "gridProperties":
                          {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]

    values = [OUTPUT_COLUMNS]
    for r in rows:
        vrow = [enrich.sanitize_cell(c) for c in r[:len(OUTPUT_COLUMNS)]]
        vrow[idx["New"]] = "🆕"
        values.append(vrow)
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
    return f"https://docs.google.com/spreadsheets/d/{sid}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, help="comma-separated niche keys (default: all)")
    args = ap.parse_args()
    keys = [k.strip() for k in args.only.split(",")] if args.only else list(NICHES)

    cfg = Config(tier_name="niche_sheets").resolve_dates()
    rows, idx = db_query.load_rows_from_db(cfg)  # active + fresher + http link, non-LinkedIn safe below
    # drop any LinkedIn-sourced rows (ToS) — shared/sellable sheets must be clean
    src = idx["Notes"]
    rows = [r for r in rows if "src=linkedin" not in ((r[src] if src < len(r) else "") or "").lower()]

    ot, cat, co = idx["Opportunity Type"], idx["Role Category"], idx["Company"]
    svc = sheets_writer._service(cfg)
    results = []
    for key in keys:
        if key not in NICHES:
            print(f"[skip] unknown niche: {key}", file=sys.stderr)
            continue
        title, pred = NICHES[key]
        sel = [r for r in rows if pred(_getter(r, idx))]
        sel.sort(key=lambda r: (0 if "intern" in (r[ot] or "").lower() else 1,
                                (r[cat] or "~").lower(), (r[co] or "").lower()))
        if not sel:
            print(f"[skip] {key}: 0 rows matched")
            continue
        url = _build_sheet(cfg, svc, title, sel, idx)
        results.append((key, len(sel), url))
        print(f"[{key}] {len(sel)} jobs -> {url}")

    print("\n" + "=" * 64)
    for key, n, url in results:
        print(f"  {key:14} {n:5} jobs   {url}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
