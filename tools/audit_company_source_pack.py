"""Print bulk company-source coverage for the ATS scraper engine."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.tier_bulk.companies_data import (
    ALL_CANDIDATES,
    KNOWN_ATS,
    MNC_CANDIDATE_COUNT,
    MNC_COMPANY_COUNT,
)


def main() -> None:
    known_total = sum(len(slugs) for slugs in KNOWN_ATS.values())
    print("JobFight company source pack")
    print(f"  bulk ATS candidate slugs: {len(ALL_CANDIDATES)}")
    print(f"  known ATS mappings:       {known_total}")
    print(f"  MNC company names added:  {MNC_COMPANY_COUNT}")
    print(f"  MNC slug variants added:  {MNC_CANDIDATE_COUNT}")
    print("\nKnown ATS by platform:")
    for platform, slugs in sorted(KNOWN_ATS.items()):
        print(f"  {platform:<18} {len(slugs):>4}")


if __name__ == "__main__":
    main()
