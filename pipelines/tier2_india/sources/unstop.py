"""Unstop (ex Dare2Compete) — Indian jobs/internships/competitions platform.

Public JSON API (verified 2026-07, no key needed):
  https://unstop.com/api/public/opportunity/search-result
      ?opportunity=jobs|internships&page=N&per_page=50&oppstatus=open

Rich fields: organisation, locations, regnRequirements (start/end registration
-> posted date + DEADLINE), jobDetail (salary min/max, currency), filters
(eligibility, incl. graduation years), required_skills.
"""
from __future__ import annotations

from typing import Any, List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

API = "https://unstop.com/api/public/opportunity/search-result"
PAGE_SIZE = 50

_CURRENCY_MAP = {"fa-rupee": "₹", "fa-dollar": "$", "fa-euro": "€", "fa-pound": "£",
                 "inr": "₹", "usd": "$", "eur": "€", "gbp": "£"}


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    import re as _re
    s = _re.sub(r"[,\s]", "", str(v))
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _names(seq: Any) -> List[str]:
    """Extract 'name'-ish strings from a list of dicts/strings, defensively."""
    out: List[str] = []
    if not isinstance(seq, list):
        return out
    for x in seq:
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for key in ("name", "title", "label", "value"):
                if x.get(key):
                    out.append(str(x[key]))
                    break
    return out


def _parse_item(item: dict, opportunity: str) -> Posting:
    org = item.get("organisation") or {}
    regn = item.get("regnRequirements") or {}
    jd = item.get("jobDetail") or {}

    locations = item.get("locations") or []
    loc_parts: List[str] = []
    for l in locations:
        if isinstance(l, dict):
            city = l.get("city") or ""
            state = l.get("state") or ""
            if city:
                loc_parts.append(f"{city}, {state}".rstrip(", ") if state else city)
    if not loc_parts and isinstance(jd.get("locations"), list):
        loc_parts = [str(x) for x in jd["locations"]]
    region = (item.get("region") or "").lower()
    location = "; ".join(dict.fromkeys(loc_parts)) or ("Online / Remote" if region == "online" else "India")

    cur = _CURRENCY_MAP.get(str(jd.get("currency") or "").lower(), "")
    disp_cur = cur or "₹"
    smin = _num(jd.get("min_salary"))
    smax = _num(jd.get("max_salary"))
    salary_raw = ""
    if smin is not None or smax is not None:
        lo = f"{int(smin):,}" if smin is not None else ""
        hi = f"{int(smax):,}" if smax is not None else ""
        salary_raw = (f"{disp_cur}{lo}–{disp_cur}{hi}/yr" if lo and hi
                      else f"{disp_cur}{lo or hi}/yr")

    filters = _names(item.get("filters"))
    skills = _names(item.get("required_skills"))
    eligibility = " ".join(filters)

    public_url = (item.get("public_url") or "").lstrip("/")
    seo_url = (item.get("seo_url") or "").lstrip("/")

    return Posting(
        source="unstop",
        external_id=str(item.get("id") or ""),
        title=(item.get("title") or "").strip(),
        company=(org.get("name") or "").strip(),
        apply_url=f"https://unstop.com/{public_url or seo_url}",
        posted_date=parse_date(regn.get("start_regn_dt") or item.get("approved_date")
                               or item.get("updated_at")),
        location_raw=location,
        region_raw="India" if region != "online" else "India (online)",
        remote_flag=region == "online",
        tags=(skills or []) + [t for t in filters[:5]],
        job_type_raw="internship" if opportunity == "internships" else (jd.get("type") or "jobs"),
        salary_raw=salary_raw,
        salary_min=smin,
        salary_max=smax,
        salary_currency=cur,
        description_text=clean_html(str(item.get("details") or "")) [:2000]
                         + (f" | Eligibility: {eligibility}" if eligibility else ""),
        deadline=parse_date(regn.get("end_regn_dt") or item.get("end_date")),
        fresher_site=(opportunity == "internships"),
    )


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    opportunities = cfg.extra.get("unstop_opportunities", ("internships", "jobs"))
    for opportunity in opportunities:
        for page in range(1, cfg.per_source_page_limit + 1):
            params = {"opportunity": opportunity, "page": page,
                      "per_page": PAGE_SIZE, "oppstatus": "open"}
            try:
                data = await fetch_json(client, API, params=params,
                                        max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("unstop %s page %d failed: %s", opportunity, page, exc)
                break
            if not isinstance(data, dict):
                break
            items = ((data or {}).get("data") or {}).get("data") or []
            if not items:
                break
            for item in items:
                try:
                    postings.append(_parse_item(item, opportunity))
                except Exception as exc:  # noqa: BLE001
                    log.warning("unstop: skipping bad record: %s", exc)
    log.info("unstop: %d postings", len(postings))
    return postings
