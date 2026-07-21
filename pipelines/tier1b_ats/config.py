"""Tier 1B (ATS public endpoints) configuration factory."""
from __future__ import annotations

from ..common.config import Config
from .companies import SEED_COMPANIES

ENABLED_SOURCES = (
    "greenhouse",
    "lever",
    "ashby",
    "workable",
    "smartrecruiters",
    "recruitee",
    "personio",
)


def default_config() -> Config:
    return Config(
        tier_name="tier1b_ats",
        spreadsheet_title="Fresher Jobs Tracker — Tier 1B (ATS)",
        enabled_sources=ENABLED_SOURCES,
        extra={"companies": SEED_COMPANIES},
        # ATS pages are small per company; a couple of pages is plenty.
        per_source_page_limit=3,
    )
