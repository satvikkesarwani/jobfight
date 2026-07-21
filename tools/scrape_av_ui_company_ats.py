"""Scan 500+ company ATS boards for audio/video/UI designer jobs.

This extends the AV/UI niche scraper beyond job boards into company career
pages, using public ATS APIs already supported by JobFight. It intentionally
keeps only the requested title families and excludes internships.

Run:
  python3 tools/scrape_av_ui_company_ats.py --days 7 --limit 650
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import timedelta
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, enrich  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402
from pipelines.common.utils import now_utc  # noqa: E402
from pipelines.tier_bulk.companies_data import ALL_CANDIDATES, KNOWN_ATS  # noqa: E402
from pipelines.tier_bulk.sources.probe import PROBER_BY_NAME  # noqa: E402
from tools.scrape_av_ui_jobs import INTERNSHIP_RE, NOISE_RE, role_family  # noqa: E402

# Workable rate-limits aggressively during broad scans; the board scraper already
# covers Workable-like creative roles through other public boards. Keep this
# company scan focused on stable public ATS JSON/XML endpoints.
ATS_ORDER = ("greenhouse", "lever", "ashby", "smartrecruiters", "recruitee")
SPECULATIVE_ATS_ORDER = ("greenhouse", "lever", "ashby", "smartrecruiters")


def build_company_set(limit: int) -> list[str]:
    known = [slug for ats in ATS_ORDER for slug in KNOWN_ATS.get(ats, [])]
    candidates = [slug.strip() for slug in ALL_CANDIDATES if slug and slug.strip()]
    seen: set[str] = set()
    out: list[str] = []
    for slug in [*known, *candidates]:
        key = slug.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(slug)
        if len(out) >= limit:
            break
    return out


def keep_company_posting(p: Posting, cutoff) -> bool:
    title = p.title or ""
    if not role_family(title):
        return False
    if INTERNSHIP_RE.search(f"{title} {p.job_type_raw}"):
        return False
    if NOISE_RE.search(title):
        return False
    if not p.posted_date or p.posted_date < cutoff:
        return False
    if not (p.apply_url or "").startswith("http"):
        return False
    return True


async def probe_known(client: httpx.AsyncClient, cfg: Config, ats: str, slug: str) -> list[Posting]:
    fn = PROBER_BY_NAME.get(ats)
    if not fn:
        return []
    try:
        return await fn(client, cfg, slug)
    except Exception:  # noqa: BLE001
        return []


async def probe_any(client: httpx.AsyncClient, cfg: Config, slug: str) -> list[Posting]:
    for ats in SPECULATIVE_ATS_ORDER:
        rows = await probe_known(client, cfg, ats, slug)
        if rows:
            return rows
    return []


async def scrape(days: int, limit: int, dry_run: bool, concurrency: int) -> list[Posting]:
    cfg = Config(
        tier_name="av_ui_company_ats",
        include_undated=False,
        keep_only_fresher=False,
        request_timeout=18.0,
        max_retries=1,
    ).resolve_dates()
    cutoff = now_utc() - timedelta(days=days)
    companies = build_company_set(limit)

    known_lookup: dict[str, str] = {}
    for ats in ATS_ORDER:
        for slug in KNOWN_ATS.get(ats, []):
            known_lookup[slug.lower()] = ats

    sem = asyncio.Semaphore(concurrency)

    async def run(slug: str) -> tuple[str, list[Posting]]:
        async with sem:
            ats = known_lookup.get(slug.lower())
            rows = await (probe_known(client, cfg, ats, slug) if ats else probe_any(client, cfg, slug))
            return slug, rows

    async with httpx.AsyncClient(
        timeout=cfg.request_timeout,
        follow_redirects=True,
        headers={"User-Agent": cfg.user_agent},
    ) as client:
        results = await asyncio.gather(*(run(slug) for slug in companies))

    kept: list[Posting] = []
    boards_with_matches = 0
    for slug, rows in results:
        matching = []
        for p in rows:
            if not keep_company_posting(p, cutoff):
                continue
            family = role_family(p.title or "") or ""
            p.source = f"avui:company:{p.source.replace('ats:', '')}"
            p.tags = list(dict.fromkeys([*(p.tags or []), "av-ui-company", family]))
            enrich.enrich(p, cfg)
            p.is_fresher = False
            if family == "ui_designer":
                p.role_category = "Design"
            elif family == "video_editor":
                p.role_category = "Writing / Content"
            else:
                p.role_category = "Other"
            p.notes = f"src={p.source}; niche={family}; company_scan={slug}; not_internship=true"
            matching.append(p)
        if matching:
            boards_with_matches += 1
            kept.extend(matching)

    # Dedup across ATS aliases and duplicate board variants.
    deduped: list[Posting] = []
    seen: set[str] = set()
    for p in kept:
        key = p.dedup_key()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(p)

    if deduped and not dry_run:
        new, updated, _ = db_writer.write(deduped, cfg, set())
        print(f"[db] {new} new, {updated} updated -> {cfg.db_path}")

    print(f"[scan] checked {len(companies)} company slugs; {boards_with_matches} had AV/UI matches")
    return sorted(deduped, key=lambda p: p.posted_date, reverse=True)


def print_summary(postings: list[Posting]) -> None:
    by_family: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for p in postings:
        family = role_family(p.title or "") or "other"
        by_family[family] = by_family.get(family, 0) + 1
        by_source[p.source] = by_source.get(p.source, 0) + 1
    print(f"\nTOTAL company ATS AV/UI jobs: {len(postings)}")
    print("by family:", ", ".join(f"{k}={v}" for k, v in sorted(by_family.items())) or "none")
    print("by source:", ", ".join(f"{k}={v}" for k, v in sorted(by_source.items())) or "none")
    for p in postings[:80]:
        posted = p.posted_date.date().isoformat() if p.posted_date else "n/a"
        family = role_family(p.title or "") or ""
        print(f"  • {posted:10} | {family:13} | {p.title[:52]:52} | {p.company[:22]:22} | {p.source}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--limit", type=int, default=650)
    parser.add_argument("--concurrency", type=int, default=16)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    postings = asyncio.run(scrape(args.days, args.limit, args.dry_run, args.concurrency))
    print_summary(postings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
