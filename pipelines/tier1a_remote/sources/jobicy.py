"""Jobicy — public JSON: https://jobicy.com/api/v2/remote-jobs

Provides jobLevel (great fresher signal), jobGeo, salary, ISO pubDate.
count max is 50 per request.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://jobicy.com/api/v2/remote-jobs"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    try:
        data = await fetch_json(client, API, params={"count": 50},
                                max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
    except Exception as exc:  # noqa: BLE001
        log.warning("jobicy fetch failed: %s", exc)
        return postings
    if not isinstance(data, dict):
        return postings
    for item in (data or {}).get("jobs", []):
        try:
            industry = item.get("jobIndustry") or []
            jtypes = item.get("jobType") or []
            postings.append(Posting(
                source="jobicy",
                external_id=str(item.get("id") or item.get("jobSlug") or ""),
                title=(item.get("jobTitle") or "").strip(),
                company=(item.get("companyName") or "").strip(),
                apply_url=(item.get("url") or "").strip(),
                posted_date=parse_date(item.get("pubDate")),
                location_raw=(item.get("jobGeo") or "").strip(),
                region_raw=(item.get("jobGeo") or "").strip(),
                remote_flag=True,
                tags=[str(t) for t in industry],
                job_type_raw=", ".join(str(t) for t in jtypes),
                seniority_raw=(item.get("jobLevel") or "").strip(),
                salary_min=item.get("annualSalaryMin") or None,
                salary_max=item.get("annualSalaryMax") or None,
                salary_currency=(item.get("salaryCurrency") or "").strip(),
                description_text=clean_html(item.get("jobExcerpt") or item.get("jobDescription")),
            ))
        except Exception as exc:  # noqa: BLE001
            log.warning("jobicy: skipping bad record: %s", exc)
    log.info("jobicy: %d postings", len(postings))
    return postings
