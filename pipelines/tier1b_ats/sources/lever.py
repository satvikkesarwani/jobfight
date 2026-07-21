"""Lever — public postings API (no key).

  https://api.lever.co/v0/postings/{slug}?mode=json
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://api.lever.co/v0/postings/{slug}"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "lever"):
        url = BASE.format(slug=slug)
        try:
            data = await fetch_json(client, url, params={"mode": "json"},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("lever[%s] fetch failed: %s", slug, exc)
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            try:
                cats = item.get("categories") or {}
                loc = cats.get("location", "") or ""
                commitment = cats.get("commitment", "") or ""
                team = cats.get("team", "") or ""
                dept = cats.get("department", "") or ""
                postings.append(Posting(
                    source="lever",
                    external_id=f"{slug}:{item.get('id')}",
                    title=(item.get("text") or "").strip(),
                    company=slug,
                    apply_url=(item.get("hostedUrl") or item.get("applyUrl") or "").strip(),
                    posted_date=parse_date(item.get("createdAt")),
                    location_raw=loc,
                    region_raw=loc,
                    remote_flag="remote" in f"{loc} {item.get('workplaceType','')}".lower(),
                    tags=[t for t in (team, dept) if t],
                    job_type_raw=commitment,
                    description_text=clean_html(item.get("descriptionPlain")
                                                or item.get("description")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("lever[%s]: skipping bad record: %s", slug, exc)
    log.info("lever: %d postings", len(postings))
    return postings
