"""Source registry for Tier 1C government / official APIs."""
from __future__ import annotations

from typing import Dict

from ...common.runner import SourceFn
from . import adzuna, themuse, usajobs

REGISTRY: Dict[str, SourceFn] = {
    "themuse": themuse.fetch,     # no key needed
    "usajobs": usajobs.fetch,     # free key via env
    "adzuna": adzuna.fetch,       # free key via env; India coverage
}
