"""We Work Remotely — official public RSS feeds.

We fetch the master feed plus a few category feeds, then dedup by link.
RSS items give pubDate; title is usually "Company: Role"; region lives in the
HTML summary ("Region: Anywhere" / "Headquarters: ...").
"""
from __future__ import annotations

import re
from typing import List

import feedparser
import httpx

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_text, parse_date
from .base import log

FEEDS = [
    "https://weworkremotely.com/remote-jobs.rss",
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-design-jobs.rss",
    "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    "https://weworkremotely.com/categories/remote-product-jobs.rss",
    "https://weworkremotely.com/categories/remote-marketing-jobs.rss",
    "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
]

_REGION_RE = re.compile(r"Region:\s*([^\n<|]+)", re.IGNORECASE)


def _split_company_role(title: str) -> tuple[str, str]:
    if ":" in title:
        company, role = title.split(":", 1)
        return company.strip(), role.strip()
    return "", title.strip()


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    seen: set[str] = set()
    postings: List[Posting] = []
    for url in FEEDS:
        try:
            raw = await fetch_text(client, url, max_retries=cfg.max_retries,
                                   backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("weworkremotely: feed %s failed: %s", url, exc)
            continue
        parsed = feedparser.parse(raw)
        for entry in parsed.entries:
            try:
                link = (entry.get("link") or "").strip()
                if not link or link in seen:
                    continue
                seen.add(link)
                company, role = _split_company_role(entry.get("title", ""))
                summary = entry.get("summary", "") or ""
                region_m = _REGION_RE.search(summary)
                region = region_m.group(1).strip() if region_m else ""
                posted = parse_date(entry.get("published_parsed")
                                    or entry.get("published"))
                cats = [t.get("term", "") for t in entry.get("tags", []) if t.get("term")]
                postings.append(Posting(
                    source="weworkremotely",
                    external_id=link,
                    title=role,
                    company=company or (entry.get("author") or "").strip(),
                    apply_url=link,
                    posted_date=posted,
                    location_raw=region,
                    region_raw=region,
                    remote_flag=True,
                    tags=[str(c) for c in cats],
                    description_text=clean_html(summary),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("weworkremotely: skipping bad record: %s", exc)
    log.info("weworkremotely: %d postings", len(postings))
    return postings
