"""Bulk company ATS auto-probe.

For each company slug we try the public ATS endpoints in turn and parse whichever
one responds. This turns "scrape 1000 company career pages" into "hit the 7 ATS
JSON/XML endpoints those career pages actually run on" — robust, no HTML scraping.

Every prober returns [] on any miss/error (404, wrong ATS, transient) so one bad
company never affects the rest. Retries are capped at 1 for speed across many
companies (a 404 isn't retried at all thanks to the shared retry policy).
"""
from __future__ import annotations

import asyncio
import logging
from typing import List

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, fetch_text, parse_date

log = logging.getLogger("pipelines")
_R = 1  # max_retries per probe request (keep probing fast)


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except (ValueError, TypeError):
        return None


# --------------------------- per-ATS probers --------------------------- #
async def gh(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
                            params={"content": "true"}, max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, dict):
        return []
    out = []
    for it in data.get("jobs", []) or []:
        try:
            loc = ((it.get("location") or {}).get("name") or "")
            out.append(Posting(source="ats:greenhouse", external_id=f"gh:{slug}:{it.get('id')}",
                title=(it.get("title") or "").strip(), company=slug,
                apply_url=(it.get("absolute_url") or "").strip(),
                # first_published ONLY (not updated_at) so a re-edited old job
                # can't masquerade as fresh; undated ones are dropped downstream.
                posted_date=parse_date(it.get("first_published")),
                location_raw=loc, region_raw=loc, remote_flag="remote" in loc.lower(),
                tags=[d.get("name", "") for d in (it.get("departments") or [])],
                description_text=clean_html(it.get("content"))))
        except Exception:  # noqa: BLE001
            continue
    return out


async def lever(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://api.lever.co/v0/postings/{slug}",
                            params={"mode": "json"}, max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, list):
        return []
    out = []
    for it in data:
        try:
            cats = it.get("categories") or {}
            loc = cats.get("location", "") or ""
            out.append(Posting(source="ats:lever", external_id=f"lv:{slug}:{it.get('id')}",
                title=(it.get("text") or "").strip(), company=slug,
                apply_url=(it.get("hostedUrl") or it.get("applyUrl") or "").strip(),
                posted_date=parse_date(it.get("createdAt")), location_raw=loc, region_raw=loc,
                remote_flag="remote" in f"{loc} {it.get('workplaceType','')}".lower(),
                tags=[t for t in (cats.get("team"), cats.get("department")) if t],
                job_type_raw=cats.get("commitment", "") or "",
                description_text=clean_html(it.get("descriptionPlain") or it.get("description"))))
        except Exception:  # noqa: BLE001
            continue
    return out


async def ashby(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
                            params={"includeCompensation": "true"}, max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, dict):
        return []
    out = []
    for it in data.get("jobs", []) or []:
        try:
            loc = it.get("location", "") or ""
            out.append(Posting(source="ats:ashby", external_id=f"as:{slug}:{it.get('id')}",
                title=(it.get("title") or "").strip(), company=slug,
                apply_url=(it.get("applyUrl") or it.get("jobUrl") or "").strip(),
                posted_date=parse_date(it.get("publishedAt")), location_raw=loc, region_raw=loc,
                remote_flag=bool(it.get("isRemote")),
                tags=[t for t in (it.get("department"), it.get("team")) if t],
                job_type_raw=it.get("employmentType", "") or "",
                salary_raw=it.get("compensationTierSummary", "") or "",
                description_text=clean_html(it.get("descriptionPlain") or it.get("descriptionHtml"))))
        except Exception:  # noqa: BLE001
            continue
    return out


def _wk_loc(loc):
    if not isinstance(loc, dict):
        return ""
    return ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)


async def workable(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://apply.workable.com/api/v1/widget/accounts/{slug}",
                            params={"details": "true"}, max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, dict):
        return []
    out = []
    for it in data.get("jobs", []) or []:
        try:
            loc = it.get("location") or {}
            sc = it.get("shortcode") or it.get("code") or ""
            url = (it.get("application_url") or it.get("url")
                   or (f"https://apply.workable.com/{slug}/j/{sc}" if sc else "")).strip()
            out.append(Posting(source="ats:workable", external_id=f"wk:{slug}:{sc}",
                title=(it.get("title") or "").strip(), company=slug, apply_url=url,
                posted_date=parse_date(it.get("created_at") or it.get("published_on")),
                location_raw=_wk_loc(loc), region_raw=_wk_loc(loc),
                remote_flag=bool(loc.get("telecommuting")) if isinstance(loc, dict) else False,
                tags=[it.get("department")] if it.get("department") else [],
                job_type_raw=it.get("employment_type", "") or "",
                description_text=clean_html(it.get("description"))))
        except Exception:  # noqa: BLE001
            continue
    return out


