"""Workable — public careers widget API (no key).

  https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://apply.workable.com/api/v1/widget/accounts/{slug}"


def _location(loc: dict) -> str:
    if not isinstance(loc, dict):
        return ""
    parts = [loc.get("city"), loc.get("region"), loc.get("country")]
    return ", ".join(p for p in parts if p)


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "workable"):
        url = BASE.format(slug=slug)
        try:
            data = await fetch_json(client, url, params={"details": "true"},
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("workable[%s] fetch failed: %s", slug, exc)
            continue
        if not isinstance(data, dict):
            continue
        for item in (data or {}).get("jobs", []):
            try:
                loc = item.get("location") or {}
                shortcode = item.get("shortcode") or item.get("code") or ""
                apply_url = (item.get("application_url") or item.get("url")
                             or (f"https://apply.workable.com/{slug}/j/{shortcode}"
                                 if shortcode else "")).strip()
                postings.append(Posting(
                    source="workable",
                    external_id=f"{slug}:{shortcode}",
                    title=(item.get("title") or "").strip(),
                    company=slug,
                    apply_url=apply_url,
                    posted_date=parse_date(item.get("created_at") or item.get("published_on")),
                    location_raw=_location(loc),
                    region_raw=_location(loc),
                    remote_flag=bool(loc.get("telecommuting")) if isinstance(loc, dict) else False,
                    tags=[item.get("department")] if item.get("department") else [],
                    job_type_raw=item.get("employment_type", "") or "",
                    description_text=clean_html(item.get("description")),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("workable[%s]: skipping bad record: %s", slug, exc)
    log.info("workable: %d postings", len(postings))
    return postings
