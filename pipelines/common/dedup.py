"""Deduplication across sources."""
from __future__ import annotations

from typing import List

from .models import Posting


def dedupe(postings: List[Posting]) -> List[Posting]:
    """Collapse duplicate postings, preferring the one with the richer record.

    Preference: has a posted_date > has salary > longer description.
    """
    best: dict[str, Posting] = {}
    for p in postings:
        key = p.dedup_key()
        cur = best.get(key)
        if cur is None or _score(p) > _score(cur):
            best[key] = p
    return list(best.values())


def _score(p: Posting) -> int:
    score = 0
    if p.posted_date is not None:
        score += 4
    if p.salary_raw or p.salary_min or p.salary_max:
        score += 2
    score += min(len(p.description_text) // 200, 3)
    if p.seniority_raw:
        score += 1
    return score
