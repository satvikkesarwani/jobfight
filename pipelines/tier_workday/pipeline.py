"""Tier Workday — verified MNC Workday early-career pipeline."""
from __future__ import annotations

from typing import List, Optional

from ..common import runner
from .config import default_config
from .sources import REGISTRY

DESCRIPTION = "Tier Workday verified MNC career API fresher pipeline."


def main(argv: Optional[List[str]] = None) -> None:
    runner.main(REGISTRY, default_config, DESCRIPTION, argv)


if __name__ == "__main__":
    main()

