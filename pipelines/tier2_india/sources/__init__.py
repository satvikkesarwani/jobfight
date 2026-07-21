"""Source registry for Tier 2 India portals."""
from __future__ import annotations

from typing import Dict

from ...common.runner import SourceFn
from . import (apna, cutshort, freshersworld, hn_whoishiring, indeed, instahyre,
               internshala, unstop)

REGISTRY: Dict[str, SourceFn] = {
    "internshala": internshala.fetch,
    "unstop": unstop.fetch,
    "freshersworld": freshersworld.fetch,
    "hn_whoishiring": hn_whoishiring.fetch,
    "indeed": indeed.fetch,
    "instahyre": instahyre.fetch,
    "cutshort": cutshort.fetch,
    "apna": apna.fetch,
}
