"""Special scraper: Digital VLSI / Design-Verification / silicon roles.

Targets semiconductor companies' public Workday career APIs (where VLSI jobs
live — our normal ATS probers can't reach Workday). Paginates each company for
VLSI/DV/silicon search terms, keeps EARLY-CAREER roles (intern/student/new-grad/
graduate/associate/entry — never senior/staff/principal), tags India vs global,
and writes them to the shared DB.

  python3 tools/scrape_vlsi.py                 # all early-career VLSI roles
  python3 tools/scrape_vlsi.py --india-only    # keep only India-located roles
  python3 tools/scrape_vlsi.py --days 40       # max posted-age (default 40)

Confirmed-reachable endpoints only. More companies (Qualcomm/AMD/Arm/TI…) return
Workday 422 = right host, wrong site path; add them here as sites are resolved.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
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

SEARCHES = ["design verification", "verification", "VLSI", "RTL", "physical design",
            "silicon design", "ASIC", "SoC design", "DFT", "analog design",
            "digital design", "design engineer"]

_VLSI = re.compile(r"\b(vlsi|asic|rtl|verilog|systemverilog|uvm|design verification|"
                   r"physical design|soc|dft|synthesis|silicon|analog design|"
                   r"mixed[- ]signal|digital design|semiconductor|fpga|tapeout|"
                   r"place and route|timing|circuit design|verification)\b", re.I)
_EARLY = re.compile(r"\b(intern|internship|student|co-?op|university|new ?grad|"
                    r"newgrad|graduate|trainee|apprentice|early career|campus|"
                    r"entry[- ]level|associate)\b", re.I)
_SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|"
                     r"architect|\bmts\b|distinguished|head|fellow|expert)\b", re.I)
_INDIA = re.compile(r"(india|bangalore|bengaluru|hyderabad|noida|pune|chennai|"
                    r"gurgaon|gurugram|new delhi|mumbai|ind\b|kolkata|ahmedabad)", re.I)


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
                if not (_VLSI.search(title) and _EARLY.search(title)):
                    continue
                if _SENIOR.search(title):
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
                    job_type_raw=("internship" if re.search(r"\b(intern|student|co-?op)\b", title, re.I) else ""),
                    seniority_raw="Entry level",
                    description_text=f"Early-career VLSI / design-verification role at {label.title()}."))
            await asyncio.sleep(0.15)
    return label, out


async def main_async(max_days, india_only):
    cfg = Config(tier_name="vlsi_special", include_undated=True, keep_only_fresher=False)
    cfg.resolve_dates()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        results = await asyncio.gather(*[
            _scrape(client, l, h, s, max_days, india_only) for l, h, s in ENDPOINTS],
            return_exceptions=True)

    postings = []
    print("=== per-company ===")
    for res in results:
        if isinstance(res, Exception):
            continue
        label, found = res
        ind = sum(1 for p in found if _INDIA.search(p.location_raw or ""))
        print(f"  {label:<18} {len(found):>3} VLSI early-career  ({ind} India)")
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
    print(f"\nTOTAL VLSI early-career: {len(postings)}  |  India-located: {len(india)}")
    print("\n=== India-located (the ones an India candidate can pursue) ===")
    for p in sorted(india, key=lambda x: x.company):
        print(f"  • {p.title[:48]:48} | {p.company[:16]:16} | {p.location_raw[:26]}")
    return postings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=40)
    ap.add_argument("--india-only", action="store_true")
    args = ap.parse_args()
    asyncio.run(main_async(args.days, args.india_only))


if __name__ == "__main__":
    main()
