"""Low-level helpers: HTTP with retries, HTML cleaning, date parsing."""
from __future__ import annotations

import asyncio
import logging
import random
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from bs4 import BeautifulSoup
from dateutil import parser as dateparser

log = logging.getLogger("pipelines")

# Only these HTTP statuses are worth retrying; other 4xx are permanent.
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
_MAX_BACKOFF = 60.0


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def _retry_after_seconds(exc: httpx.HTTPStatusError) -> Optional[float]:
    """Honor a 429/503 Retry-After header (seconds form) if present."""
    resp = getattr(exc, "response", None)
    if resp is None:
        return None
    val = resp.headers.get("Retry-After")
    if not val:
        return None
    try:
        return min(float(val), _MAX_BACKOFF)
    except (ValueError, TypeError):
        return None


def _backoff_wait(attempt: int, base: float) -> float:
    """Exponential backoff with full jitter, capped."""
    ceiling = min(base * (2 ** (attempt - 1)), _MAX_BACKOFF)
    return ceiling * (0.5 + random.random() / 2.0)


async def _request_with_retries(
    client: httpx.AsyncClient, method: str, url: str, *,
    params, json_body, headers, max_retries: int, backoff: float,
) -> httpx.Response:
    """Shared retry loop. Retries transport errors + retryable statuses only;
    permanent 4xx are raised immediately (no wasted retries)."""
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        wait: Optional[float] = None
        try:
            resp = await client.request(method, url, params=params,
                                        json=json_body, headers=headers)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in _RETRYABLE_STATUS:
                # 404/403 etc. are expected during bulk probing (company not on
                # this ATS) — debug, not warning, so logs don't flood.
                log.debug("fetch %s: non-retryable HTTP %s (not retrying)", url, status)
                raise
            last_exc = exc
            wait = _retry_after_seconds(exc) or _backoff_wait(attempt, backoff)
        except httpx.TransportError as exc:  # timeouts, connect/read resets, DNS
            last_exc = exc
            wait = _backoff_wait(attempt, backoff)
        if attempt < max_retries:
            log.warning("fetch %s failed (attempt %d/%d): %s — retrying in %.1fs",
                        url, attempt, max_retries, last_exc, wait)
            await asyncio.sleep(wait)
    log.error("fetch %s giving up after %d attempts: %s", url, max_retries, last_exc)
    raise last_exc if last_exc else RuntimeError(f"failed to fetch {url}")


async def fetch_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: Optional[dict] = None,
    method: str = "GET",
    json_body: Optional[dict] = None,
    headers: Optional[dict] = None,
    max_retries: int = 3,
    backoff: float = 2.0,
) -> Any:
    """GET/POST a URL and return parsed JSON. Retries only transient failures;
    a malformed-JSON body is NOT retried (it would be identical on retry)."""
    resp = await _request_with_retries(
        client, method, url, params=params, json_body=json_body,
        headers=headers, max_retries=max_retries, backoff=backoff)
    try:
        return resp.json()
    except ValueError as exc:  # includes json.JSONDecodeError
        log.warning("fetch %s: invalid JSON body (not retrying): %s", url, exc)
        raise


async def fetch_text(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    max_retries: int = 3,
    backoff: float = 2.0,
) -> str:
    resp = await _request_with_retries(
        client, "GET", url, params=params, json_body=None,
        headers=headers, max_retries=max_retries, backoff=backoff)
    return resp.text


# --------------------------------------------------------------------------- #
# HTML / text
# --------------------------------------------------------------------------- #
def clean_html(raw: Optional[str]) -> str:
    """Strip tags/entities from an HTML blob and collapse whitespace."""
    if not raw:
        return ""
    try:
        text = BeautifulSoup(raw, "lxml").get_text(" ")
    except Exception:  # noqa: BLE001 — never let a bad blob crash a source
        text = raw
    return " ".join(text.split())


# --------------------------------------------------------------------------- #
# Dates
# --------------------------------------------------------------------------- #
def parse_date(value: Any) -> Optional[datetime]:
    """Parse ISO strings, epoch seconds, epoch ms, or struct_time -> aware UTC."""
    if value is None or value == "":
        return None
    try:
        # epoch (int/float or numeric string)
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            num = float(value)
            if num > 1e12:          # milliseconds
                num /= 1000.0
            # Reject absurd values (e.g. a 20-digit id mistaken for a timestamp)
            # before fromtimestamp, which would otherwise raise OSError.
            if not (0 <= num <= 4102444800):   # up to year 2100
                return None
            return datetime.fromtimestamp(num, tz=timezone.utc)
        # struct_time (feedparser)
        if hasattr(value, "tm_year"):
            import calendar
            return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
        # ISO / RFC strings
        dt = dateparser.parse(str(value))
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError, TypeError, OSError):
        return None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


_RELATIVE_RE = re.compile(
    r"(\d+)\s*\+?\s*(hour|hr|day|week|month|min)s?\s*(?:ago)?", re.IGNORECASE)


def parse_relative_date(text: Optional[str]) -> Optional[datetime]:
    """Parse fuzzy relative dates used by Indian job boards -> aware UTC.

    Handles: "Today", "Just now", "Few hours ago", "Yesterday",
    "6 days ago", "3 weeks ago", "1 month ago", "30+ days ago".
    Returns None when the text has no recognizable time reference.
    """
    if not text:
        return None
    t = text.strip().lower()
    # Normalize "a/an <unit>" -> "1 <unit>" ("a month ago", "an hour ago").
    t = re.sub(r"\b(?:a|an)\s+(hour|hr|day|week|month|minute|min)\b", r"1 \1", t)
    now = now_utc()
    if any(k in t for k in ("just now", "few hour", "few min", "today", "hour ago",
                            "hours ago")):
        return now
    if "yesterday" in t:
        return now - timedelta(days=1)
    m = _RELATIVE_RE.search(t)
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).lower()
    delta = {
        "min": timedelta(minutes=n),
        "hour": timedelta(hours=n),
        "hr": timedelta(hours=n),
        "day": timedelta(days=n),
        "week": timedelta(weeks=n),
        "month": timedelta(days=30 * n),
    }[unit]
    return now - delta
