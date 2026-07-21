"""Workday early-career scraper source."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta, timezone
from typing import Iterable, List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ..companies import WorkdayEndpoint


SEARCHES = (
    "intern", "internship", "graduate", "new grad", "new college graduate",
    "entry level", "trainee", "apprentice", "university", "campus",
    "co-op", "early career", "associate", "rotational", "student",
)

_EARLY = re.compile(
    r"\b(intern|internship|student|co-?op|university|new ?grad|newgrad|"
    r"new college grad|graduate|trainee|apprentice|early career|early-career|"
    r"campus|entry[- ]level|associate|rotational)\b",
    re.IGNORECASE,
)
_SENIOR = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|vp|architect|"
    r"\bmts\b|distinguished|head|fellow|expert|experienced|iii|iv|\bv\b)\b",
    re.IGNORECASE,
)
_INTERN = re.compile(r"\b(intern|internship|student|co-?op|apprentice|trainee)\b", re.I)


def _posted_days(text: str | None) -> int | None:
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


async def _scrape_endpoint(
    client: httpx.AsyncClient,
    endpoint: WorkdayEndpoint,
    cfg: Config,
    searches: Iterable[str],
) -> list[Posting]:
    tenant = endpoint.host.split(".")[0]
    base = f"https://{endpoint.host}/wday/cxs/{tenant}/{endpoint.site}/jobs"
    seen: set[str] = set()
    out: list[Posting] = []
    max_offsets = int(cfg.extra.get("workday_offsets", 3))
    page_size = int(cfg.extra.get("workday_page_size", 20))

    for term in searches:
        for page in range(max_offsets):
            offset = page * page_size
            try:
                response = await client.post(
                    base,
                    json={"limit": page_size, "offset": offset, "searchText": term, "appliedFacets": {}},
                    headers={"Accept": "application/json"},
                )
                if response.status_code != 200:
                    break
                jobs = response.json().get("jobPostings", [])
            except Exception:  # noqa: BLE001
                break
            if not jobs:
                break

            for job in jobs:
                title = (job.get("title") or "").strip()
                path = job.get("externalPath") or ""
                loc = job.get("locationsText") or ""
                if not title or not path or path in seen:
                    continue
                if not _EARLY.search(title) or _SENIOR.search(title):
                    continue
                seen.add(path)
                days = _posted_days(job.get("postedOn"))
                posted = (
                    datetime.now(timezone.utc) - timedelta(days=days)
                    if days is not None
                    else None
                )
                out.append(Posting(
                    source=f"workday:{endpoint.label}",
                    external_id=(job.get("bulletFields") or [path])[0],
                    title=title,
                    company=endpoint.label.replace("-", " ").title(),
                    apply_url=f"https://{endpoint.host}/en-US/{endpoint.site}{path}",
                    posted_date=posted,
                    location_raw=loc,
                    region_raw=loc,
                    job_type_raw="internship" if _INTERN.search(title) else "",
                    seniority_raw="Internship" if _INTERN.search(title) else "Entry level",
                    description_text=f"Early-career role at {endpoint.label.replace('-', ' ').title()}.",
                ))
            await asyncio.sleep(float(cfg.extra.get("workday_delay_seconds", 0.12)))
    return out


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    endpoints = cfg.extra.get("workday_endpoints", ())
    searches = cfg.extra.get("workday_searches", SEARCHES)
    conc = int(cfg.extra.get("workday_concurrency", 4))
    sem = asyncio.Semaphore(conc)

    async def run(endpoint: WorkdayEndpoint) -> list[Posting]:
        async with sem:
            return await _scrape_endpoint(client, endpoint, cfg, searches)

    results = await asyncio.gather(*(run(endpoint) for endpoint in endpoints), return_exceptions=True)
    postings: list[Posting] = []
    for result in results:
        if isinstance(result, list):
            postings.extend(result)
    return postings

