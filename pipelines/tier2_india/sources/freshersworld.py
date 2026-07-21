"""Freshersworld — Indian fresher-jobs board (server-rendered HTML, verified 2026-07).

Card = div.job-container with clean class hooks:
  span.wrap-title.seo_title   -> title ("... Jobs Opening in COMPANY at LOCATION")
  h3.latest-jobs-title        -> company
  span.job-location           -> location
  span.experience             -> "0 to 2 Years" / "Fresher"
  .qualification-block        -> salary ("15000 - 18000 Monthly") + qualification
  card text contains          -> "Posted: N days ago"
  first <a href .../jobs/...> -> apply link

Every listing here targets freshers by construction -> fresher_site=True.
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

BASE = "https://www.freshersworld.com"
DEFAULT_PATHS = ("/jobs/jobsearch/fresher-jobs",)

_MONEY_RE = re.compile(r"\d[\d,]*\s*-\s*\d[\d,]*\s*(monthly|annual|yearly)|per\s*(month|annum)",
                       re.IGNORECASE)
_POSTED_RE = re.compile(r"posted:?\s*([^|<\n]{0,40}?ago|today|yesterday)", re.IGNORECASE)
_TITLE_NOISE_RE = re.compile(r"\b(less|more)\b\s*$", re.IGNORECASE)


def _clean_title(text: str) -> str:
    t = " ".join(text.split())
    # strip repeated "Less"/"More" expander labels
    while True:
        new = _TITLE_NOISE_RE.sub("", t).strip()
        if new == t:
            return t
        t = new


def _parse_page(html: str) -> List[Posting]:
    soup = BeautifulSoup(html, "lxml")
    postings: List[Posting] = []
    for card in soup.select("div.job-container"):
        try:
            title_el = card.select_one("span.wrap-title, .job-new-title")
            comp_el = card.select_one("h3.latest-jobs-title")
            if title_el is None:
                continue
            title = _clean_title(title_el.get_text(" ", strip=True))
            company = comp_el.get_text(" ", strip=True) if comp_el else ""
            # "Audit Executive Jobs Opening in X at Y" -> keep the role part
            m = re.match(r"(.+?)\s+jobs?\s+opening\b", title, re.IGNORECASE)
            role = m.group(1).strip() if m else title

            loc_el = card.select_one("span.job-location")
            exp_el = card.select_one("span.experience")
            location = loc_el.get_text(" ", strip=True) if loc_el else "India"
            experience = exp_el.get_text(" ", strip=True) if exp_el else ""

            salary, quals = "", []
            for q in card.select(".qualification-block, span.qualifications"):
                t = " ".join(q.get_text(" ", strip=True).split())
                if not t:
                    continue
                if _MONEY_RE.search(t):
                    salary = salary or t
                elif t not in quals:
                    quals.append(t)

            posted = None
            pm = _POSTED_RE.search(card.get_text(" ", strip=True))
            if pm:
                posted = parse_relative_date(pm.group(1))

            a = card.select_one('a[href*="/jobs/"]') or card.find("a")
            apply_url = (a.get("href") or "").strip() if a else ""
            if apply_url.startswith("/"):
                apply_url = BASE + apply_url

            desc_bits = []
            if experience:
                desc_bits.append(f"{experience} experience")
            if quals:
                desc_bits.append("Qualification: " + "; ".join(quals[:3]))

            postings.append(Posting(
                source="freshersworld",
                external_id=apply_url or f"{company}|{role}",
                title=role,
                company=company,
                apply_url=apply_url,
                posted_date=posted,
                location_raw=location,
                region_raw="India",
                remote_flag="work from home" in location.lower() or "remote" in location.lower(),
                tags=quals[:3],
                salary_raw=salary,
                description_text=" | ".join(desc_bits),
                fresher_site=True,
            ))
        except Exception as exc:  # noqa: BLE001
            log.warning("freshersworld: skipping bad card: %s", exc)
    return postings


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    paths = cfg.extra.get("freshersworld_paths", DEFAULT_PATHS)
    for path in paths:
        url = path if path.startswith("http") else BASE + path
        try:
            html = await fetch_text(client, url, max_retries=cfg.max_retries,
                                    backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("freshersworld %s failed: %s", path, exc)
            continue
        postings.extend(_parse_page(html))
    log.info("freshersworld: %d postings", len(postings))
    return postings
