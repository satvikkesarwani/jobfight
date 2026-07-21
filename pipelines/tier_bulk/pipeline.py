"""Tier Bulk — 1000-company ATS auto-probe fresher pipeline.

Probes public ATS endpoints (Greenhouse/Lever/Ashby/Workable/SmartRecruiters/
Recruitee) for ~1000 companies, keeps fresher roles, same 20-column output.

  python -m pipelines.tier_bulk.pipeline --lookback-days 3 --no-sheets
"""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier Bulk 1000-company ATS auto-probe fresher pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()
