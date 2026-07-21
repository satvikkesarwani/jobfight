"""Arbeitnow — public JSON: https://www.arbeitnow.com/api/job-board-api

Europe + remote focus. Page-based pagination; created_at is epoch seconds.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://www.arbeitnow.com/api/job-board-api"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for page in range(1, cfg.per_source_page_limit + 1):
        try:
            data = await fetch_json(client, API, params={"page": page},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("arbeitnow page %d failed: %s", page, exc)
            break
        if not isinstance(data, dict):
            break
        rows = (data or {}).get("data", [])
        if not rows:
            break
        for item in rows:
            try:
                jtypes = item.get("job_types") or []
                postings.append(Posting(
                    source="arbeitnow",
                    external_id=str(item.get("slug") or ""),
                    title=(item.get("title") or "").strip(),
                    company=(item.get("company_name") or "").strip(),
                    apply_url=(item.get("url") or "").strip(),
                    posted_date=parse_date(item.get("created_at")),
                    location_raw=(item.get("location") or "").strip(),
                    region_raw=(item.get("location") or "").strip(),
                    remote_flag=bool(item.get("remote")),
                    tags=[str(t) for t in (item.get("tags") or [])],
                    job_type_raw=", ".join(str(t) for t in jtypes),
                    description_text=clean_html(item.get("description")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("arbeitnow: skipping bad record: %s", exc)
    log.info("arbeitnow: %d postings", len(postings))
    return postings
