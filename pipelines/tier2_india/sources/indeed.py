"""Indeed public RSS/search feed adapter.

This adapter intentionally uses only public, no-login search/RSS URLs and keeps
the query set small. Indeed may reject automated traffic; when that happens this
source logs the failure and the rest of the pipeline continues unchanged.
"""
from __future__ import annotations

import re
from typing import Iterable, List
from urllib.parse import parse_qs, urlencode, urlparse

import feedparser
import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_text, parse_date
from .base import log

BASE = "https://rss.indeed.com/rss"
DEFAULT_QUERIES = (
    "fresher software engineer",
    "software engineer intern",
    "software developer intern",
    "sde intern",
    "backend developer intern",
    "full stack developer intern",
    "web developer intern",
    "data analyst intern",
    "data science intern",
    "machine learning intern",
    "hr intern",
    "human resources intern",
    "marketing intern",
    "finance intern",
)
DEFAULT_LOCATIONS = ("India", "Remote", "Bengaluru", "Hyderabad", "Delhi", "Chennai")

_FEED_TITLE_SEP_RE = re.compile(r"\s+-\s+")
_JK_RE = re.compile(r"\bjk=([A-Za-z0-9_-]+)")


def _url_for(query: str, location: str, days: int) -> str:
    return f"{BASE}?{urlencode({'q': query, 'l': location, 'fromage': days, 'sort': 'date'})}"


def _external_id(entry) -> str:
    for attr in ("id", "guid", "link"):
        val = str(getattr(entry, attr, "") or "")
        if not val:
            continue
        m = _JK_RE.search(val)
        if m:
            return m.group(1)
        parsed = urlparse(val)
        qs = parse_qs(parsed.query)
        if qs.get("jk"):
            return qs["jk"][0]
    return str(getattr(entry, "id", "") or getattr(entry, "link", "") or "")


def _split_title(feed_title: str) -> tuple[str, str, str]:
    """Indeed RSS titles are commonly `Role - Company - Location`.

    Keep parsing deliberately conservative; if the format differs, the full
    title is still better than dropping the posting.
    """
    parts = [p.strip() for p in _FEED_TITLE_SEP_RE.split(feed_title or "") if p.strip()]
    if len(parts) >= 3:
        return parts[0], parts[1], " - ".join(parts[2:])
    if len(parts) == 2:
        return parts[0], parts[1], ""
    return (feed_title or "").strip(), "", ""


def _posted_date(entry):
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        val = getattr(entry, attr, None)
        parsed = parse_date(val)
        if parsed:
            return parsed
    for attr in ("published", "updated", "created"):
        parsed = parse_date(getattr(entry, attr, None))
        if parsed:
            return parsed
    return None


def _parse_feed(raw: str, *, query: str, location_hint: str) -> List[Posting]:
    parsed = feedparser.parse(raw)
    postings: List[Posting] = []
    for entry in parsed.entries:
        title, company, location = _split_title(getattr(entry, "title", ""))
        if not title:
            continue
        summary = clean_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))
        apply_url = str(getattr(entry, "link", "") or "")
        ext = _external_id(entry) or f"{query}:{title}:{company}:{location}"
        loc = location or location_hint or "India"
        postings.append(Posting(
            source="indeed",
            external_id=ext,
            title=title,
            company=company or "Indeed listing",
            apply_url=apply_url,
            posted_date=_posted_date(entry),
            location_raw=loc,
            region_raw="India" if location_hint.lower() != "remote" else "",
            remote_flag="remote" in f"{loc} {location_hint}".lower(),
            tags=["indeed", query],
            description_text=summary,
            fresher_site=False,
        ))
    return postings


def _queries(cfg: Config) -> Iterable[str]:
    return cfg.extra.get("indeed_queries", DEFAULT_QUERIES)


def _locations(cfg: Config) -> Iterable[str]:
    return cfg.extra.get("indeed_locations", DEFAULT_LOCATIONS)


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    days = int(cfg.extra.get("indeed_fromage_days", cfg.lookback_days or 14))
    max_searches = int(cfg.extra.get("indeed_max_searches", cfg.per_source_page_limit * 8))
    searches = 0
    for query in _queries(cfg):
        for location in _locations(cfg):
            if searches >= max_searches:
                log.info("indeed: reached search cap (%d)", max_searches)
                log.info("indeed: %d postings", len(postings))
                return postings
            searches += 1
            url = _url_for(query, location, days)
            try:
                raw = await fetch_text(client, url, max_retries=1, backoff=cfg.retry_backoff)
            except httpx.HTTPStatusError as exc:
                if exc.response.headers.get("Cf-Mitigated", "").lower() == "challenge":
                    log.warning("indeed: Cloudflare challenge received; stopping source")
                    return postings
                log.warning("indeed %s / %s failed: HTTP %s",
                            query, location, exc.response.status_code)
                continue
            except Exception as exc:  # noqa: BLE001
                log.warning("indeed %s / %s failed: %s", query, location, exc)
                continue
            batch = _parse_feed(raw, query=query, location_hint=location)
            postings.extend(batch)
    log.info("indeed: %d postings", len(postings))
    return postings
