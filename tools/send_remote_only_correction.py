"""Send a remote-only correction email for a subscriber.

This is intentionally stricter than the normal mailer location matcher:
- Work Mode must be Remote or the location must explicitly say remote/anywhere.
- India-specific rows are excluded, including Indian locations, India Eligible=Yes,
  and India-focused sources.
- Previously sent dedup keys are excluded through the normal sends table.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_query  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from tools import jobfight_mailer as mailer  # noqa: E402


DEFAULT_ROLES = (
    "full stack developer,full stack engineer,full-stack backend,"
    "full stack python developer,frontend developer,backend developer,"
    "web developer,react developer,next.js developer,node.js developer,"
    "python developer,software developer,software engineer,ai developer,"
    "generative ai developer,agentic ai,llm,langchain,rag,fastapi"
)

INDIA_RE = re.compile(
    r"\b(india|andhra|arunachal|assam|bihar|chhattisgarh|goa|gujarat|"
    r"haryana|himachal|jharkhand|karnataka|kerala|madhya pradesh|maharashtra|"
    r"manipur|meghalaya|mizoram|nagaland|odisha|punjab|rajasthan|sikkim|"
    r"tamil nadu|telangana|tripura|uttar pradesh|uttarakhand|west bengal|"
    r"delhi|mumbai|bangalore|bengaluru|hyderabad|chennai|pune|gurgaon|"
    r"gurugram|noida|lucknow|indore|ahmedabad|kolkata|kochi|coimbatore|"
    r"visakhapatnam|raipur|amritsar|ongole|navi mumbai|south delhi|"
    r"pilkhuwa|hathras|guwahati|secunderabad|nagpur|multan)\b",
    re.IGNORECASE,
)
INDIA_SOURCES = {
    "internshala", "unstop", "freshersworld", "instahyre", "cutshort",
    "apna", "indeed",
}
REMOTE_RE = re.compile(r"\b(remote|work from home|online|anywhere|worldwide)\b", re.I)


def _cell(row: list[str], idx: dict, name: str) -> str:
    i = idx.get(name)
    return (row[i] if i is not None and i < len(row) else "").strip()


def _source(row: list[str], idx: dict) -> str:
    notes = _cell(row, idx, "Notes").lower()
    if notes.startswith("src="):
        return notes[4:].split()[0].strip()
    return notes


def _remote_non_india(row: list[str], idx: dict) -> bool:
    loc = _cell(row, idx, "Location")
    wm = _cell(row, idx, "Work Mode").lower()
    india_eligible = _cell(row, idx, "India Eligible").lower()
    src = _source(row, idx)
    is_remote = wm == "remote" or bool(REMOTE_RE.search(loc))
    if not is_remote:
        return False
    if INDIA_RE.search(loc):
        return False
    if india_eligible == "yes":
        return False
    if src in INDIA_SOURCES:
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--to", default="omaewaali123@gmail.com")
    ap.add_argument("--name", default="Omae")
    ap.add_argument("--roles", default=DEFAULT_ROLES)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--label", default="Remote Full-Stack/Web App Roles")
    ap.add_argument("--heading", default="Remote-only full-stack/web app roles")
    ap.add_argument("--eyebrow", default="CORRECTION")
    ap.add_argument("--intro", default=(
        "Quick correction: this list is remote-only and excludes India-based "
        "onsite/hybrid internships. These are roles you can review without "
        "needing to relocate to India."
    ))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-verify-links", action="store_true")
    args = ap.parse_args()

    cfg = Config(tier_name="remote_only_correction").resolve_dates()
    rows, idx = db_query.load_rows_from_db(cfg)
    rows = [r for r in rows if _remote_non_india(r, idx)]

    sheet_id = ""
    for name in (".jobfight_master_sheet_id", ".jobfight_public_sheet_id"):
        state = REPO / name
        if state.exists() and state.read_text().strip():
            sheet_id = state.read_text().strip()
            break
    sheet_url = (f"https://docs.google.com/spreadsheets/d/{sheet_id}"
                 if sheet_id else "https://www.linkedin.com/company/job-fight/")

    sent_keys = mailer._load_sent_dedup_keys(cfg, args.to)
    print(f"[remote-only] candidate pool after non-India remote filter: {len(rows)}")
    print(f"[remote-only] previously sent keys for {args.to}: {len(sent_keys)}")

    rc, picks, subject = mailer.process_one(
        rows, idx, sheet_url,
        to=args.to,
        name=args.name,
        roles=args.roles,
        location="remote,anywhere,worldwide",
        top=args.top,
        sender=mailer.DEFAULT_SENDER,
        reply_to=mailer.DEFAULT_SENDER,
        do_send=not args.dry_run,
        strict=True,
        label=args.label,
        heading=args.heading,
        eyebrow=args.eyebrow,
        intro=args.intro,
        require_location_match=True,
        allow_low_coverage=True,
        sent_dedup_keys=sent_keys,
        verify_links=not args.no_verify_links,
    )
    if rc == 0 and not args.dry_run:
        statefile = REPO / "personalized_mail.txt"
        now = dt.datetime.now().isoformat(timespec="seconds")
        if statefile.exists():
            mailer.update_last_sent(str(statefile), {args.to.lower(): now})
        mailer._record_send_history(
            cfg,
            email=args.to,
            name=args.name,
            roles=args.roles,
            location="remote,anywhere,worldwide",
            subject=subject,
            picks=picks,
            idx=idx,
        )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
