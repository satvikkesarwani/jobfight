"""USAJOBS — official US federal government jobs API.

  https://data.usajobs.gov/api/search
Requires a FREE api key + registered email, passed via env:
    USAJOBS_API_KEY, USAJOBS_EMAIL
If either is missing the source is skipped (logged), so the pipeline still runs.
Docs: https://developer.usajobs.gov/
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import env, log

API = "https://data.usajobs.gov/api/search"


def _first(lst, default=""):
    return lst[0] if isinstance(lst, list) and lst else default


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    api_key = env("USAJOBS_API_KEY")
    email = env("USAJOBS_EMAIL")
    if not api_key or not email:
        log.warning("usajobs: skipped (set USAJOBS_API_KEY and USAJOBS_EMAIL to enable)")
        return []

    headers = {"Host": "data.usajobs.gov", "User-Agent": email,
               "Authorization-Key": api_key}
    postings: List[Posting] = []
    for page in range(1, cfg.per_source_page_limit + 1):
        params = {"ResultsPerPage": 100, "Page": page}
        keyword = cfg.extra.get("usajobs_keyword")
        if keyword:
            params["Keyword"] = keyword
        try:
            data = await fetch_json(client, API, params=params, headers=headers,
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("usajobs page %d fetch failed: %s", page, exc)
            break
        if not isinstance(data, dict):
            break
        items = (((data or {}).get("SearchResult") or {}).get("SearchResultItems") or [])
        if not items:
            break
        for it in items:
            try:
                d = it.get("MatchedObjectDescriptor") or {}
                remun = _first(d.get("PositionRemuneration") or [], {})
                salary = ""
                if isinstance(remun, dict) and remun.get("MinimumRange"):
                    salary = (f"${remun.get('MinimumRange')}-${remun.get('MaximumRange')} "
                              f"{remun.get('RateIntervalCode', '')}").strip()
                grades = d.get("JobGrade") or []
                grade_codes = [g.get("Code", "") for g in grades if isinstance(g, dict)]
                postings.append(Posting(
                    source="usajobs",
                    external_id=str(d.get("PositionID") or it.get("MatchedObjectId") or ""),
                    title=(d.get("PositionTitle") or "").strip(),
                    company=(d.get("OrganizationName") or "").strip(),
                    apply_url=(_first(d.get("ApplyURI") or []) or d.get("PositionURI") or "").strip(),
                    posted_date=parse_date(d.get("PublicationStartDate")),
                    location_raw=(d.get("PositionLocationDisplay") or "").strip(),
                    region_raw="United States",
                    remote_flag="remote" in (d.get("PositionTitle") or "").lower(),
                    tags=[c for c in grade_codes if c],
                    job_type_raw=_first([t.get("Name", "") for t in (d.get("PositionSchedule") or [])
                                         if isinstance(t, dict)]),
                    salary_raw=salary,
                    description_text=clean_html(d.get("QualificationSummary")),
                    deadline=parse_date(d.get("ApplicationCloseDate")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("usajobs: skipping bad record: %s", exc)
    log.info("usajobs: %d postings", len(postings))
    return postings
