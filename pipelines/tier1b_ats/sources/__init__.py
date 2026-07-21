"""Source registry for Tier 1B ATS public endpoints."""
from __future__ import annotations

from typing import Dict

from ...common.runner import SourceFn
from . import (ashby, greenhouse, lever, personio, recruitee, smartrecruiters,
               workable)

REGISTRY: Dict[str, SourceFn] = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
    "workable": workable.fetch,
    "smartrecruiters": smartrecruiters.fetch,
    "recruitee": recruitee.fetch,
    "personio": personio.fetch,
}
