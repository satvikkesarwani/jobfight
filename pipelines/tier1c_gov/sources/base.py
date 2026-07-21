"""Shared helpers for Tier 1C government/official adapters."""
from __future__ import annotations

import logging
import os
from typing import Optional

log = logging.getLogger("pipelines")


def env(name: str) -> Optional[str]:
    val = os.environ.get(name)
    return val.strip() if val else None
