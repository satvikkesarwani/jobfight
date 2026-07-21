"""Apna — India jobs (entry-level heavy). The listing page embeds job data in a
Next.js `__NEXT_DATA__` JSON blob. We parse it and recursively find job dicts
(those carrying both `title` and `created_on`).
"""
from __future__ import annotations

import json
import re
from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_text, parse_date
from .base import log

PAGES = ("https://apna.co/jobs",)
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _find_jobs(node, out: List[dict]) -> None:
    if isinstance(node, dict):
        if node.get("title") and (node.get("created_on") or node.get("public_url")):
            out.append(node)
        for v in node.values():
            _find_jobs(v, out)
    elif isinstance(node, list):
        for v in node:
            _find_jobs(v, out)


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    seen: set = set()
    for url in PAGES:
        try:
            html = await fetch_text(client, url, max_retries=cfg.max_retries,
                                    backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("apna: %s failed: %s", url, exc)
            continue
        m = _NEXT.search(html or "")
        if not m:
            log.warning("apna: no __NEXT_DATA__ at %s", url)
            continue
        try:
            blob = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            log.warning("apna: bad JSON at %s: %s", url, exc)
            continue
        jobs: List[dict] = []
        _find_jobs(blob, jobs)
        for job in jobs:
            try:
                jid = str(job.get("id") or "")
                apply_url = (job.get("public_url_v2") or job.get("public_url")
                             or job.get("deep_link") or job.get("external_job_url") or "").strip()
                if not apply_url or jid in seen:
                    continue
                seen.add(jid)
                title = (job.get("title") or "").strip()
                if not title:
                    continue
                org = job.get("organization") or {}
                loc = (job.get("location_name") or "").strip()
                emin, emax = job.get("min_experience"), job.get("max_experience")
                exp = ""
                if emin is not None or emax is not None:
                    exp = f"{emin or 0}-{emax or emin or 0} yrs"
                postings.append(Posting(
                    source="apna",
                    external_id=jid or apply_url,
                    title=title,
                    company=org.get("name", "") if isinstance(org, dict) else "",
                    apply_url=apply_url,
                    posted_date=parse_date(job.get("created_on")),
                    location_raw=loc,
                    region_raw=loc or "India",
                    remote_flag=bool(job.get("is_wfh")),
                    job_type_raw="internship" if job.get("is_part_time") and "intern" in title.lower() else "",
                    experience_required=exp,
                    description_text=clean_html(job.get("description")),
                    tags=["india"],
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("apna: skipping bad record: %s", exc)
    log.info("apna: %d postings", len(postings))
    return postings
