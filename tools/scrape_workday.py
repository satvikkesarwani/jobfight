"""Workday early-career scraper — ALL domains.

Pulls INTERNSHIP + FRESHER/ENTRY roles across every function (engineering, ops,
product, finance, HR, managerial-track, etc.) from big companies' public Workday
career APIs, which our normal ATS probers can't reach. Tags India vs global and
writes everything to the shared DB.

  python3 tools/scrape_workday.py                # all early-career, all domains
  python3 tools/scrape_workday.py --india-only   # keep only India-located
  python3 tools/scrape_workday.py --days 40      # max posted-age (default 40)
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, enrich  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402

# (label, host, site) — all verified returning 200.
ENDPOINTS = [
    ("intel", "intel.wd1.myworkdayjobs.com", "External"),
    ("nvidia", "nvidia.wd5.myworkdayjobs.com", "NVIDIAExternalCareerSite"),
    ("micron", "micron.wd1.myworkdayjobs.com", "External"),
    ("analog-devices", "analogdevices.wd1.myworkdayjobs.com", "External"),
    ("marvell", "marvell.wd1.myworkdayjobs.com", "MarvellCareers"),
    ("globalfoundries", "globalfoundries.wd1.myworkdayjobs.com", "External"),
    ("applied-materials", "amat.wd1.myworkdayjobs.com", "External"),
    ("nxp", "nxp.wd3.myworkdayjobs.com", "careers"),
]

# Broad early-career search terms across ALL domains.
SEARCHES = ["intern", "internship", "graduate", "new grad", "new college graduate",
            "entry level", "trainee", "apprentice", "university", "campus",
            "co-op", "early career", "associate", "rotational", "student"]

# Title must look genuinely early-career...
_EARLY = re.compile(r"\b(intern|internship|student|co-?op|university|new ?grad|"
                    r"newgrad|new college grad|graduate|trainee|apprentice|"
                    r"early career|early-career|campus|entry[- ]level|associate|"
                    r"rotational)\b", re.I)
# ...and NOT senior/experienced.
_SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|"
                     r"architect|\bmts\b|distinguished|head|fellow|expert|"
                     r"experienced|iii|iv|\bv\b)\b", re.I)
_INTERN = re.compile(r"\b(intern|internship|student|co-?op|apprentice|trainee)\b", re.I)
_INDIA = re.compile(r"(india|bangalore|bengaluru|hyderabad|noida|pune|chennai|"
                    r"gurgaon|gurugram|new delhi|mumbai|kolkata|ahmedabad|"
                    r"\bind\b|coimbatore|kochi)", re.I)


def _posted_days(text):
    t = (text or "").lower()
    if "today" in t or "just posted" in t:
        return 0
    if "yesterday" in t:
        return 1
    m = re.search(r"(\d+)\+?\s*day", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\+?\s*month", t)
    if m:
        return int(m.group(1)) * 30
    return None


async def _scrape(client, label, host, site, max_days, india_only):
    tenant = host.split(".")[0]
    base = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    seen, out = set(), []
    for term in SEARCHES:
        for offset in (0, 20, 40):
            try:
                r = await client.post(base, json={"limit": 20, "offset": offset,
                                                  "searchText": term, "appliedFacets": {}},
                                      headers={"Accept": "application/json"})
                if r.status_code != 200:
                    break
                postings = r.json().get("jobPostings", [])
            except Exception:  # noqa: BLE001
                break
            if not postings:
                break
            for j in postings:
                title = (j.get("title") or "").strip()
                path = j.get("externalPath") or ""
                loc = j.get("locationsText") or ""
                if not title or path in seen:
                    continue
                if not _EARLY.search(title) or _SENIOR.search(title):
                    continue
                if india_only and not _INDIA.search(loc):
                    continue
                days = _posted_days(j.get("postedOn"))
                if days is not None and days > max_days:
                    continue
                seen.add(path)
                posted = (datetime.now(timezone.utc) - timedelta(days=days)) if days is not None else None
                out.append(Posting(
                    source=f"workday:{label}", external_id=(j.get("bulletFields") or [path])[0],
                    title=title, company=label.replace("-", " ").title(),
                    apply_url=f"https://{host}/en-US/{site}{path}",
                    posted_date=posted, location_raw=loc, region_raw=loc,
                    job_type_raw=("internship" if _INTERN.search(title) else ""),
                    seniority_raw="Internship" if _INTERN.search(title) else "Entry level",
                    description_text=f"Early-career role at {label.replace('-', ' ').title()}."))
            await asyncio.sleep(0.12)
    return label, out


async def main_async(max_days, india_only):
    cfg = Config(tier_name="workday_early", include_undated=True, keep_only_fresher=False)
    cfg.resolve_dates()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        results = await asyncio.gather(*[
            _scrape(client, l, h, s, max_days, india_only) for l, h, s in ENDPOINTS],
            return_exceptions=True)

    postings = []
    print("=== per-company ===", flush=True)
    for res in results:
        if isinstance(res, Exception):
            print(f"  (company errored: {res})")
            continue
        label, found = res
        ind = sum(1 for p in found if _INDIA.search(p.location_raw or ""))
        print(f"  {label:<18} {len(found):>4} early-career  ({ind} India)", flush=True)
        postings.extend(found)

    for p in postings:
        try:
            enrich.enrich(p, cfg)
        except Exception:  # noqa: BLE001
            pass
    if postings:
        n, u, e = db_writer.write(postings, cfg, {p.source for p in postings})
        print(f"\n[db] {n} new, {u} updated -> {cfg.db_path}")
    india = [p for p in postings if _INDIA.search(p.location_raw or "")]
    interns = [p for p in postings if _INTERN.search(p.title or "")]
    print(f"\nTOTAL early-career: {len(postings)} | internships: {len(interns)} | India: {len(india)}")
    print("\ntop role categories:")
    for cat, n in Counter(p.role_category for p in postings).most_common(10):
        print(f"  {str(cat):<24} {n}")
    print("\nIndia-located sample:")
    for p in india[:25]:
        print(f"  • {p.title[:46]:46} | {p.company[:14]:14} | {p.location_raw[:22]}")
    return postings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=40)
    ap.add_argument("--india-only", action="store_true")
    args = ap.parse_args()
    asyncio.run(main_async(args.days, args.india_only))


if __name__ == "__main__":
    main()
