"""Ashby — public job-board API (no key).

  https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "ashby"):
        url = BASE.format(slug=slug)
        try:
            data = await fetch_json(client, url, params={"includeCompensation": "true"},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("ashby[%s] fetch failed: %s", slug, exc)
            continue
        if not isinstance(data, dict):
            continue
        for item in (data or {}).get("jobs", []):
            try:
                loc = item.get("location", "") or ""
                comp = item.get("compensationTierSummary", "") or ""
                postings.append(Posting(
                    source="ashby",
                    external_id=f"{slug}:{item.get('id')}",
                    title=(item.get("title") or "").strip(),
                    company=slug,
                    apply_url=(item.get("applyUrl") or item.get("jobUrl") or "").strip(),
                    posted_date=parse_date(item.get("publishedAt")),
                    location_raw=loc,
                    region_raw=loc,
                    remote_flag=bool(item.get("isRemote")),
                    tags=[t for t in (item.get("department"), item.get("team")) if t],
                    job_type_raw=item.get("employmentType", "") or "",
                    salary_raw=comp,
                    description_text=clean_html(item.get("descriptionPlain")
                                                or item.get("descriptionHtml")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("ashby[%s]: skipping bad record: %s", slug, exc)
    log.info("ashby: %d postings", len(postings))
    return postings
