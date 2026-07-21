"""Data models shared across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit

# Query params that are tracking/noise, not part of a job's identity. Everything
# else in the query string (e.g. gh_jid=, jobId=, currentJobId=) IS identity and
# must be preserved so two different jobs on one path stay distinct.
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gh_src", "ref", "refid", "source", "src", "trk", "trackingid",
    "position", "pagenum", "originalsubdomain", "refid", "recommendedflavor",
}


def canonical_url(url: str) -> str:
    """Normalize a URL for dedup: lowercase host, drop www/fragment, strip
    tracking params, sort remaining query, strip trailing slash. Identity-bearing
    query params (job ids) are preserved."""
    try:
        s = urlsplit(url.strip())
    except (ValueError, AttributeError):
        return (url or "").strip().lower()
    host = s.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    kept = sorted((k, v) for k, v in parse_qsl(s.query, keep_blank_values=True)
                  if k.lower() not in _TRACKING_PARAMS)
    path = s.path.rstrip("/")
    key = f"{host}{path}"
    if kept:
        key += "?" + urlencode(kept)
    return key.lower()


@dataclass
class Posting:
    """A single job/internship, normalized across all Tier 1A sources.

    Sources populate the RAW fields. classify.py / enrich.py fill DERIVED fields.
    """

    # --- identity / raw (populated by each source adapter) ---
    source: str
    external_id: str
    title: str
    company: str
    apply_url: str
    posted_date: Optional[datetime] = None      # timezone-aware UTC
    location_raw: str = ""
    region_raw: str = ""                          # candidate-required location text
    # Default False: a posting is only Remote when an adapter positively says so.
    # (Remote-first Tier 1A adapters set this True explicitly.)
    remote_flag: bool = False
    tags: List[str] = field(default_factory=list)
    job_type_raw: str = ""                         # full_time / internship / contract...
    seniority_raw: str = ""                         # entry / junior / senior / any...
    salary_raw: str = ""
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: str = ""
    description_text: str = ""
    deadline: Optional[datetime] = None
    # Source is a fresher-focused board (e.g. Internshala, Freshersworld):
    # postings with no explicit signal are still treated as fresher.
    fresher_site: bool = False

    # --- derived (filled later) ---
    role_category: str = ""
    opportunity_type: str = ""
    work_mode: str = ""
    india_eligible: str = ""
    graduation_batch: str = ""
    experience_required: str = ""
    required_skills: str = ""
    salary_display: str = ""
    freshness: str = ""
    closing_soon: str = ""
    status: str = "Open"
    is_fresher: bool = False
    fresher_reason: str = ""

    # --- housekeeping ---
    last_verified: Optional[datetime] = None
    notes: str = ""

    def dedup_key(self) -> str:
        """Stable key to collapse the SAME posting seen on multiple boards.

        Must never collapse two DIFFERENT jobs. When there's a usable apply URL
        we canonicalize it (identity query params preserved). Otherwise we fall
        back to source + external_id, which is unique per posting — NOT
        company|title, which merges distinct roles at the same company.
        """
        if self.apply_url and self.apply_url.strip():
            c = canonical_url(self.apply_url)
            if c:
                return c
        if self.external_id and str(self.external_id).strip():
            return f"{self.source}|{self.external_id}".strip().lower()
        return f"{self.source}|{self.company}|{self.title}".strip().lower()
