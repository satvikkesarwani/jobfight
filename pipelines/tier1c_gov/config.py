"""Tier 1C (government / official) configuration factory."""
from __future__ import annotations

from ..common.config import Config

ENABLED_SOURCES = (
    "themuse",   # no key
    "usajobs",   # env: USAJOBS_API_KEY, USAJOBS_EMAIL
    "adzuna",    # env: ADZUNA_APP_ID, ADZUNA_APP_KEY (India coverage)
)


def default_config() -> Config:
    return Config(
        tier_name="tier1c_gov",
        spreadsheet_title="Fresher Jobs Tracker — Tier 1C (Gov/Official)",
        enabled_sources=ENABLED_SOURCES,
        per_source_page_limit=3,
        extra={
            "themuse_levels": ["Entry Level", "Internship"],
            "adzuna_countries": ["in", "gb", "us"],  # India first
            "adzuna_query": "graduate",
            # "usajobs_keyword": "recent graduate",
        },
    )
