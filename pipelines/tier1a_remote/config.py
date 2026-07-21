"""Tier 1A (remote feeds) configuration factory."""
from __future__ import annotations

from ..common.config import Config

ENABLED_SOURCES = (
    "remoteok",
    "remotive",
    "jobicy",
    "himalayas",
    "arbeitnow",
    "weworkremotely",
    "working_nomads",
    "thehub",
)


def default_config() -> Config:
    return Config(
        tier_name="tier1a_remote",
        spreadsheet_title="Fresher Jobs Tracker — Tier 1A (Remote)",
        enabled_sources=ENABLED_SOURCES,
    )
