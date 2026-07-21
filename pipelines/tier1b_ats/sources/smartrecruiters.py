"""SmartRecruiters — public Posting API (no key).

  https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset=N
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import fetch_json, parse_date
from .base import log, slugs_for

BASE = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"
PAGE = 100


def _location(loc: dict) -> str:
    if not isinstance(loc, dict):
        return ""
    parts = [loc.get("city"), loc.get("region"), loc.get("country")]
    text = ", ".join(p for p in parts if p)
    if loc.get("remote"):
        text = (text + ", Remote").lstrip(", ")
    return text


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "smartrecruiters"):
        for page in range(cfg.per_source_page_limit):
            url = BASE.format(slug=slug)
            try:
                data = await fetch_json(client, url,
                                        params={"limit": PAGE, "offset": page * PAGE},
                                        max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("smartrecruiters[%s] fetch failed: %s", slug, exc)
                break
            if not isinstance(data, dict):
                break
            content = (data or {}).get("content", [])
            if not content:
                break
            for item in content:
                try:
                    loc = item.get("location") or {}
                    exp = (item.get("experienceLevel") or {}).get("label", "")
                    emp = (item.get("typeOfEmployment") or {}).get("label", "")
                    func = (item.get("function") or {}).get("label", "")
                    jid = item.get("id")
                    postings.append(Posting(
                        source="smartrecruiters",
                        external_id=f"{slug}:{jid}",
                        title=(item.get("name") or "").strip(),
                        company=slug,
                        apply_url=f"https://jobs.smartrecruiters.com/{slug}/{jid}",
                        posted_date=parse_date(item.get("releasedDate")),
                        location_raw=_location(loc),
                        region_raw=_location(loc),
                        remote_flag=bool(loc.get("remote")),
                        tags=[func] if func else [],
                        job_type_raw=emp,
                        seniority_raw=exp,
                    ))
                except Exception as exc:  # noqa: BLE001
                    log.warning("smartrecruiters[%s]: skipping bad record: %s", slug, exc)
    log.info("smartrecruiters: %d postings", len(postings))
    return postings
