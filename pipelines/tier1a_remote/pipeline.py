"""Tier 1A remote-feeds fresher pipeline (thin wrapper over common.runner).

Run later, e.g.:
  python -m pipelines.tier1a_remote.pipeline --lookback-days 14
  python -m pipelines.tier1a_remote.pipeline --start 2026-06-01 --end 2026-06-30
  python -m pipelines.tier1a_remote.pipeline --no-sheets            # CSV only
"""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier 1A remote-feeds fresher job/internship pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()
