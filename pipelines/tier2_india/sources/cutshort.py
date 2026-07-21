"""Cutshort — India startup jobs. The internship listing page embeds job data in
a Next.js `__NEXT_DATA__` JSON blob (no public REST API). We parse that blob and
find the `jobs` array.

There is no reliable posted-date (the `_id` timestamp resolves to old/recycled
values), so these are treated as UNDATED, evergreen open internships — kept when
cfg.include_undated. That's correct for a live "currently hiring" internship board.
"""
from __future__ import annotations

import json
import re
from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_text
from .base import log

PAGES = ("https://cutshort.io/jobs/internship-jobs",
         "https://cutshort.io/jobs/fresher-jobs")
_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _find_jobs(node) -> List[dict]:
    """Recursively locate the first non-empty `jobs` list in the blob."""
    out: List[dict] = []
    if isinstance(node, dict):
        j = node.get("jobs")
        if isinstance(j, list) and j and isinstance(j[0], dict):
            out.extend(j)
        for v in node.values():
            out.extend(_find_jobs(v))
    elif isinstance(node, list):
        for v in node:
            out.extend(_find_jobs(v))
    return out


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    seen: set = set()
    for url in PAGES:
        try:
            html = await fetch_text(client, url, max_retries=cfg.max_retries,
                                    backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("cutshort: %s failed: %s", url, exc)
            continue
        m = _NEXT.search(html or "")
        if not m:
            log.warning("cutshort: no __NEXT_DATA__ at %s", url)
            continue
        try:
            blob = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            log.warning("cutshort: bad JSON at %s: %s", url, exc)
            continue
        intern = url.endswith("internship-jobs")
        for job in _find_jobs(blob):
            try:
                jid = str(job.get("_id") or "")
                apply_url = (job.get("publicUrl") or "").strip()
                if not apply_url or jid in seen:
                    continue
                seen.add(jid)
                title = (job.get("headline") or "").strip()
                if not title:
                    continue
                comp = job.get("companyDetails") or {}
                loc = (job.get("locationsText") or "").strip()
                skills = job.get("allSkills") or []
                if isinstance(skills, str):
                    skills = [s.strip() for s in skills.split(",") if s.strip()]
                remote = "remote" in loc.lower() or bool(job.get("remoteType"))
                postings.append(Posting(
                    source="cutshort",
                    external_id=jid or apply_url,
                    title=title,
                    company=comp.get("name", "") if isinstance(comp, dict) else "",
                    apply_url=apply_url,
                    posted_date=None,   # evergreen board; kept via include_undated
                    location_raw=loc,
                    region_raw=loc or "India",
                    remote_flag=remote,
                    job_type_raw="internship" if intern else "",
                    experience_required=(job.get("expRange") or {}).get("text", "") if isinstance(job.get("expRange"), dict) else "",
                    required_skills=", ".join(str(s) for s in skills),
                    salary_raw=(job.get("salaryRangeText") or "").strip(),
                    tags=["india"] + [str(s) for s in skills],
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("cutshort: skipping bad record: %s", exc)
    log.info("cutshort: %d postings", len(postings))
    return postings
