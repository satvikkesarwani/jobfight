"""Instahyre — public JSON: https://www.instahyre.com/api/v1/job_search/

India tech jobs. `job_type=2` = internships; we also sweep general early-career
listings. Paginated via `offset`. No posted date in the payload, so postings are
undated (kept only when cfg.include_undated, and dated-window tiers will drop them).
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json
from .base import log

API = "https://www.instahyre.com/api/v1/job_search/"
_PAGE = 35
# job_type: 2 = internship, 1 = full-time. Bias to internships + fresher FT.
_JOB_TYPES = (2, 1)


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    seen: set = set()
    for jt in _JOB_TYPES:
        for page in range(cfg.per_source_page_limit):
            params = {"limit": _PAGE, "offset": page * _PAGE, "job_type": jt}
            try:
                data = await fetch_json(client, API, params=params,
                                        max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("instahyre: job_type=%s page %d failed: %s", jt, page, exc)
                break
            objs = (data or {}).get("objects") if isinstance(data, dict) else None
            if not objs:
                break
            for item in objs:
                try:
                    if not isinstance(item, dict):
                        continue
                    url = (item.get("public_url") or "").strip()
                    jid = str(item.get("id") or url)
                    if not url or jid in seen:
                        continue
                    seen.add(jid)
                    title = (item.get("title") or "").strip()
                    if not title:
                        continue
                    emp = item.get("employer") or {}
                    loc = (item.get("locations") or "").strip()
                    kw = item.get("keywords") or []
                    if isinstance(kw, str):
                        kw = [k.strip() for k in kw.split(",") if k.strip()]
                    remote = any(k in loc.lower() for k in ("work from home", "wfh", "remote", "anywhere"))
                    postings.append(Posting(
                        source="instahyre",
                        external_id=jid,
                        title=title,
                        company=(emp.get("company_name") or "").strip() if isinstance(emp, dict) else "",
                        apply_url=url,
                        location_raw=loc,
                        region_raw=loc or "India",
                        remote_flag=remote,
                        job_type_raw="internship" if jt == 2 else "",
                        required_skills=", ".join(str(k) for k in kw),
                        tags=["india"] + [str(k) for k in kw],
                    ))
                except Exception as exc:  # noqa: BLE001
                    log.warning("instahyre: skipping bad record: %s", exc)
            if len(objs) < _PAGE:
                break
    log.info("instahyre: %d postings", len(postings))
    return postings
