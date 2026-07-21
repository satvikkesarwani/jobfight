"""Tier 1C government/official fresher pipeline (thin wrapper over common.runner).

Sources: The Muse (no key), USAJOBS (free key), Adzuna (free key; India coverage).
Same 20-column output as every other tier.

Run later, e.g.:
  python -m pipelines.tier1c_gov.pipeline --sources themuse --no-sheets   # no creds
  ADZUNA_APP_ID=.. ADZUNA_APP_KEY=.. python -m pipelines.tier1c_gov.pipeline
"""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier 1C government/official (USAJOBS/Adzuna/The Muse) fresher pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()
