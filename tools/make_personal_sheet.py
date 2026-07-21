"""Build a PERSONALISED, strict 0-1yr Google Sheet for one recipient.

Filters the whole DB to roles matching their interests that are genuinely
entry-level: internships + fresher/entry roles, EXCLUDING anything that demands
2+ years anywhere (title, experience field, OR description) or carries a
senior/lead/manager title. Shares view-only and prints the link.

  python3 tools/make_personal_sheet.py --name Himanshi \
      --roles "ai,ml,machine learning,generative ai,genai,llm,nlp,deep learning,data scientist,ai engineer" \
      --title "JobFight — AI/ML Internships & Fresher Roles for Himanshi"

--exclude-linkedin drops LinkedIn rows (default: included, since this is a 1:1 sheet).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db, enrich, sheets_writer  # noqa: E402
from pipelines.common.config import OUTPUT_COLUMNS, Config  # noqa: E402
from pipelines.common.utils import parse_date  # noqa: E402

_SENIOR = re.compile(r"\b(senior|sr\.?|lead|principal|staff|architect|manager|"
                     r"head|director|vp|iii|iv)\b", re.I)
_YEARS = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?year", re.I)
_INTERN = re.compile(r"\bintern(ship)?\b", re.I)
_ENTRY = re.compile(r"\b(intern|fresher|entry|graduate|trainee|0\s*-?\s*1|"
                    r"no experience|campus|0\s*to\s*1)\b", re.I)


def _role_re(terms):
    parts = [re.escape(t.strip()) for t in terms if t.strip()]
    return re.compile(r"\b(" + "|".join(parts) + r")\b", re.I)


def _max_years(*texts):
    yrs = [int(m.group(1)) for t in texts for m in _YEARS.finditer(t or "")]
    return max(yrs) if yrs else None


def _strict_entry(r, role_re) -> bool:
    """Genuine 0-1yr only. Requires a RELIABLE entry signal — a title that says
    intern/fresher/entry, or a non-LinkedIn job whose experience field genuinely
    says so. LinkedIn's seniority tag is NOT trusted (it mislabels experienced
    roles as internship-level). Excludes senior titles and any 2+ year demand."""
    title = r["title"] or ""
    if not role_re.search(title) or _SENIOR.search(title):
        return False
    my = _max_years(r["experience_required"], r["description"], title)
    if my is not None and my >= 2:      # demands 2+ years somewhere -> not 0-1yr
        return False
    if _INTERN.search(title) or _ENTRY.search(title):
        return True                      # title itself is a reliable entry signal
    if r["source"] != "linkedin":        # trust experience fields on non-LinkedIn sources
        exp = r["experience_required"] or ""
        if (_ENTRY.search(exp) or r["opportunity_type"] == "Internship"
                or "entry" in (r["seniority"] or "").lower()
                or _max_years(exp) in (0, 1)):
            return True
    return False


def _map_row(r, idx):
    """DB row -> OUTPUT_COLUMNS list (+ recomputed freshness), sanitized."""
    row = [""] * len(OUTPUT_COLUMNS)
    pairs = {"Company": r["company"], "Role": r["title"],
             "Role Category": r["role_category"], "Opportunity Type": r["opportunity_type"],
             "Location": r["location_raw"], "Work Mode": r["work_mode"],
             "India Eligible": r["india_eligible"], "Graduation Batch": r["graduation_batch"],
             "Experience Required": r["experience_required"], "Required Skills": r["required_skills"],
             "Salary / Stipend": r["salary_display"] or r["salary_raw"],
             "Date Posted": (r["posted_at"] or "")[:10], "Deadline": (r["deadline"] or "")[:10],
             "Last Verified": r["last_verified_at"], "Official Apply Link": r["apply_url"]}
    for k, v in pairs.items():
        row[idx[k]] = enrich.sanitize_cell(v)
    row[idx["Freshness"]] = enrich.freshness_label(parse_date(r["posted_at"]))
    row[idx["Status"]] = "Open"
    row[idx["New"]] = "🆕"
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--roles", required=True, help="comma-separated role keywords")
    ap.add_argument("--title", default=None)
    ap.add_argument("--exclude-linkedin", action="store_true")
    args = ap.parse_args()
    role_re = _role_re(args.roles.split(","))
    title = args.title or f"JobFight — Internships & Fresher Roles for {args.name}"

    cfg = Config(tier_name="personal").resolve_dates()
    conn = db.connect(cfg)
    try:
        q = ("SELECT * FROM jobs WHERE is_fresher=1 AND status='active' "
             "AND apply_url LIKE 'http%'")
        if args.exclude_linkedin:
            q += " AND source!='linkedin'"
        allrows = conn.execute(q).fetchall()
    finally:
        conn.close()

    matches = [r for r in allrows if _strict_entry(r, role_re)]
    # Collapse visual duplicates (same company+title+location) — keep one.
    seen, deduped = set(), []
    for r in matches:
        key = ((r["company"] or "").lower().strip(), (r["title"] or "").lower().strip())
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    matches = deduped
    if not matches:
        print("No strict entry-level matches.", file=sys.stderr)
        return 2
    # internships first, then by freshest posted date
    matches.sort(key=lambda r: (0 if _INTERN.search(r["title"] or "") else 1,
                                 r["posted_at"] or ""), reverse=False)
    n_intern = sum(1 for r in matches if _INTERN.search(r["title"] or ""))
    n_li = sum(1 for r in matches if r["source"] == "linkedin")
    print(f"[personal] {len(matches)} strict 0-1yr roles "
          f"({n_intern} internships, {len(matches)-n_intern} entry) "
          f"| LinkedIn {n_li} {'excluded' if args.exclude_linkedin else 'included'}")

    idx = {c: i for i, c in enumerate(OUTPUT_COLUMNS)}
    svc = sheets_writer._service(cfg)
    created = svc.spreadsheets().create(
        body={"properties": {"title": title},
              "sheets": [{"properties": {"title": "Jobs",
                          "gridProperties": {"frozenRowCount": 1}}}]},
        fields="spreadsheetId,sheets.properties.sheetId").execute()
    sid = created["spreadsheetId"]
    sheet0 = created["sheets"][0]["properties"]["sheetId"]
    values = [OUTPUT_COLUMNS] + [_map_row(r, idx) for r in matches]
    svc.spreadsheets().values().update(
        spreadsheetId=sid, range="Jobs!A1", valueInputOption="RAW",
        body={"values": values}).execute()
    svc.spreadsheets().batchUpdate(spreadsheetId=sid, body={"requests": [
        {"repeatCell": {"range": {"sheetId": sheet0, "startRowIndex": 0, "endRowIndex": 1},
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": 0.059, "green": 0.145, "blue": 0.251},
                "textFormat": {"foregroundColor": {"red": 1, "green": 1, "blue": 1}, "bold": True}}},
            "fields": "userEnteredFormat(backgroundColor,textFormat)"}},
        {"autoResizeDimensions": {"dimensions": {"sheetId": sheet0, "dimension": "COLUMNS",
            "startIndex": 0, "endIndex": len(OUTPUT_COLUMNS)}}},
    ]}).execute()
    from googleapiclient.discovery import build
    drive = build("drive", "v3", credentials=sheets_writer._load_credentials(cfg),
                  cache_discovery=False)
    drive.permissions().create(fileId=sid, body={"role": "reader", "type": "anyone"},
                               fields="id").execute()
    url = f"https://docs.google.com/spreadsheets/d/{sid}"
    print(f"[personal] {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
