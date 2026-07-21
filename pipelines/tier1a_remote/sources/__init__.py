"""Source registry for Tier 1A remote feeds."""
from __future__ import annotations

from typing import Dict

from . import (arbeitnow, himalayas, jobicy, remoteok, remotive, thehub,
               weworkremotely, working_nomads)
from .base import SourceFn

REGISTRY: Dict[str, SourceFn] = {
    "remoteok": remoteok.fetch,
    "remotive": remotive.fetch,
    "jobicy": jobicy.fetch,
    "himalayas": himalayas.fetch,
    "arbeitnow": arbeitnow.fetch,
    "weworkremotely": weworkremotely.fetch,
    "working_nomads": working_nomads.fetch,
    "thehub": thehub.fetch,
}
