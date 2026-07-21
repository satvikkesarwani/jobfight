"""Internshala — India's largest internship / fresher-jobs board.

Server-rendered HTML listing pages (verified 2026-07):
  https://internshala.com/internships/          (+ /page-N/)
  https://internshala.com/jobs/                 (+ /page-N/)

Card structure (div.individual_internship):
  attrs:  internshipid, data-href (detail URL)
  .job-internship-name  -> role title
  .company-name         -> company (may have trailing "Actively hiring")
  .row-1-item           -> ordered details: location / stipend (₹...) / duration
  .status-success span / .status-inactive span -> "N days ago" posted text

Politeness: a couple of listing pages per section only; no detail-page fanout.
"""
from __future__ import annotations

import re
from typing import List

import httpx
from bs4 import BeautifulSoup

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import fetch_text, parse_relative_date
from .base import log

BASE = "https://internshala.com"
SECTIONS = ("internships", "jobs")

_MONEY_RE = re.compile(r"(₹|rs\.?|lump\s*sum|/month|/week|/year|\bunpaid\b)", re.IGNORECASE)
_DURATION_RE = re.compile(r"\b(month|week|year)s?\b", re.IGNORECASE)
_EXPERIENCE_RE = re.compile(r"experience|year\(s\)|yrs?\b", re.IGNORECASE)
_ACTIVELY_RE = re.compile(r"actively\s+hiring", re.IGNORECASE)


def _clean_company(text: str) -> str:
    return _ACTIVELY_RE.sub("", text).strip()


def _dedupe_salary(text: str) -> str:
    """Fix Internshala's duplicated salary markup (any currency):
    '$ X - Y $ X - Y /year' -> '$ X - Y /year'.
    The amount is rendered twice (mobile+desktop spans); detect a repeated
    token-half and keep one copy (plus any trailing /period suffix)."""
    t = " ".join(text.split())
    # strip ALL "/period" and "lump sum" suffixes, remember one
    suffix = ""
    m = re.search(r"(/year|/month|/week|lump\s*sum)", t, re.IGNORECASE)
    if m:
        suffix = " " + m.group(1)
        core = re.sub(r"\s*(?:/year|/month|/week|lump\s*sum)\s*", " ", t, flags=re.IGNORECASE).strip()
    else:
        core = t
    tokens = core.split()
    n = len(tokens)
    if n >= 2 and n % 2 == 0 and tokens[:n//2] == tokens[n//2:] and any(c.isdigit() for c in core):
        return " ".join(tokens[:n//2]) + suffix
    return t


def _classify_row_items(items: List[str]) -> tuple[str, str, str, str]:
    """Split .row-1-item texts into (location, stipend, duration, experience)."""
    location, stipend, duration, experience = "", "", "", ""
    for it in items:
        t = " ".join(it.split())
        if not t:
            continue
        if _MONEY_RE.search(t) and not stipend:
            stipend = _dedupe_salary(t)
        elif _EXPERIENCE_RE.search(t) and not _MONEY_RE.search(t) and not experience:
            # jobs cards: "1 year(s)" / "No experience required"
            experience = t
        elif _DURATION_RE.search(t) and not _MONEY_RE.search(t) and not duration:
            duration = t
        elif not location:
            location = t
    return location, stipend, duration, experience


def _parse_page(html: str, section: str) -> List[Posting]:
    soup = BeautifulSoup(html, "lxml")
    postings: List[Posting] = []
    for card in soup.select("div.individual_internship"):
        try:
            iid = card.get("internshipid") or ""
            href = card.get("data-href") or ""
            title_el = card.select_one(".job-internship-name, .profile")
            comp_el = card.select_one(".company-name, .company_name")
            if title_el is None:
                continue
            title = title_el.get_text(" ", strip=True)
            company = _clean_company(comp_el.get_text(" ", strip=True)) if comp_el else ""
            ext = iid or href or f"h{abs(hash((title, company))) & 0xffffffff:x}"

            items = [el.get_text(" ", strip=True) for el in card.select(".row-1-item")]
            location, stipend, duration, experience = _classify_row_items(items)
            # normalize "1 year(s)" so the shared experience parser matches it
            experience = experience.replace("year(s)", "years")

            posted_el = card.select_one(
                ".status-success span, .status-inactive span, .status-info span,"
                " .color-labels span")
            posted = parse_relative_date(posted_el.get_text(strip=True)) if posted_el else None

            apply_url = f"{BASE}{href}" if href.startswith("/") else href
            if not apply_url and iid:
                apply_url = f"{BASE}/{section}/detail/{iid}"

            # Extra text on the card (experience for jobs, apply-by, etc.)
            desc_bits = [t for t in (
                el.get_text(" ", strip=True) for el in card.select(
                    ".other_detail_item, .job_experience, .desktop-text"))
                if t]
            # any "internships/..." path (incl. category filters) is an internship
            job_type = "internship" if section.split("/")[0] == "internships" else ""

            postings.append(Posting(
                source="internshala",
                external_id=f"{section}:{ext}",
                title=title,
                company=company,
                apply_url=apply_url,
                posted_date=posted,
                location_raw=location or "India",
                region_raw="India",
                remote_flag="work from home" in location.lower() or "remote" in location.lower(),
                tags=[section],
                job_type_raw=job_type,
                salary_raw=stipend,
                description_text=" | ".join(b for b in [
                    f"Duration: {duration}" if duration else "",
                    # "1 year(s)" -> "1 year(s) experience" so the classifier's
                    # experience parser picks it up; "No experience required"
                    # already matches as-is.
                    (experience if "experience" in experience.lower()
                     else f"{experience} experience") if experience else "",
                ] + desc_bits if b),
                fresher_site=True,
            ))
        except Exception as exc:  # noqa: BLE001 — one bad card never kills the page
            log.warning("internshala: skipping bad card: %s", exc)
    return postings


def _page_url(section: str, page: int) -> str:
    return f"{BASE}/{section}/" if page == 1 else f"{BASE}/{section}/page-{page}/"


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    sections = cfg.extra.get("internshala_sections", SECTIONS)
    pages = min(cfg.per_source_page_limit, cfg.extra.get("internshala_max_pages", 3))
    for section in sections:
        for page in range(1, pages + 1):
            url = _page_url(section, page)
            try:
                html = await fetch_text(client, url, max_retries=cfg.max_retries,
                                        backoff=cfg.retry_backoff)
            except Exception as exc:  # noqa: BLE001
                log.warning("internshala %s page %d failed: %s", section, page, exc)
                break
            batch = _parse_page(html, section)
            if not batch:
                break
            postings.extend(batch)
    log.info("internshala: %d postings", len(postings))
    return postings
