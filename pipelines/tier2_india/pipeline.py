"""Tier 2 India-portals fresher pipeline (thin wrapper over common.runner).

Sources: Internshala, Unstop, Freshersworld (India boards) + HN Who is Hiring.
Same 20-column output + Google Sheet as every tier.

Run later, e.g.:
  python -m pipelines.tier2_india.pipeline --lookback-days 14
  python -m pipelines.tier2_india.pipeline --sources internshala --no-sheets
"""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier 2 India portals (Internshala/Unstop/Freshersworld/HN) fresher pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()
