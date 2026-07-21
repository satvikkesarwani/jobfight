"""Tier 2 (India portals) configuration factory."""
from __future__ import annotations

from ..common.config import Config

ENABLED_SOURCES = (
    "internshala",
    "unstop",
    "freshersworld",
    "hn_whoishiring",
    "indeed",
    "instahyre",
    "cutshort",
    "apna",
)


def default_config() -> Config:
    return Config(
        tier_name="tier2_india",
        spreadsheet_title="Fresher Jobs Tracker — Tier 2 (India)",
        enabled_sources=ENABLED_SOURCES,
        # HTML scraping: be extra polite — few pages, low concurrency.
        per_source_page_limit=3,
        concurrency=4,
        extra={
            "internshala_sections": ("internships", "jobs"),
            "internshala_max_pages": 3,
            "unstop_opportunities": ("internships", "jobs"),
            "freshersworld_paths": ("/jobs/jobsearch/fresher-jobs",),
            "indeed_fromage_days": 14,
            "indeed_max_searches": 48,
            "indeed_queries": (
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
            ),
            "indeed_locations": (
                "India",
                "Remote",
                "Bengaluru",
                "Hyderabad",
                "Delhi",
                "Chennai",
            ),
        },
    )
