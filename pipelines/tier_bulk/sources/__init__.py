"""Source registry for Tier Bulk (ATS auto-probe)."""
from __future__ import annotations

from typing import Dict

from ...common.runner import SourceFn
from . import probe

REGISTRY: Dict[str, SourceFn] = {"bulk": probe.fetch}
