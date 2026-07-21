"""Source registry for Workday public career APIs."""
from __future__ import annotations

from typing import Dict

from ...common.runner import SourceFn
from . import workday

REGISTRY: Dict[str, SourceFn] = {"workday": workday.fetch}

