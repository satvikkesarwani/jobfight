"""Workday early-career configuration factory."""
from __future__ import annotations

from ..common.config import Config
from .companies import ENDPOINTS

ENABLED_SOURCES = ("workday",)


def default_config() -> Config:
    return Config(
        tier_name="tier_workday",
        spreadsheet_title="Fresher Jobs Tracker — Workday MNC Careers",
        enabled_sources=ENABLED_SOURCES,
        include_undated=True,
        keep_only_fresher=False,
        concurrency=8,
        request_timeout=30.0,
        max_retries=2,
        extra={
            "workday_endpoints": ENDPOINTS,
            "workday_concurrency": 4,
            "workday_offsets": 3,
            "workday_page_size": 20,
        },
    )

