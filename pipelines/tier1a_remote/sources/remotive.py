"""Remotive — public JSON: https://remotive.com/api/remote-jobs

Single call returns the full board; ISO publication_date on every job.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://remotive.com/api/remote-jobs"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    try:
        data = await fetch_json(client, API, max_retries=cfg.max_retries,
                                backoff=cfg.retry_backoff)
    except Exception as exc:  # noqa: BLE001
        log.warning("remotive fetch failed: %s", exc)
        return postings
    if not isinstance(data, dict):
        return postings
    for item in (data or {}).get("jobs", []):
        try:
            postings.append(Posting(
                source="remotive",
                external_id=str(item.get("id") or ""),
                title=(item.get("title") or "").strip(),
                company=(item.get("company_name") or "").strip(),
                apply_url=(item.get("url") or "").strip(),
                posted_date=parse_date(item.get("publication_date")),
                location_raw=(item.get("candidate_required_location") or "").strip(),
                region_raw=(item.get("candidate_required_location") or "").strip(),
                remote_flag=True,
                tags=[str(t) for t in (item.get("tags") or [])],
                job_type_raw=(item.get("job_type") or "").strip(),
                salary_raw=(item.get("salary") or "").strip(),
                description_text=clean_html(item.get("description")),
            ))
        except Exception as exc:  # noqa: BLE001
            log.warning("remotive: skipping bad record: %s", exc)
    log.info("remotive: %d postings", len(postings))
    return postings
