"""Working Nomads — public JSON: https://www.workingnomads.com/api/exposed_jobs/

Remote-first board. Single JSON array of the latest exposed jobs; every role is
remote. `pub_date` is ISO8601 with timezone.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://www.workingnomads.com/api/exposed_jobs/"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    try:
        data = await fetch_json(client, API, max_retries=cfg.max_retries,
                                backoff=cfg.retry_backoff)
    except Exception as exc:  # noqa: BLE001
        log.warning("working_nomads: fetch failed: %s", exc)
        return postings
    if not isinstance(data, list):
        log.warning("working_nomads: unexpected payload type %s", type(data))
        return postings

    for item in data:
        try:
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            title = (item.get("title") or "").strip()
            if not title:
                continue
            tags = item.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in tags.split(",") if t.strip()]
            loc = (item.get("location") or "Remote").strip()
            postings.append(Posting(
                source="working_nomads",
                external_id=url or title,
                title=title,
                company=(item.get("company_name") or "").strip(),
                apply_url=url,
                posted_date=parse_date(item.get("pub_date")),
                location_raw=loc,
                region_raw=loc,
                remote_flag=True,
                tags=[str(t) for t in tags] + ["remote"],
                required_skills=", ".join(str(t) for t in tags),
                description_text=clean_html(item.get("description")),
            ))
        except Exception as exc:  # noqa: BLE001 — never let one record kill the batch
            log.warning("working_nomads: skipping bad record: %s", exc)
    log.info("working_nomads: %d postings", len(postings))
    return postings
