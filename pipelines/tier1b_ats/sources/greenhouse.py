"""Greenhouse — public board API (no key).

  https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "greenhouse"):
        url = BASE.format(slug=slug)
        try:
            data = await fetch_json(client, url, params={"content": "true"},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001 — bad/renamed slug: skip
            log.warning("greenhouse[%s] fetch failed: %s", slug, exc)
            continue
        if not isinstance(data, dict):
            continue
        for item in (data or {}).get("jobs", []):
            try:
                loc = ((item.get("location") or {}).get("name") or "")
                depts = [d.get("name", "") for d in (item.get("departments") or [])]
                postings.append(Posting(
                    source="greenhouse",
                    external_id=f"{slug}:{item.get('id')}",
                    title=(item.get("title") or "").strip(),
                    company=slug,
                    apply_url=(item.get("absolute_url") or "").strip(),
                    posted_date=parse_date(item.get("first_published") or item.get("updated_at")),
                    location_raw=loc,
                    region_raw=loc,
                    remote_flag="remote" in loc.lower(),
                    tags=[d for d in depts if d],
                    description_text=clean_html(item.get("content")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("greenhouse[%s]: skipping bad record: %s", slug, exc)
    log.info("greenhouse: %d postings", len(postings))
    return postings
