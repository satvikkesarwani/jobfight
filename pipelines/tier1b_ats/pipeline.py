"""Tier 1B ATS fresher pipeline (thin wrapper over common.runner).

Pulls public per-company ATS feeds (Greenhouse, Lever, Ashby, Workable,
SmartRecruiters, Recruitee, Personio), filters to freshers, writes the same
20-column output. Expand the company slug list in companies.py for more coverage.

Run later, e.g.:
  python -m pipelines.tier1b_ats.pipeline --lookback-days 30
  python -m pipelines.tier1b_ats.pipeline --sources greenhouse,lever --no-sheets
"""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier 1B ATS (Greenhouse/Lever/Ashby/...) fresher pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()
