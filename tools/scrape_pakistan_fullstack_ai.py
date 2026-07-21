"""Special Pakistan/remote scraper for full-stack AI web-app roles.

Fetches Pakistan-facing public job pages first (Mustakbil), then augments with
remote public APIs. Keeps only fresher/junior/internship-friendly software roles
and writes them to the shared DB. This script intentionally uses an empty
observed-source set when writing so a niche slice never expires broader source
rows from the main pipelines.

Usage:
    python3 tools/scrape_pakistan_fullstack_ai.py
    python3 tools/scrape_pakistan_fullstack_ai.py --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, enrich  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402
from pipelines.common.utils import clean_html, parse_date  # noqa: E402

MUSTAKBIL_LISTS = [
    "https://www.mustakbil.com/jobs/pakistan/online/computer-software",
    "https://www.mustakbil.com/jobs/pakistan/online/web-e-commerce",
    "https://www.mustakbil.com/jobs/pakistan/lahore/computer-software",
    "https://www.mustakbil.com/jobs/pakistan/islamabad/computer-software",
    "https://www.mustakbil.com/jobs/pakistan/karachi/computer-software",
]

REMOTIVE_API = "https://remotive.com/api/remote-jobs"
REMOTIVE_SEARCHES = [
    "full stack developer",
    "full stack engineer",
    "frontend developer",
    "backend developer",
    "software engineer intern",
    "ai developer",
    "generative ai developer",
    "next.js developer",
    "react developer",
]

REMOTEOK_API = "https://remoteok.com/api"
JOBICY_API = "https://jobicy.com/api/v2/remote-jobs"

ROLE_RE = re.compile(
    r"\b(full[- ]?stack|frontend|front[- ]?end|backend|back[- ]?end|"
    r"software (engineer|developer)|web developer|react|next\.?js|node\.?js|"
    r"python developer|mern|ai[- ]?powered|agentic ai|generative ai|gen ?ai|"
    r"llm|langchain|langgraph|rag|fastapi)\b",
    re.I,
)
AI_WEB_RE = re.compile(
    r"\b(ai[- ]?powered|agentic ai|generative ai|gen ?ai|llm|langchain|"
    r"langgraph|rag|openai|fastapi|next\.?js|react|node\.?js|python|"
    r"web app|saas|full[- ]?stack)\b",
    re.I,
)
SENIOR_RE = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|architect|manager|head|cto|"
    r"chief|5\+?\s*years?|4\+?\s*years?|3\+?\s*years?)\b",
    re.I,
)


def _relevant(title: str, desc: str = "") -> bool:
    blob = f"{title} {desc[:800]}"
    if not ROLE_RE.search(blob):
        return False
    return True


def _prefer_ai_web(title: str, desc: str = "") -> bool:
    return bool(AI_WEB_RE.search(f"{title} {desc[:1000]}"))


def _salary_from_jsonld(data: dict) -> str:
    base = data.get("baseSalary") or {}
    if not isinstance(base, dict):
        return ""
    currency = base.get("currency") or ""
    value = base.get("value") or {}
    if isinstance(value, dict):
        min_v = value.get("minValue")
        max_v = value.get("maxValue")
        unit = value.get("unitText") or ""
        if min_v and max_v:
            return f"{min_v}-{max_v} {currency} {unit}".strip()
        if min_v or max_v:
            return f"{min_v or max_v} {currency} {unit}".strip()
    return ""


def _loc_from_jsonld(data: dict) -> tuple[str, bool]:
    locations = data.get("jobLocation") or []
    if isinstance(locations, dict):
        locations = [locations]
    parts: list[str] = []
    for loc in locations:
        if not isinstance(loc, dict):
            continue
        addr = loc.get("address") or {}
        if not isinstance(addr, dict):
            continue
        city = addr.get("addressLocality") or ""
        region = addr.get("addressRegion") or ""
        country = addr.get("addressCountry") or ""
        text = ", ".join(x for x in (city, region, country) if x)
        if text:
            parts.append(text)
    applicant_loc = data.get("applicantLocationRequirements") or {}
    if isinstance(applicant_loc, dict):
        name = applicant_loc.get("name") or ""
        if name:
            parts.append(name)
    blob = " ".join(parts + [str(data.get("jobLocationType") or ""), data.get("title") or ""])
    remote = bool(re.search(r"\b(remote|online|work from home|telecommute)\b", blob, re.I))
    return ", ".join(dict.fromkeys(parts)) or ("Remote, Pakistan" if remote else "Pakistan"), remote


def _experience_months(data: dict) -> int | None:
    req = data.get("experienceRequirements") or {}
    if not isinstance(req, dict):
        return None
    months = req.get("monthsOfExperience")
    try:
        return int(months)
    except (TypeError, ValueError):
        return None


async def fetch_mustakbil(client: httpx.AsyncClient) -> list[Posting]:
    detail_urls: list[str] = []
    seen_urls: set[str] = set()
    for url in MUSTAKBIL_LISTS:
        try:
            resp = await client.get(url)
        except Exception:
            continue
        if resp.status_code >= 400 and resp.status_code != 404:
            continue
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.select('a[href*="/jobs/job/"]'):
            href = a.get("href") or ""
            full = urljoin("https://www.mustakbil.com", href).split("?")[0]
            title_hint = a.get_text(" ", strip=True)
            if full in seen_urls:
                continue
            if title_hint and not _relevant(title_hint):
                # Detail pages can still include useful titles in nearby text,
                # but this cheap guard keeps the crawl small.
                continue
            seen_urls.add(full)
            detail_urls.append(full)
        await asyncio.sleep(0.15)

    postings: list[Posting] = []
    for url in detail_urls[:80]:
        try:
            resp = await client.get(url)
        except Exception:
            continue
        if resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "lxml")
        jsonld = None
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.get_text(strip=True))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("@type") == "JobPosting":
                jsonld = data
                break
        if not jsonld:
            continue
        title = (jsonld.get("title") or "").strip()
        desc = clean_html(jsonld.get("description"))
        if not title or not _relevant(title, desc):
            continue
        if SENIOR_RE.search(title) and "intern" not in title.lower() and "junior" not in title.lower():
            continue
        company_data = jsonld.get("hiringOrganization") or {}
        company = company_data.get("name") if isinstance(company_data, dict) else ""
        loc, remote = _loc_from_jsonld(jsonld)
        job_type = jsonld.get("employmentType") or ""
        months = _experience_months(jsonld)
        exp_text = ""
        if months is not None:
            years = months / 12
            exp_text = f"Experience: {years:g} years."
            desc = f"{desc} {exp_text}"
        identifier = jsonld.get("identifier") or {}
        external_id = ""
        if isinstance(identifier, dict):
            external_id = str(identifier.get("value") or "")
        tags = ["pakistan", "mustakbil", "ai-web" if _prefer_ai_web(title, desc) else "full-stack"]
        postings.append(Posting(
            source="mustakbil_pk",
            external_id=external_id or url.rsplit("/", 1)[-1],
            title=title,
            company=(company or "Mustakbil listing").strip(),
            apply_url=url,
            posted_date=parse_date(jsonld.get("datePosted")),
            location_raw=loc,
            region_raw="Pakistan",
            remote_flag=remote,
            job_type_raw=", ".join(job_type) if isinstance(job_type, list) else str(job_type),
            seniority_raw="entry" if (months is not None and months <= 12)
            or re.search(r"\b(intern|junior|entry|fresh)\b", f"{title} {desc}", re.I) else "",
            salary_raw=_salary_from_jsonld(jsonld),
            description_text=desc[:5000],
            deadline=parse_date(jsonld.get("validThrough")),
            tags=tags,
        ))
        await asyncio.sleep(0.15)
    return postings


async def fetch_remotive(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    seen: set[str] = set()
    for term in REMOTIVE_SEARCHES:
        try:
            resp = await client.get(REMOTIVE_API, params={"search": term})
            if resp.status_code != 200:
                continue
            jobs = resp.json().get("jobs", []) or []
        except Exception:
            continue
        for job in jobs:
            title = (job.get("title") or "").strip()
            desc = clean_html(job.get("description"))[:5000]
            if not title or not _relevant(title, desc):
                continue
            url = (job.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            loc = (job.get("candidate_required_location") or "").strip() or "Remote"
            tags = (job.get("tags") or []) + ["remote", "ai-web" if _prefer_ai_web(title, desc) else "full-stack"]
            out.append(Posting(
                source="remotive",
                external_id=str(job.get("id") or url),
                title=title,
                company=(job.get("company_name") or "").strip(),
                apply_url=url,
                posted_date=parse_date(job.get("publication_date")),
                location_raw=loc,
                region_raw=loc,
                remote_flag=True,
                work_mode="Remote",
                job_type_raw=(job.get("job_type") or ""),
                salary_raw=(job.get("salary") or ""),
                description_text=desc,
                tags=tags,
            ))
        await asyncio.sleep(0.2)
    return out


async def fetch_remoteok(client: httpx.AsyncClient) -> list[Posting]:
    try:
        resp = await client.get(REMOTEOK_API)
        if resp.status_code != 200:
            return []
        items = resp.json()
    except Exception:
        return []
    out: list[Posting] = []
    for job in items:
        if not isinstance(job, dict) or not job.get("position"):
            continue
        title = (job.get("position") or "").strip()
        desc = clean_html(job.get("description"))[:5000]
        if not _relevant(title, desc):
            continue
        url = (job.get("apply_url") or job.get("url") or "").strip()
        if not url:
            continue
        loc = (job.get("location") or "").strip() or "Remote"
        out.append(Posting(
            source="remoteok",
            external_id=str(job.get("id") or url),
            title=title,
            company=(job.get("company") or "").strip(),
            apply_url=url,
            posted_date=parse_date(job.get("date")),
            location_raw=loc,
            region_raw=loc,
            remote_flag=True,
            work_mode="Remote",
            salary_min=job.get("salary_min"),
            salary_max=job.get("salary_max"),
            salary_currency="USD" if job.get("salary_min") or job.get("salary_max") else "",
            description_text=desc,
            tags=(job.get("tags") or []) + ["remote", "ai-web" if _prefer_ai_web(title, desc) else "full-stack"],
        ))
    return out


async def fetch_jobicy(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for term in ("full stack", "frontend", "backend", "react", "nextjs", "ai developer"):
        try:
            resp = await client.get(JOBICY_API, params={"count": 50, "tag": term})
            if resp.status_code != 200:
                continue
            jobs = resp.json().get("jobs", []) or []
        except Exception:
            continue
        for job in jobs:
            title = (job.get("jobTitle") or "").strip()
            desc = clean_html(job.get("jobDescription"))[:5000]
            if not title or not _relevant(title, desc):
                continue
            url = (job.get("url") or "").strip()
            if not url:
                continue
            loc = (job.get("jobGeo") or "Remote").strip()
            out.append(Posting(
                source="jobicy",
                external_id=str(job.get("id") or url),
                title=title,
                company=(job.get("companyName") or "").strip(),
                apply_url=url,
                posted_date=parse_date(job.get("pubDate")),
                location_raw=loc,
                region_raw=loc,
                remote_flag=True,
                work_mode="Remote",
                job_type_raw=(job.get("jobType") or ""),
                seniority_raw=(job.get("jobLevel") or ""),
                salary_raw=(job.get("annualSalaryMin") and job.get("annualSalaryMax") and
                            f"{job.get('annualSalaryMin')}-{job.get('annualSalaryMax')} USD") or "",
                description_text=desc,
                tags=(job.get("jobIndustry") or []) + ["remote", "ai-web" if _prefer_ai_web(title, desc) else "full-stack"],
            ))
        await asyncio.sleep(0.2)
    return out


async def main_async(dry_run: bool) -> list[Posting]:
    cfg = Config(tier_name="pakistan_fullstack_ai", include_undated=True,
                 keep_only_fresher=True)
    cfg.resolve_dates()
    async with httpx.AsyncClient(
        timeout=30,
        follow_redirects=True,
        headers={"User-Agent": cfg.user_agent, "Accept": "text/html,application/json,*/*"},
    ) as client:
        batches = await asyncio.gather(
            fetch_mustakbil(client),
            fetch_remotive(client),
            fetch_remoteok(client),
            fetch_jobicy(client),
        )

    seen: set[str] = set()
    kept: list[Posting] = []
    raw = [p for batch in batches for p in batch]
    for posting in raw:
        key = posting.dedup_key()
        if key in seen:
            continue
        seen.add(key)
        try:
            enrich.enrich(posting, cfg)
        except Exception:
            continue
        if not posting.is_fresher:
            continue
        if posting.work_mode != "Remote" and "pakistan" not in (posting.location_raw or "").lower():
            continue
        kept.append(posting)

    kept.sort(key=lambda p: (
        0 if "pakistan" in (p.location_raw or "").lower() else 1,
        0 if _prefer_ai_web(p.title, p.description_text) else 1,
        p.posted_date is None,
        p.posted_date,
    ), reverse=False)

    if kept and not dry_run:
        n, u, _ = db_writer.write(kept, cfg, set())
        print(f"[db] {n} new, {u} updated -> {cfg.db_path}")

    pk = sum(1 for p in kept if "pakistan" in (p.location_raw or "").lower())
    remote = sum(1 for p in kept if p.work_mode == "Remote")
    print(f"\nTOTAL Pakistan/remote full-stack AI-web fresher roles: {len(kept)} "
          f"({pk} Pakistan-facing, {remote} remote)")
    for p in kept[:80]:
        d = p.posted_date.date() if p.posted_date else "n/a"
        print(f"  • {p.title[:50]:50} | {p.company[:20]:20} | "
              f"{p.location_raw[:30]:30} | {p.work_mode[:6]:6} | {p.source[:12]:12} | {d}")
    return kept


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="fetch and filter, but do not write DB")
    args = ap.parse_args()
    asyncio.run(main_async(args.dry_run))


if __name__ == "__main__":
    main()
