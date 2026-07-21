"""RemoteOK — public JSON: https://remoteok.com/api

Returns a JSON array; the first element is a legal/metadata notice (skip it).
Each job carries an epoch timestamp, so date filtering is exact.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://remoteok.com/api"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    try:
        data = await fetch_json(client, API, max_retries=cfg.max_retries,
                                backoff=cfg.retry_backoff)
    except Exception as exc:  # noqa: BLE001
        log.warning("remoteok fetch failed: %s", exc)
        return postings
    if not isinstance(data, list):
        return postings
    for item in data:
        if not isinstance(item, dict) or "position" not in item:
            continue  # skips the leading legal/metadata object
        try:
            posted = parse_date(item.get("date") or item.get("epoch"))
            tags = item.get("tags") or []
            postings.append(Posting(
                source="remoteok",
                external_id=str(item.get("id") or item.get("slug") or ""),
                title=(item.get("position") or "").strip(),
                company=(item.get("company") or "").strip(),
                apply_url=(item.get("apply_url") or item.get("url") or "").strip(),
                posted_date=posted,
                location_raw=(item.get("location") or "").strip(),
                region_raw=(item.get("location") or "").strip(),
                remote_flag=True,
                tags=[str(t) for t in tags],
                salary_min=item.get("salary_min") or None,
                salary_max=item.get("salary_max") or None,
                description_text=clean_html(item.get("description")),
            ))
        except Exception as exc:  # noqa: BLE001
            log.warning("remoteok: skipping bad record: %s", exc)
    log.info("remoteok: %d postings", len(postings))
    return postings
