"""Tier Bulk (1000-company ATS auto-probe) configuration factory."""
from __future__ import annotations

import os

from ..common.config import Config

try:  # the big company list (built separately); fall back to a small seed
    from .companies_data import KNOWN_ATS, ALL_CANDIDATES
except Exception:  # noqa: BLE001
    KNOWN_ATS = {"greenhouse": ["stripe", "gitlab", "airbnb"],
                 "lever": ["spotify", "palantir"],
                 "ashby": ["openai", "vercel", "notion"]}
    ALL_CANDIDATES = ["figma", "databricks", "coinbase", "razorpay", "postman"]

ENABLED_SOURCES = ("bulk",)


def default_config() -> Config:
    candidates = ALL_CANDIDATES
    if os.environ.get("TIER_BULK_KNOWN_ONLY"):
        candidates = []
    elif os.environ.get("TIER_BULK_CANDIDATE_LIMIT"):
        candidates = candidates[: int(os.environ["TIER_BULK_CANDIDATE_LIMIT"])]
    return Config(
        tier_name="tier_bulk",
        spreadsheet_title="Fresher Jobs Tracker — Bulk Companies (ATS)",
        enabled_sources=ENABLED_SOURCES,
        # STRICTLY latest-only: an ATS board returns the full history, but we keep
        # only postings dated inside the lookback window. include_undated=False
        # means a job with NO parseable date is dropped (can't verify it's fresh),
        # so no stale jobs can ever slip through.
        include_undated=False,
        # Many companies -> more connections + a probe-level concurrency cap.
        concurrency=25,
        request_timeout=20.0,
        max_retries=2,
        extra={
            "known_ats": KNOWN_ATS,
            "candidates": candidates,
            "probe_concurrency": 15,
        },
    )