def _sr_loc(loc):
    if not isinstance(loc, dict):
        return ""
    t = ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
    return (t + (", Remote" if loc.get("remote") else "")).strip(", ")


async def smartrecruiters(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                            params={"limit": 100}, max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, dict):
        return []
    out = []
    for it in data.get("content", []) or []:
        try:
            loc = it.get("location") or {}
            jid = it.get("id")
            out.append(Posting(source="ats:smartrecruiters", external_id=f"sr:{slug}:{jid}",
                title=(it.get("name") or "").strip(), company=slug,
                apply_url=f"https://jobs.smartrecruiters.com/{slug}/{jid}",
                posted_date=parse_date(it.get("releasedDate")),
                location_raw=_sr_loc(loc), region_raw=_sr_loc(loc), remote_flag=bool(loc.get("remote")),
                job_type_raw=(it.get("typeOfEmployment") or {}).get("label", ""),
                seniority_raw=(it.get("experienceLevel") or {}).get("label", "")))
        except Exception:  # noqa: BLE001
            continue
    return out


async def recruitee(client, cfg, slug) -> List[Posting]:
    data = await fetch_json(client, f"https://{slug}.recruitee.com/api/offers/",
                            max_retries=_R, backoff=cfg.retry_backoff)
    if not isinstance(data, dict):
        return []
    out = []
    for it in data.get("offers", []) or []:
        try:
            loc = it.get("location") or ", ".join(p for p in (it.get("city"), it.get("country")) if p)
            out.append(Posting(source="ats:recruitee", external_id=f"rc:{slug}:{it.get('id')}",
                title=(it.get("title") or "").strip(), company=slug,
                apply_url=(it.get("careers_url") or it.get("careers_apply_url") or "").strip(),
                posted_date=parse_date(it.get("published_at") or it.get("created_at")),
                location_raw=loc, region_raw=loc, remote_flag="remote" in str(loc).lower(),
                tags=[it.get("department")] if it.get("department") else [],
                job_type_raw=it.get("employment_type_code", "") or "",
                description_text=clean_html(it.get("description"))))
        except Exception:  # noqa: BLE001
            continue
    return out


# ATS name -> prober (order = probe order, most common first)
PROBERS = [("greenhouse", gh), ("lever", lever), ("ashby", ashby), ("workable", workable),
           ("smartrecruiters", smartrecruiters), ("recruitee", recruitee)]
PROBER_BY_NAME = dict(PROBERS)
# Speculative candidate slugs are intentionally broad. Avoid noisy/rate-limited
# platforms here; high-confidence Workable/SmartRecruiters slugs still run via
# KNOWN_ATS and run_known().
SPECULATIVE_PROBERS = [("greenhouse", gh), ("lever", lever), ("ashby", ashby)]


async def probe_company(client, cfg, slug) -> List[Posting]:
    """Try each ATS for one company; return the first that yields postings."""
    for _, fn in SPECULATIVE_PROBERS:
        try:
            res = await fn(client, cfg, slug)
        except Exception:  # noqa: BLE001 — miss/transient, try the next ATS
            res = []
        if res:
            return res
    return []


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    known = cfg.extra.get("known_ats", {})       # {ats: [slug, ...]}
    candidates = cfg.extra.get("candidates", [])  # [slug, ...]
    conc = int(cfg.extra.get("probe_concurrency", 12))
    sem = asyncio.Semaphore(conc)

    async def run_known(ats, slug):
        fn = PROBER_BY_NAME.get(ats)
        if not fn:
            return []
        async with sem:
            try:
                return await fn(client, cfg, slug)
            except Exception as exc:  # noqa: BLE001
                log.debug("bulk known %s/%s failed: %s", ats, slug, exc)
                return []

    async def run_probe(slug):
        async with sem:
            try:
                return await probe_company(client, cfg, slug)
            except Exception as exc:  # noqa: BLE001
                log.debug("bulk probe %s failed: %s", slug, exc)
                return []

    tasks = [run_known(a, s) for a, slugs in known.items() for s in slugs]
    tasks += [run_probe(s) for s in candidates]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    postings: List[Posting] = []
    hits = 0
    for r in results:
        if isinstance(r, list) and r:
            postings.extend(r)
            hits += 1
    log.info("tier_bulk: %d postings from %d/%d companies with jobs",
             len(postings), hits, len(tasks))
    return postings
