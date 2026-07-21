"""Niche scraper for audio editor, video editor, and UI designer jobs.

This is intentionally NOT fresher-only and NOT internships-only. It targets a
subscriber who wants current job openings across scrape-friendly public boards,
while excluding Internshala and Naukri entirely.

Sources used here are API/RSS-first for stability:
  - The Muse public jobs API (creative/media/design categories)
  - Remotive public remote jobs API (keyword searches)
  - RemoteOK public JSON feed
  - We Work Remotely public RSS feeds
  - Working Nomads public JSON feed
  - Himalayas public jobs API
  - Arbeitnow public jobs API

Run:
  python3 tools/scrape_av_ui_jobs.py --days 14
  python3 tools/scrape_av_ui_jobs.py --dry-run --days 30
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
from datetime import timedelta
from pathlib import Path
from typing import Iterable

import feedparser
import httpx
from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, enrich  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402
from pipelines.common.utils import clean_html, now_utc, parse_date  # noqa: E402

THEMUSE_API = "https://www.themuse.com/api/public/jobs"
REMOTIVE_API = "https://remotive.com/api/remote-jobs"
REMOTEOK_API = "https://remoteok.com/api"
WORKING_NOMADS_API = "https://www.workingnomads.com/api/exposed_jobs/"
HIMALAYAS_API = "https://himalayas.app/jobs/api"
ARBEITNOW_API = "https://www.arbeitnow.com/api/job-board-api"
DRIBBBLE_JOBS = "https://dribbble.com/jobs"
BEHANCE_JOBS = "https://www.behance.net/joblist"
ENTERTAINMENT_CAREERS_SEARCHES = [
    "audio-editor",
    "podcast-editor",
    "video-editor",
    "ui-designer",
]

WWR_FEEDS = [
    "https://weworkremotely.com/remote-jobs.rss",
    "https://weworkremotely.com/categories/remote-design-jobs.rss",
    "https://weworkremotely.com/categories/remote-marketing-jobs.rss",
]

THEMUSE_CATEGORIES = [
    "Design and UX",
    "Arts",
    "Media, PR, and Communications",
    "Advertising and Marketing",
]

SEARCH_TERMS = [
    "audio editor",
    "podcast editor",
    "sound editor",
    "video editor",
    "video producer",
    "motion graphics",
    "motion designer",
    "youtube editor",
    "ui designer",
    "ui ux designer",
    "user interface designer",
    "visual designer",
]

AUDIO_RE = re.compile(
    r"\b(audio editor|podcast editor|sound editor|dialogue editor|dialog editor|"
    r"audio producer|podcast producer|audio engineer|sound designer|mix(?:ing)? engineer)\b",
    re.I,
)
VIDEO_RE = re.compile(
    r"\b(video editor|video producer|post[- ]production editor|youtube editor|"
    r"reels editor|shorts editor|content editor.*video|video content editor|"
    r"motion graphics?|motion designer|after effects designer|videographer)\b",
    re.I,
)
UI_RE = re.compile(
    r"\b(ui designer|ui/ux designer|ux/ui designer|user interface designer|"
    r"interface designer|visual designer|web ui designer|product designer\s*\(ui|"
    r"product designer.*\bui\b)\b",
    re.I,
)
INTERNSHIP_RE = re.compile(
    r"\b(intern|internship|apprentice|apprenticeship|trainee|co[- ]?op|student)\b",
    re.I,
)
NOISE_RE = re.compile(
    r"\b(senior manager|director|head of|vp|vice president|sales|account executive)\b",
    re.I,
)


def role_family(title: str) -> str | None:
    if AUDIO_RE.search(title):
        return "audio_editor"
    if VIDEO_RE.search(title):
        return "video_editor"
    if UI_RE.search(title):
        return "ui_designer"
    return None


def keep_posting(p: Posting, cutoff) -> bool:
    title = p.title or ""
    if not role_family(title):
        return False
    if INTERNSHIP_RE.search(f"{title} {p.job_type_raw}"):
        return False
    if NOISE_RE.search(title):
        return False
    if p.posted_date and p.posted_date < cutoff:
        return False
    return bool(p.apply_url and p.apply_url.startswith("http"))


def annotate(p: Posting) -> Posting:
    family = role_family(p.title or "")
    p.tags = list(dict.fromkeys([*(p.tags or []), "av-ui-jobs", family or ""]))
    p.fresher_site = False
    return p


async def fetch_themuse(client: httpx.AsyncClient, cfg: Config, pages: int) -> list[Posting]:
    out: list[Posting] = []
    for category in THEMUSE_CATEGORIES:
        for page in range(pages):
            try:
                resp = await client.get(THEMUSE_API, params={"page": page, "category": category})
                if resp.status_code != 200:
                    break
                results = resp.json().get("results", [])
            except Exception:  # noqa: BLE001
                break
            if not results:
                break
            for item in results:
                title = (item.get("name") or "").strip()
                if not role_family(title):
                    continue
                locs = [(loc.get("name") or "") for loc in (item.get("locations") or [])]
                levels = [(lvl.get("name") or "") for lvl in (item.get("levels") or [])]
                cats = [(cat.get("name") or "") for cat in (item.get("categories") or [])]
                url = ((item.get("refs") or {}).get("landing_page") or "").strip()
                out.append(Posting(
                    source="avui:themuse",
                    external_id=str(item.get("id") or ""),
                    title=title,
                    company=((item.get("company") or {}).get("name") or "").strip(),
                    apply_url=url,
                    posted_date=parse_date(item.get("publication_date")),
                    location_raw=", ".join(x for x in locs if x),
                    region_raw=", ".join(x for x in locs if x),
                    remote_flag=any("remote" in x.lower() for x in locs),
                    seniority_raw=", ".join(x for x in levels if x),
                    description_text=clean_html(item.get("contents")),
                    tags=[x for x in cats if x],
                ))
            await asyncio.sleep(0.15)
    return out


async def fetch_remotive(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for term in SEARCH_TERMS:
        try:
            resp = await client.get(REMOTIVE_API, params={"search": term})
            if resp.status_code != 200:
                continue
            jobs = resp.json().get("jobs", [])
        except Exception:  # noqa: BLE001
            continue
        for item in jobs:
            title = (item.get("title") or "").strip()
            if not role_family(title):
                continue
            out.append(Posting(
                source="avui:remotive",
                external_id=str(item.get("id") or ""),
                title=title,
                company=(item.get("company_name") or "").strip(),
                apply_url=(item.get("url") or "").strip(),
                posted_date=parse_date(item.get("publication_date")),
                location_raw=(item.get("candidate_required_location") or "Remote").strip(),
                region_raw=(item.get("candidate_required_location") or "Remote").strip(),
                remote_flag=True,
                work_mode="Remote",
                job_type_raw=(item.get("job_type") or "").strip(),
                salary_raw=(item.get("salary") or "").strip(),
                description_text=clean_html(item.get("description"))[:5000],
                tags=[str(t) for t in (item.get("tags") or [])],
            ))
        await asyncio.sleep(0.2)
    return out


async def fetch_remoteok(client: httpx.AsyncClient) -> list[Posting]:
    try:
        resp = await client.get(REMOTEOK_API)
        if resp.status_code != 200:
            return []
        items = resp.json()
    except Exception:  # noqa: BLE001
        return []
    out: list[Posting] = []
    for item in items:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        title = (item.get("position") or "").strip()
        if not role_family(title):
            continue
        out.append(Posting(
            source="avui:remoteok",
            external_id=str(item.get("id") or item.get("slug") or ""),
            title=title,
            company=(item.get("company") or "").strip(),
            apply_url=(item.get("apply_url") or item.get("url") or "").strip(),
            posted_date=parse_date(item.get("date") or item.get("epoch")),
            location_raw=(item.get("location") or "Remote").strip(),
            region_raw=(item.get("location") or "Remote").strip(),
            remote_flag=True,
            description_text=clean_html(item.get("description"))[:5000],
            tags=[str(t) for t in (item.get("tags") or [])],
        ))
    return out


async def fetch_weworkremotely(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    seen: set[str] = set()
    region_re = re.compile(r"Region:\s*([^\n<|]+)", re.I)
    for url in WWR_FEEDS:
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                continue
        except Exception:  # noqa: BLE001
            continue
        parsed = feedparser.parse(resp.text)
        for entry in parsed.entries:
            link = (entry.get("link") or "").strip()
            if not link or link in seen:
                continue
            seen.add(link)
            title_raw = entry.get("title", "")
            company, title = ("", title_raw)
            if ":" in title_raw:
                company, title = [part.strip() for part in title_raw.split(":", 1)]
            if not role_family(title):
                continue
            summary = entry.get("summary", "") or ""
            match = region_re.search(summary)
            region = match.group(1).strip() if match else "Remote"
            out.append(Posting(
                source="avui:weworkremotely",
                external_id=link,
                title=title,
                company=company,
                apply_url=link,
                posted_date=parse_date(entry.get("published_parsed") or entry.get("published")),
                location_raw=region,
                region_raw=region,
                remote_flag=True,
                description_text=clean_html(summary),
                tags=[t.get("term", "") for t in entry.get("tags", []) if t.get("term")],
            ))
    return out


async def fetch_working_nomads(client: httpx.AsyncClient) -> list[Posting]:
    try:
        resp = await client.get(WORKING_NOMADS_API)
        if resp.status_code != 200:
            return []
        items = resp.json()
    except Exception:  # noqa: BLE001
        return []
    out: list[Posting] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or "").strip()
        if not role_family(title):
            continue
        tags = item.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        out.append(Posting(
            source="avui:working_nomads",
            external_id=(item.get("url") or title),
            title=title,
            company=(item.get("company_name") or "").strip(),
            apply_url=(item.get("url") or "").strip(),
            posted_date=parse_date(item.get("pub_date")),
            location_raw=(item.get("location") or "Remote").strip(),
            region_raw=(item.get("location") or "Remote").strip(),
            remote_flag=True,
            description_text=clean_html(item.get("description")),
            tags=[str(t) for t in tags],
        ))
    return out


async def fetch_himalayas(client: httpx.AsyncClient, pages: int) -> list[Posting]:
    out: list[Posting] = []
    for page in range(pages):
        try:
            resp = await client.get(HIMALAYAS_API, params={"limit": 20, "offset": page * 20})
            if resp.status_code != 200:
                break
            jobs = resp.json().get("jobs", [])
        except Exception:  # noqa: BLE001
            break
        if not jobs:
            break
        for item in jobs:
            title = (item.get("title") or "").strip()
            if not role_family(title):
                continue
            slug = item.get("slug") or ""
            url = (item.get("applicationLink") or item.get("url")
                   or (f"https://himalayas.app/jobs/{slug}" if slug else "")).strip()
            loc = item.get("locationRestrictions") or []
            out.append(Posting(
                source="avui:himalayas",
                external_id=str(item.get("guid") or item.get("id") or slug or ""),
                title=title,
                company=(item.get("companyName") or "").strip(),
                apply_url=url,
                posted_date=parse_date(item.get("pubDate")),
                location_raw=", ".join(str(x) for x in loc),
                region_raw=", ".join(str(x) for x in loc),
                remote_flag=True,
                seniority_raw=", ".join(str(x) for x in (item.get("seniority") or [])),
                job_type_raw=(item.get("employmentType") or "").strip(),
                salary_min=item.get("minSalary") or None,
                salary_max=item.get("maxSalary") or None,
                description_text=clean_html(item.get("excerpt") or item.get("description")),
                deadline=parse_date(item.get("expiryDate")),
                tags=[str(t) for t in (item.get("categories") or [])],
            ))
    return out


async def fetch_arbeitnow(client: httpx.AsyncClient, pages: int) -> list[Posting]:
    out: list[Posting] = []
    for page in range(1, pages + 1):
        try:
            resp = await client.get(ARBEITNOW_API, params={"page": page})
            if resp.status_code != 200:
                break
            rows = resp.json().get("data", [])
        except Exception:  # noqa: BLE001
            break
        if not rows:
            break
        for item in rows:
            title = (item.get("title") or "").strip()
            if not role_family(title):
                continue
            out.append(Posting(
                source="avui:arbeitnow",
                external_id=str(item.get("slug") or ""),
                title=title,
                company=(item.get("company_name") or "").strip(),
                apply_url=(item.get("url") or "").strip(),
                posted_date=parse_date(item.get("created_at")),
                location_raw=(item.get("location") or "").strip(),
                region_raw=(item.get("location") or "").strip(),
                remote_flag=bool(item.get("remote")),
                job_type_raw=", ".join(str(t) for t in (item.get("job_types") or [])),
                description_text=clean_html(item.get("description")),
                tags=[str(t) for t in (item.get("tags") or [])],
            ))
    return out


def _posted_days_ago(text: str):
    match = re.search(r"posted\s+(\d+)\s+days?\s+ago", text, re.I)
    if match:
        return now_utc() - timedelta(days=int(match.group(1)))
    if re.search(r"posted\s+today", text, re.I):
        return now_utc()
    return None


async def fetch_dribbble(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for term in ("ui designer", "ui ux designer", "visual designer"):
        try:
            resp = await client.get(DRIBBBLE_JOBS, params={"keyword": term})
            if resp.status_code != 200:
                continue
        except Exception:  # noqa: BLE001
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        for li in soup.select("li.job-list-item"):
            title_el = li.select_one(".job-board-job-title")
            company_el = li.select_one(".job-board-job-company")
            link_el = li.select_one("a.form-btn[href]") or li.select_one("a.job-link[href]")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            title = re.sub(r"^\[still open\]\s*", "", title, flags=re.I).strip()
            if not role_family(title):
                continue
            location_el = li.select_one(".location")
            posted_el = li.select_one(".posted-on")
            href = link_el["href"] if link_el else ""
            url = href if href.startswith("http") else f"https://dribbble.com{href}"
            out.append(Posting(
                source="avui:dribbble",
                external_id=href,
                title=title,
                company=company_el.get_text(" ", strip=True) if company_el else "",
                apply_url=url,
                posted_date=_posted_days_ago(posted_el.get_text(" ", strip=True) if posted_el else ""),
                location_raw=location_el.get_text(" ", strip=True) if location_el else "Remote",
                region_raw=location_el.get_text(" ", strip=True) if location_el else "Remote",
                remote_flag="remote" in (location_el.get_text(" ", strip=True).lower() if location_el else "remote"),
                description_text=li.get_text(" ", strip=True),
                tags=["dribbble", "design"],
            ))
        await asyncio.sleep(0.2)
    return out


async def fetch_behance(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for term in ("video editor", "audio editor", "ui designer", "ui ux designer"):
        try:
            resp = await client.get(BEHANCE_JOBS, params={"search": term})
            if resp.status_code != 200:
                continue
        except Exception:  # noqa: BLE001
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        for card in soup.select('div[class*="JobListingCard-jobListingCard"]'):
            link_el = card.select_one('a[href*="/joblist/"]')
            title_el = card.select_one('h3[class*="JobListingCard-jobTitle"]')
            company_el = card.select_one('span[class*="JobListingCard-companyName"]')
            title = title_el.get_text(" ", strip=True) if title_el else ""
            if not role_family(title):
                continue
            href = link_el["href"] if link_el else ""
            text = card.get_text(" ", strip=True)
            location = "Remote" if "Remote" in text else ""
            if not location:
                # Behance cards put location near the company; this fallback keeps
                # the row usable without depending on generated class hashes.
                location_match = re.search(r"\b([A-Z][A-Za-z .'-]+,\s*[A-Z][A-Za-z .'-]+|India|United States)\b", text)
                location = location_match.group(1) if location_match else ""
            out.append(Posting(
                source="avui:behance",
                external_id=href.rsplit("/", 2)[-2] if "/" in href else href,
                title=title,
                company=company_el.get_text(" ", strip=True) if company_el else "",
                apply_url=href,
                posted_date=None,
                location_raw=location,
                region_raw=location,
                remote_flag="remote" in text.lower(),
                job_type_raw="Freelance" if "Freelance" in text else ("Full-time" if "Full-Time" in text else ""),
                salary_raw="",
                description_text=text,
                tags=["behance", "creative"],
            ))
        await asyncio.sleep(0.2)
    return out


async def fetch_entertainmentcareers(client: httpx.AsyncClient, pages: int) -> list[Posting]:
    out: list[Posting] = []
    for slug in ENTERTAINMENT_CAREERS_SEARCHES:
        for page in range(1, pages + 1):
            url = f"https://www.entertainmentcareers.net/jobs/s/{slug}/"
            params = {"page": page} if page > 1 else None
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    break
            except Exception:  # noqa: BLE001
                break
            soup = BeautifulSoup(resp.text, "html.parser")
            blocks = soup.select("div.result_block")
            if not blocks:
                break
            for block in blocks:
                title_el = block.select_one(".result_title a[href]")
                company_el = block.select_one(".result-company")
                location_el = block.select_one(".result-location")
                date_el = block.select_one(".result-dateline")
                context_el = block.select_one(".context")
                title = title_el.get_text(" ", strip=True) if title_el else ""
                if not role_family(title):
                    continue
                href = title_el["href"] if title_el else ""
                apply_url = href if href.startswith("http") else f"https://www.entertainmentcareers.net{href}"
                job_type = ""
                description = context_el.get_text(" ", strip=True) if context_el else ""
                chip = context_el.select_one(".desc-chip") if context_el else None
                if chip:
                    job_type = chip.get_text(" ", strip=True)
                location = location_el.get_text(" ", strip=True) if location_el else ""
                location = re.sub(r"^Location:\s*", "", location, flags=re.I).strip()
                out.append(Posting(
                    source="avui:entertainmentcareers",
                    external_id=href,
                    title=title,
                    company=company_el.get_text(" ", strip=True) if company_el else "",
                    apply_url=apply_url,
                    posted_date=parse_date(date_el.get_text(" ", strip=True) if date_el else ""),
                    location_raw=location,
                    region_raw=location,
                    remote_flag="remote" in location.lower() or "remote" in description.lower(),
                    job_type_raw=job_type,
                    description_text=description,
                    tags=["entertainmentcareers", "media"],
                ))
            await asyncio.sleep(0.25)
    return out


def dedupe(postings: Iterable[Posting]) -> list[Posting]:
    seen: set[str] = set()
    out: list[Posting] = []
    for p in postings:
        key = p.dedup_key()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


async def scrape(days: int, dry_run: bool, pages: int) -> list[Posting]:
    cfg = Config(
        tier_name="av_ui_jobs",
        include_undated=False,
        keep_only_fresher=False,
        per_source_page_limit=pages,
    ).resolve_dates()
    cutoff = now_utc() - timedelta(days=days)
    async with httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": cfg.user_agent},
    ) as client:
        batches = await asyncio.gather(
            fetch_themuse(client, cfg, pages),
            fetch_remotive(client),
            fetch_remoteok(client),
            fetch_weworkremotely(client),
            fetch_working_nomads(client),
            fetch_himalayas(client, pages),
            fetch_arbeitnow(client, pages),
            fetch_dribbble(client),
            fetch_behance(client),
            fetch_entertainmentcareers(client, pages),
        )

    kept: list[Posting] = []
    for p in dedupe(p for batch in batches for p in batch):
        if not keep_posting(p, cutoff):
            continue
        annotate(p)
        enrich.enrich(p, cfg)
        p.is_fresher = False  # This subscriber asked for jobs, not internship/fresher gating.
        if role_family(p.title or "") == "ui_designer":
            p.role_category = "Design"
        elif role_family(p.title or "") == "video_editor":
            p.role_category = "Writing / Content"
        else:
            p.role_category = "Other"
        p.notes = f"src={p.source}; niche={role_family(p.title or '')}; not_internship=true"
        kept.append(p)

    if kept and not dry_run:
        # Empty observed set because this is a filtered slice of shared sources.
        new, updated, _ = db_writer.write(kept, cfg, set())
        print(f"[db] {new} new, {updated} updated -> {cfg.db_path}")

    return sorted(kept, key=lambda p: (p.posted_date is not None, p.posted_date), reverse=True)


def print_summary(postings: list[Posting]) -> None:
    by_family: dict[str, int] = {}
    by_source: dict[str, int] = {}
    for p in postings:
        by_family[role_family(p.title or "") or "other"] = by_family.get(role_family(p.title or "") or "other", 0) + 1
        by_source[p.source] = by_source.get(p.source, 0) + 1
    print(f"\nTOTAL AV/UI latest jobs: {len(postings)}")
    print("by family:", ", ".join(f"{k}={v}" for k, v in sorted(by_family.items())))
    print("by source:", ", ".join(f"{k}={v}" for k, v in sorted(by_source.items())))
    for p in postings[:60]:
        posted = p.posted_date.date().isoformat() if p.posted_date else "n/a"
        print(
            f"  • {posted:10} | {(role_family(p.title or '') or ''):13} | "
            f"{p.title[:48]:48} | {p.company[:20]:20} | {p.source}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=30, help="latest posted-date lookback")
    parser.add_argument("--pages", type=int, default=8, help="pages per paginated source")
    parser.add_argument("--dry-run", action="store_true", help="fetch and filter without DB writes")
    args = parser.parse_args()
    postings = asyncio.run(scrape(args.days, args.dry_run, args.pages))
    print_summary(postings)
    return 0 if postings else 1


if __name__ == "__main__":
    raise SystemExit(main())
