"""Personio — public XML careers feed (no key).

  https://{slug}.jobs.personio.de/xml?language=en
Returns <workzag-jobs><position>...</position></workzag-jobs>.
"""
from __future__ import annotations

from typing import List

import httpx
# defusedxml guards the untrusted Personio XML against XXE / billion-laughs
# entity-expansion attacks. It's a required dependency (see requirements.txt).
import defusedxml.ElementTree as ET
from defusedxml.ElementTree import ParseError

from ...common.config import Config
from ...common.models import Posting
from ...common.utils import clean_html, fetch_text, parse_date
from .base import log, slugs_for

BASE = "https://{slug}.jobs.personio.de/xml"


def _text(node: ET.Element, tag: str) -> str:
    el = node.find(tag)
    return (el.text or "").strip() if el is not None and el.text else ""


def _descriptions(node: ET.Element) -> str:
    chunks = []
    for jd in node.findall(".//jobDescription"):
        val = jd.find("value")
        if val is not None and val.text:
            chunks.append(val.text)
    return clean_html(" ".join(chunks))


async def fetch(client: httpx.AsyncClient, cfg: Config) -> List[Posting]:
    postings: List[Posting] = []
    for slug in slugs_for(cfg, "personio"):
        url = BASE.format(slug=slug)
        try:
            raw = await fetch_text(client, url, params={"language": "en"},
                                   max_retries=cfg.max_retries, backoff=cfg.retry_backoff)
        except Exception as exc:  # noqa: BLE001
            log.warning("personio[%s] fetch failed: %s", slug, exc)
            continue
        try:
            root = ET.fromstring(raw)
        except ParseError as exc:
            log.warning("personio[%s] xml parse failed: %s", slug, exc)
            continue
        for pos in root.findall(".//position"):
            try:
                jid = _text(pos, "id")
                office = _text(pos, "office")
                postings.append(Posting(
                    source="personio",
                    external_id=f"{slug}:{jid}",
                    title=_text(pos, "name"),
                    company=slug,
                    apply_url=f"https://{slug}.jobs.personio.de/job/{jid}" if jid else "",
                    posted_date=parse_date(_text(pos, "createdAt")),
                    location_raw=office,
                    region_raw=office,
                    remote_flag="remote" in f"{office} {_text(pos, 'schedule')}".lower(),
                    tags=[t for t in (_text(pos, "department"),
                                      _text(pos, "occupationCategory")) if t],
                    job_type_raw=_text(pos, "employmentType"),
                    seniority_raw=_text(pos, "seniority"),
                    description_text=_descriptions(pos),
                ))
            except Exception as exc:  # noqa: BLE001
                log.warning("personio[%s]: skipping bad record: %s", slug, exc)
    log.info("personio: %d postings", len(postings))
    return postings
