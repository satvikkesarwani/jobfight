"""The Muse — public jobs API (no key required; optional key raises rate limits).

  https://www.themuse.com/api/public/jobs?page=N&level=Entry%20Level
Level filter makes this an excellent fresher/entry-level source. Always
available (no credentials), so it keeps Tier 1C testable out of the box.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import env, log

API = "https://www.themuse.com/api/public/jobs"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    api_key = env("THEMUSE_API_KEY")
    levels = cfg.extra.get("themuse_levels", ["Entry Level", "Internship"])
    for page in range(cfg.per_source_page_limit):
        params = {"page": page, "level": levels}
        if api_key:
            params["api_key"] = api_key
        try:
            data = await fetch_json(client, API, params=params,
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("themuse page %d fetch failed: %s", page, exc)
            break
        if not isinstance(data, dict):
            break
        results = (data or {}).get("results", [])
        if not results:
            break
        for item in results:
            try:
                locs = [(l.get("name") or "") for l in (item.get("locations") or [])]
                levels_j = [(l.get("name") or "") for l in (item.get("levels") or [])]
                cats = [(c.get("name") or "") for c in (item.get("categories") or [])]
                company = (item.get("company") or {}).get("name") or ""
                landing = (item.get("refs") or {}).get("landing_page") or ""
                postings.append(Posting(
                    source="themuse",
                    external_id=str(item.get("id") or ""),
                    title=(item.get("name") or "").strip(),
                    company=company.strip(),
                    apply_url=landing.strip(),
                    posted_date=parse_date(item.get("publication_date")),
                    location_raw=", ".join(l for l in locs if l),
                    region_raw=", ".join(l for l in locs if l),
                    remote_flag=any("remote" in l.lower() for l in locs),
                    tags=[c for c in cats if c],
                    seniority_raw=", ".join(l for l in levels_j if l),
                    description_text=clean_html(item.get("contents")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("themuse: skipping bad record: %s", exc)
    log.info("themuse: %d postings", len(postings))
    return postings
