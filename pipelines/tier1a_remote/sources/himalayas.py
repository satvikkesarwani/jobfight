"""Himalayas — public JSON: https://himalayas.app/jobs/api

Paginated with limit/offset (max 20 per request since Mar 2025).
Provides seniority[], locationRestrictions[], pubDate epoch, and expiryDate.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://himalayas.app/jobs/api"
PAGE = 20


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for page in range(cfg.per_source_page_limit):
        offset = page * PAGE
        try:
            data = await fetch_json(client, API, params={"limit": PAGE, "offset": offset},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("himalayas page %d failed: %s", page, exc)
            break
        if not isinstance(data, dict):
            break
        jobs = (data or {}).get("jobs", [])
        if not jobs:
            break
        for item in jobs:
            try:
                seniority = item.get("seniority") or []
                loc = item.get("locationRestrictions") or []
                cats = item.get("categories") or []
                slug = item.get("slug") or ""
                apply_url = (item.get("applicationLink") or item.get("url")
                             or (f"https://himalayas.app/jobs/{slug}" if slug else "")).strip()
                postings.append(Posting(
                    source="himalayas",
                    external_id=str(item.get("guid") or item.get("id") or slug or ""),
                    title=(item.get("title") or "").strip(),
                    company=(item.get("companyName") or "").strip(),
                    apply_url=apply_url,
                    posted_date=parse_date(item.get("pubDate")),
                    location_raw=", ".join(str(x) for x in loc),
                    region_raw=", ".join(str(x) for x in loc),
                    remote_flag=True,
                    tags=[str(t) for t in cats],
                    seniority_raw=", ".join(str(s) for s in seniority),
                    job_type_raw=(item.get("employmentType") or "").strip(),
                    salary_min=item.get("minSalary") or None,
                    salary_max=item.get("maxSalary") or None,
                    description_text=clean_html(item.get("excerpt") or item.get("description")),
                    deadline=parse_date(item.get("expiryDate")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("himalayas: skipping bad record: %s", exc)
    log.info("himalayas: %d postings", len(postings))
    return postings
