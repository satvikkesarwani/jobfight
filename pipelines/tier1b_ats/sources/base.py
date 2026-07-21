"""Shared helpers for Tier 1B ATS adapters."""
from __future__ import annotations

import logging
from typing import List

from ...common.config import Config

log = logging.getLogger("pipelines")


def slugs_for(cfg: Config, ats_key: str) -> List[str]:
    """Company board-slugs configured for a given ATS (from cfg.extra)."""
    return list(cfg.extra.get("companies", {}).get(ats_key, []))
