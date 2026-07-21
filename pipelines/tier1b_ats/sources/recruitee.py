"""Recruitee — public Offers API (no key).

  https://{slug}.recruitee.com/api/offers/
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://{slug}.recruitee.com/api/offers/"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "recruitee"):
        url = BASE.format(slug=slug)
        try:
            data = await fetch_json(client, url, max_retries=cfg.max_retries,
                                    backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("recruitee[%s] fetch failed: %s", slug, exc)
            continue
        if not isinstance(data, dict):
            continue
        for item in (data or {}).get("offers", []):
            try:
                loc = item.get("location") or ", ".join(
                    p for p in (item.get("city"), item.get("country")) if p)
                postings.append(Posting(
                    source="recruitee",
                    external_id=f"{slug}:{item.get('id')}",
                    title=(item.get("title") or "").strip(),
                    company=slug,
                    apply_url=(item.get("careers_url") or item.get("careers_apply_url") or "").strip(),
                    posted_date=parse_date(item.get("published_at") or item.get("created_at")),
                    location_raw=loc,
                    region_raw=loc,
                    remote_flag="remote" in str(loc).lower(),
                    tags=[item.get("department")] if item.get("department") else [],
                    job_type_raw=item.get("employment_type_code", "") or "",
                    description_text=clean_html(item.get("description")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("recruitee[%s]: skipping bad record: %s", slug, exc)
    log.info("recruitee: %d postings", len(postings))
    return postings
