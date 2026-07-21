#!/usr/bin/env python3
"""Strict HR / recruiting early-career scraper.

High-priority HR coverage built on top of the repo's most robust live sources:

- Official ATS / career infrastructure already supported in-repo:
  Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Personio
- Internship / entry-level boards already supported in-repo:
  Internshala, Unstop, Freshersworld, Instahyre, Cutshort, The Muse
- Remote / global boards already supported in-repo:
  Remotive, Himalayas, Jobicy, Arbeitnow, We Work Remotely, Working Nomads, The Hub

Why this approach:
- The repo already has ~2700 company slugs in the ATS candidate universe and
  ~75 known ATS mappings. That lets us cover 500-1000+ employers with robust
  public JSON/XML endpoints instead of brittle HTML career-page scraping.
- HR internships are noisy on generic job boards, so this script applies a
  strict title/tag filter and writes only the HR slice to the shared DB.
- DB expiry is intentionally disabled for this slice run (`observed_sources=set()`)
  so we never expire unrelated jobs from the shared database.

Examples:
  python3 tools/scrape_hr_recruiting.py
  python3 tools/scrape_hr_recruiting.py --india-only
  python3 tools/scrape_hr_recruiting.py --sources bulk,internshala,unstop
  python3 tools/scrape_hr_recruiting.py --start 2026-07-15 --end 2026-07-15
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, runner  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.dedup import dedupe  # noqa: E402
from pipelines.common.enrich import enrich  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402
from pipelines.tier1a_remote.sources import REGISTRY as REMOTE_REGISTRY  # noqa: E402
from pipelines.tier1c_gov.sources import REGISTRY as GOV_REGISTRY  # noqa: E402
from pipelines.tier2_india.sources import REGISTRY as INDIA_REGISTRY  # noqa: E402
from pipelines.tier_bulk.config import ALL_CANDIDATES, KNOWN_ATS  # noqa: E402
from pipelines.tier_bulk.sources.probe import fetch as bulk_fetch  # noqa: E402

log = logging.getLogger("pipelines.hr")

_TITLE_POSITIVE = re.compile(
    r"\b("
    r"hr|human resources?|human capital|people ops?|people operations?|"
    r"people and culture|people partner|talent acquisition|talent sourc\w*|"
    r"recruit\w+|recruiter|recruiting coordinator|recruitment coordinator|"
    r"campus recruiter|campus hiring|employer branding|employee relations|"
    r"hrbp|hr generalist|hr coordinator|hr assistant|hr executive|"
    r"staffing|sourcer|talent partner"
    r")\b",
    re.IGNORECASE,
)
_TITLE_NEGATIVE = re.compile(
    r"\b("
    r"sales|marketing|finance|accounting|customer support|customer success|"
    r"business development|graphic design|software|developer|engineer|"
    r"operations(?!.*people)|supply chain|logistics|content writer|seo|"
    r"office boy|front office|back office|administrative assistant|"
    r"virtual assistant|medical|nurs\w+|teacher|legal"
    r")\b",
    re.IGNORECASE,
)
_TAG_POSITIVE = re.compile(
    r"\b(hr|human resources?|talent|recruit\w+|people)\b",
    re.IGNORECASE,
)

DEFAULT_SOURCES = (
    "bulk",
    "internshala",
    "unstop",
    "freshersworld",
    "instahyre",
    "cutshort",
    "themuse",
    "remotive",
    "himalayas",
    "jobicy",
    "arbeitnow",
    "weworkremotely",
    "working_nomads",
    "thehub",
)

REGISTRY = {
    "bulk": bulk_fetch,
    "internshala": INDIA_REGISTRY["internshala"],
    "unstop": INDIA_REGISTRY["unstop"],
    "freshersworld": INDIA_REGISTRY["freshersworld"],
    "instahyre": INDIA_REGISTRY["instahyre"],
    "cutshort": INDIA_REGISTRY["cutshort"],
    "themuse": GOV_REGISTRY["themuse"],
    "remotive": REMOTE_REGISTRY["remotive"],
    "himalayas": REMOTE_REGISTRY["himalayas"],
    "jobicy": REMOTE_REGISTRY["jobicy"],
    "arbeitnow": REMOTE_REGISTRY["arbeitnow"],
    "weworkremotely": REMOTE_REGISTRY["weworkremotely"],
    "working_nomads": REMOTE_REGISTRY["working_nomads"],
    "thehub": REMOTE_REGISTRY["thehub"],
}


def default_config() -> Config:
    return Config(
        tier_name="hr_recruiting",
        spreadsheet_title="JobFight — HR / Recruiting Early-Career Roles",
        enabled_sources=DEFAULT_SOURCES,
        include_undated=False,
        keep_only_fresher=True,
        concurrency=18,
        request_timeout=25.0,
        max_retries=2,
        extra={
            "known_ats": KNOWN_ATS,
            "candidates": ALL_CANDIDATES,
            "probe_concurrency": 14,
        },
    )


def _blob(*parts: Iterable[str] | str) -> str:
    flat: list[str] = []
    for part in parts:
        if isinstance(part, str):
            if part:
                flat.append(part)
            continue
        for item in part:
            if item:
                flat.append(str(item))
    return " ".join(flat)


def is_strict_hr_role(p: Posting) -> bool:
    """Strict HR / recruiting gate.

    We intentionally bias toward precision over recall. A role must look
    explicitly HR/recruiting related in the title or tags, and we avoid broad
    non-HR terms that frequently appear on generic internship boards.
    """
    title = (p.title or "").strip()
    tags = [t for t in (p.tags or []) if t]
    title_match = bool(_TITLE_POSITIVE.search(title))
    tag_match = bool(_TAG_POSITIVE.search(_blob(tags)))
    if not (title_match or tag_match):
        return False
    # If the title is explicitly HR/recruiting, let it through even if a broad
    # keyword like "operations" also appears ("People Operations Intern").
    if title_match:
        return True
    # Tag-only matches need a cleaner title to avoid noisy department bleed.
    return not _TITLE_NEGATIVE.search(title)


def _country_ok(p: Posting, india_only: bool) -> bool:
    if not india_only:
        return True
    blob = _blob(p.location_raw, p.region_raw).lower()
    return (
        "india" in blob
        or p.india_eligible == "Yes"
        or p.work_mode == "Remote"
        or "remote" in blob
    )


def process_hr(postings: List[Posting], cfg: Config, *, india_only: bool = False) -> List[Posting]:
    cfg.resolve_dates()
    kept: list[Posting] = []
    enrich_failures = 0
    for p in postings:
        if p.posted_date is not None and not (cfg.start_date <= p.posted_date.date() <= cfg.end_date):
            continue
        if p.posted_date is None and not cfg.include_undated:
            continue
        try:
            enrich(p, cfg)
        except Exception as exc:  # noqa: BLE001
            enrich_failures += 1
            log.warning("hr enrich failed for %s/%s (%r): %s", p.source, p.external_id, p.title, exc)
            continue
        if not is_strict_hr_role(p):
            continue
        if cfg.keep_only_fresher and not p.is_fresher:
            continue
        if not _country_ok(p, india_only):
            continue
        p.role_category = "HR / Recruiting"
        if "hr-strict" not in p.tags:
            p.tags.append("hr-strict")
        kept.append(p)
    kept = dedupe(kept)
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    kept.sort(key=lambda x: x.posted_date or oldest, reverse=True)
    if enrich_failures:
        log.warning("%d postings dropped due to HR enrich errors", enrich_failures)
    return kept


async def run(cfg: Config, *, india_only: bool = False) -> List[Posting]:
    raw = await runner.fetch_all(cfg, REGISTRY)
    kept = process_hr(raw, cfg, india_only=india_only)
    if cfg.write_db:
        # Slice scraper: never expire the rest of a source's rows from the shared DB.
        n_new, n_upd, _ = db_writer.write(kept, cfg, set())
        print(f"[db] {n_new} new, {n_upd} updated -> {cfg.db_path}")
    print(f"\nTOTAL strict HR / recruiting fresher roles: {len(kept)}")
    by_source: dict[str, int] = {}
    for p in kept:
        by_source[p.source] = by_source.get(p.source, 0) + 1
    if by_source:
        print("\nBy source:")
        for source, count in sorted(by_source.items(), key=lambda x: (-x[1], x[0])):
            print(f"  {source:<24} {count}")
    print("\nSample:")
    for p in kept[:25]:
        d = p.posted_date.date() if p.posted_date else "n/a"
        print(f"  • {p.title[:48]:48} | {p.company[:18]:18} | {p.location_raw[:24]:24} | {p.source[:18]:18} | {d}")
    return kept


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Strict HR / recruiting early-career scraper")
    ap.add_argument("--start", help="start date YYYY-MM-DD (inclusive)")
    ap.add_argument("--end", help="end date YYYY-MM-DD (inclusive)")
    ap.add_argument("--lookback-days", type=int, default=30)
    ap.add_argument("--sources", default=None,
                    help="comma-separated subset (default: ATS bulk + HR-relevant boards)")
    ap.add_argument("--india-only", action="store_true", help="keep only India / remote-India eligible roles")
    ap.add_argument("--no-db", action="store_true", help="fetch + filter, do not write to DB")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    cfg = default_config()
    cfg.lookback_days = args.lookback_days
    if args.start:
        cfg.start_date = datetime.strptime(args.start, "%Y-%m-%d").date()
    if args.end:
        cfg.end_date = datetime.strptime(args.end, "%Y-%m-%d").date()
    if args.sources:
        cfg.enabled_sources = tuple(s.strip() for s in args.sources.split(",") if s.strip())
    cfg.write_db = not args.no_db
    cfg.resolve_dates()
    print(
        f"[hr] window {cfg.start_date} -> {cfg.end_date} | sources={','.join(cfg.enabled_sources)} | "
        f"candidates={len(ALL_CANDIDATES)} ATS slugs"
    )
    asyncio.run(run(cfg, india_only=args.india_only))


if __name__ == "__main__":
    main()
