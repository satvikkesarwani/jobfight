"""Hacker News "Ask HN: Who is hiring?" — via the public Algolia API.

1. Find the latest "Ask HN: Who is hiring?" story (author `whoishiring`).
2. Pull its top-level comments; each comment is one job post, usually headed
   "Company | Role | Location | Salary | REMOTE/ONSITE".
Exact created_at timestamps; global roles (incl. remote/India-eligible ones).
The fresher filter keeps only intern / new-grad / junior posts.
"""
from __future__ import annotations

import re
from typing import List, Optional

import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_json, parse_date
from .base import log

SEARCH = "https://hn.algolia.com/api/v1/search_by_date"
HIRING_TITLE_RE = re.compile(r"^ask hn:\s*who is hiring\?", re.IGNORECASE)
_REMOTE_RE = re.compile(r"\bremote\b", re.IGNORECASE)
_INDIA_RE = re.compile(r"\bindia\b|\bbangalore\b|\bbengaluru\b|\bmumbai\b|\bdelhi\b|"
                       r"\bhyderabad\b|\bpune\b|\bchennai\b|\bgurgaon\b|\bnoida\b",
                       re.IGNORECASE)


async def _latest_hiring_story(client: httpx.AsyncClient, cfg: Config) -> Optional[dict]:
    data = await fetch_json(client, SEARCH,
                            params={"tags": "story,author_whoishiring", "hitsPerPage": 10},
                            max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
    for hit in (data or {}).get("hits", []):
        if HIRING_TITLE_RE.match(hit.get("title") or ""):
            return hit
    return None


def _split_header(text: str) -> tuple[str, str, str]:
    """First line 'Company | Role | Location | ...' -> (company, role, location)."""
    first = text.split("\n", 1)[0][:250]
    parts = [p.strip() for p in first.split("|") if p.strip()]
    company = parts[0] if parts else ""
    role = parts[1] if len(parts) > 1 else "Software Engineer (see post)"
    location = ""
    for p in parts[2:]:
        if _REMOTE_RE.search(p) or (any(ch.isalpha() for ch in p) and len(p) < 60):
            location = p
            break
    return company[:120], role[:160], location[:120]


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    try:
        story = await _latest_hiring_story(client, cfg)
    except Exception as exc:  # noqa: BLE001
        log.warning("hn_whoishiring: story lookup failed: %s", exc)
        return []
    if not story:
        log.warning("hn_whoishiring: no hiring story found")
        return []
    story_id = story.get("objectID") or str(story.get("story_id") or "")
    log.info("hn_whoishiring: thread '%s' (id=%s)", story.get("title"), story_id)

    postings: List[Posting] = []
    for page in range(cfg.per_source_page_limit):
        params = {"tags": f"comment,story_{story_id}", "hitsPerPage": 100, "page": page}
        try:
            data = await fetch_json(client, SEARCH, params=params,
                                    max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("hn_whoishiring page %d failed: %s", page, exc)
            break
        hits = (data or {}).get("hits", [])
        if not hits:
            break
        for h in hits:
            try:
                # Top-level comments only — replies are discussion, not postings.
                if str(h.get("parent_id") or "") != str(story_id):
                    continue
                text = clean_html(h.get("comment_text") or "")
                if len(text) < 30:
                    continue
                company, role, location = _split_header(text)
                if not company:
                    continue
                remote = bool(_REMOTE_RE.search(text[:400]))
                india = bool(_INDIA_RE.search(text))
                postings.append(Posting(
                    source="hn_whoishiring",
                    external_id=str(h.get("objectID") or ""),
                    title=role,
                    company=company,
                    apply_url=f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                    posted_date=parse_date(h.get("created_at") or h.get("created_at_i")),
                    location_raw=location or ("Remote" if remote else ""),
                    region_raw=location + (" India" if india else ""),
                    remote_flag=remote,
                    tags=["hn", story.get("title", "")[:40]],
                    description_text=text[:2000],
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("hn_whoishiring: skipping bad comment: %s", exc)
    log.info("hn_whoishiring: %d postings", len(postings))
    return postings
