"""Adzuna — official aggregator API with India + global coverage.

  https://api.adzuna.com/v1/api/jobs/{country}/search/{page}
Requires a FREE app id + key via env: ADZUNA_APP_ID, ADZUNA_APP_KEY.
Skipped (logged) if missing. This is the main India-eligible source in Tier 1C.
Countries + query come from cfg.extra (default: India). Docs: https://developer.adzuna.com/
"""
from __future__ import annotations

from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import env, log

BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    app_id = env("ADZUNA_APP_ID")
    app_key = env("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        log.warning("adzuna: skipped (set ADZUNA_APP_ID and ADZUNA_APP_KEY to enable)")
        return []

    countries = cfg.extra.get("adzuna_countries", ["in"])
    what = cfg.extra.get("adzuna_query", "graduate")
    max_days_old = max((cfg.end_date - cfg.start_date).days, 1) if cfg.start_date and cfg.end_date else 30

    postings: List[Posting] = []
    for country in countries:
        for page in range(1, cfg.per_source_page_limit + 1):
            url = BASE.format(country=country, page=page)
            params = {
                "app_id": app_id, "app_key": app_key,
                "results_per_page": 50, "what": what,
                "max_days_old": max_days_old, "content-type": "application/json",
            }
            try:
                data = await fetch_json(client, url, params=params,
                                        max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("adzuna[%s] page %d fetch failed: %s", country, page, exc)
                break
            if not isinstance(data, dict):
                break
            results = (data or {}).get("results", [])
            if not results:
                break
            for it in results:
                try:
                    loc = (it.get("location") or {}).get("display_name", "")
                    company = (it.get("company") or {}).get("display_name", "")
                    cat = (it.get("category") or {}).get("label", "")
                    postings.append(Posting(
                        source="adzuna",
                        external_id=f"{country}:{it.get('id')}",
                        title=(it.get("title") or "").strip(),
                        company=company.strip(),
                        apply_url=(it.get("redirect_url") or "").strip(),
                        posted_date=parse_date(it.get("created")),
                        location_raw=loc,
                        region_raw=f"{loc} ({country.upper()})",
                        remote_flag="remote" in f"{it.get('title','')} {loc}".lower(),
                        tags=[cat] if cat else [],
                        job_type_raw=it.get("contract_time", "") or it.get("contract_type", "") or "",
                        salary_min=it.get("salary_min") or None,
                        salary_max=it.get("salary_max") or None,
                        salary_currency="₹" if country == "in" else "",
                        description_text=clean_html(it.get("description")),
                    ))
                except Exception as exc:  # noqa: BLE001
                    log.warning("adzuna[%s]: skipping bad record: %s", country, exc)
    log.info("adzuna: %d postings", len(postings))
    return postings
