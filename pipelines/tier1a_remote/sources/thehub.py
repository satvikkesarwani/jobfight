"""The Hub — public JSON: https://thehub.io/api/jobs

Nordic/European startup jobs. Paginated: {docs, total, page, pages}. `?search=`
filters by keyword. We sweep general + intern/graduate keywords so the fresher
filter downstream has plenty to work with.
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://thehub.io/api/jobs"
_SEARCHES = ("intern", "graduate", "junior", "")


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    seen: set = set()
    for search in _SEARCHES:
        for page in range(1, cfg.per_source_page_limit + 1):
            params = {"page": page}
            if search:
                params["search"] = search
            try:
                data = await fetch_json(client, API, params=params,
                                        max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("thehub: search=%s page %d failed: %s", search, page, exc)
                break
            docs = (data or {}).get("docs") if isinstance(data, dict) else None
            if not docs:
                break
            for item in docs:
                try:
                    if not isinstance(item, dict):
                        continue
                    jid = str(item.get("id") or item.get("key") or "")
                    if jid in seen:
                        continue
                    seen.add(jid)
                    title = (item.get("title") or "").strip()
                    url = (item.get("absoluteJobUrl") or "").strip()
                    if not title or not url:
                        continue
                    comp = item.get("company") or {}
                    comp_name = comp.get("name", "") if isinstance(comp, dict) else ""
                    locobj = item.get("location") or {}
                    loc = locobj.get("address", "") if isinstance(locobj, dict) else str(locobj)
                    jptypes = item.get("jobPositionTypes") or []
                    postings.append(Posting(
                        source="thehub",
                        external_id=jid or url,
                        title=title,
                        company=comp_name,
                        apply_url=url,
                        posted_date=parse_date(item.get("publishedAt") or item.get("createdAt")),
                        location_raw=loc or ("Remote" if item.get("isRemote") else ""),
                        region_raw=loc,
                        remote_flag=bool(item.get("isRemote")),
                        job_type_raw=", ".join(str(t) for t in jptypes),
                        deadline=parse_date(item.get("expirationDate")),
                        tags=[str(t) for t in (item.get("jobRoles") or [])],
                        description_text=clean_html(item.get("description")),
                    ))
                except Exception as exc:  # noqa: BLE001
                    log.warning("thehub: skipping bad record: %s", exc)
            if len(docs) < 10:  # last page
                break
    log.info("thehub: %d postings", len(postings))
    return postings
