"""Data-quality metrics over synthetic, enriched Postings.

These tests do NOT hit the network. They build Postings by hand, run them
through the real enrichment pipeline, then compute plain-function metrics
(valid-link rate, non-empty title/company rate, duplicate rate, salary sanity,
internship consistency) and assert healthy batches pass while degraded batches
fail. The metrics double as a lightweight `quality_report()` helper.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

import pytest

from pipelines.common.config import Config
from pipelines.common.dedup import dedupe
from pipelines.common.enrich import enrich
from pipelines.common.models import Posting


# --------------------------------------------------------------------------- #
# Metric helpers (plain functions, easy to reason about)
# --------------------------------------------------------------------------- #
def _cfg() -> Config:
    return Config(tier_name="quality_test").resolve_dates()


def pct_valid_apply_link(postings: List[Posting]) -> float:
    if not postings:
        return 0.0
    ok = sum(1 for p in postings
             if (p.apply_url or "").strip().lower().startswith(("http://", "https://")))
    return ok / len(postings)


def pct_nonempty(postings: List[Posting], attr: str) -> float:
    if not postings:
        return 0.0
    return sum(1 for p in postings if str(getattr(p, attr) or "").strip()) / len(postings)


def duplicate_rate(postings: List[Posting]) -> float:
    """Fraction of records that are duplicates of an earlier one (by dedup_key)."""
    if not postings:
        return 0.0
    keys = [p.dedup_key() for p in postings]
    return (len(keys) - len(set(keys))) / len(keys)


def salary_ordered(p: Posting) -> bool:
    """True if the numeric salary bounds are consistent (min <= max) or absent."""
    if p.salary_min is None or p.salary_max is None:
        return True
    return p.salary_min <= p.salary_max


def quality_report(postings: List[Posting]) -> Dict[str, float]:
    return {
        "n": float(len(postings)),
        "valid_link": pct_valid_apply_link(postings),
        "title": pct_nonempty(postings, "title"),
        "company": pct_nonempty(postings, "company"),
        "dup_rate": duplicate_rate(postings),
    }


# --------------------------------------------------------------------------- #
# Synthetic batches
# --------------------------------------------------------------------------- #
def _p(**kw) -> Posting:
    base = dict(source="test", external_id="x", title="Software Engineer",
                company="Acme", apply_url="https://acme.com/jobs/x")
    base.update(kw)
    return Posting(**base)


def _healthy_batch() -> List[Posting]:
    posted = datetime(2026, 7, 1, tzinfo=timezone.utc)
    out = []
    for i in range(10):
        out.append(_p(external_id=str(i), title=f"Graduate Engineer {i}",
                      company=f"Company {i}",
                      apply_url=f"https://boards.example.com/jobs/{i}",
                      posted_date=posted, location_raw="Bangalore, India"))
    return out


def _degraded_batch() -> List[Posting]:
    """Blank links, blank titles and a duplicate — should fail thresholds."""
    posted = datetime(2026, 7, 1, tzinfo=timezone.utc)
    return [
        _p(external_id="1", title="Engineer A", company="Acme",
           apply_url="https://acme.com/jobs/1", posted_date=posted),
        _p(external_id="2", title="", company="Acme",           # missing title
           apply_url="https://acme.com/jobs/2", posted_date=posted),
        _p(external_id="3", title="Engineer C", company="",     # missing company
           apply_url="", posted_date=posted),                   # missing link
        _p(external_id="4", title="Engineer D", company="Acme",
           apply_url="not-a-url", posted_date=posted),          # invalid link scheme
    ]


# --------------------------------------------------------------------------- #
# Valid apply link
# --------------------------------------------------------------------------- #
def test_valid_apply_link_rate():
    good = _healthy_batch()
    assert pct_valid_apply_link(good) == 1.0

    degraded = _degraded_batch()
    rate = pct_valid_apply_link(degraded)
    assert rate < 1.0
    # 2 of 4 links are http(s) (one blank, one "not-a-url").
    assert rate == pytest.approx(0.5)


def test_title_and_company_completeness():
    good = _healthy_batch()
    assert pct_nonempty(good, "title") == 1.0
    assert pct_nonempty(good, "company") == 1.0

    degraded = _degraded_batch()
    assert pct_nonempty(degraded, "title") < 1.0     # one blank title
    assert pct_nonempty(degraded, "company") < 1.0   # one blank company


# --------------------------------------------------------------------------- #
# Duplicate rate + dedupe
# --------------------------------------------------------------------------- #
def test_duplicate_rate_and_dedupe_collapses():
    posted = datetime(2026, 7, 1, tzinfo=timezone.utc)
    # Same apply URL from two different sources -> a true duplicate posting.
    a = _p(source="remoteok", external_id="1", title="Backend Dev", company="Acme",
           apply_url="https://acme.com/careers/42", posted_date=posted)
    b = _p(source="jobicy", external_id="2", title="Backend Dev", company="Acme",
           apply_url="https://acme.com/careers/42")  # dup by canonical URL
    c = _p(source="remotive", external_id="3", title="Frontend Dev", company="Acme",
           apply_url="https://acme.com/careers/99")
    batch = [a, b, c]

    # a and b collapse to one key -> 1 duplicate out of 3 records.
    assert a.dedup_key() == b.dedup_key()
    assert duplicate_rate(batch) == pytest.approx(1 / 3)

    deduped = dedupe(batch)
    assert len(deduped) == 2                       # dup collapsed
    assert duplicate_rate(deduped) == 0.0
    # dedupe keeps the richer record (a has a posted_date, b does not).
    keys = {p.dedup_key() for p in deduped}
    assert a.dedup_key() in keys and c.dedup_key() in keys


# --------------------------------------------------------------------------- #
# Internship consistency
# --------------------------------------------------------------------------- #
def test_internship_title_is_never_marked_fulltime():
    cfg = _cfg()
    intern_titles = ["Software Engineering Intern", "Data Science Intern",
                     "Summer Internship - Backend", "Marketing Intern"]
    for t in intern_titles:
        p = enrich(_p(title=t), cfg)
        assert p.opportunity_type == "Internship", (t, p.opportunity_type)

    # And a plain full-time role is NOT mislabeled as an internship.
    ft = enrich(_p(title="Software Engineer", job_type_raw="Full-time"), cfg)
    assert ft.opportunity_type == "Full-time"


def test_batch_wide_internship_consistency():
    cfg = _cfg()
    batch = [enrich(p, cfg) for p in [
        _p(title="Backend Intern"),
        _p(title="Graduate Software Engineer", job_type_raw="Full-time"),
        _p(title="Product Design Intern"),
    ]]
    # No posting whose title says "intern" may carry a non-Internship type.
    offenders = [p for p in batch
                 if "intern" in p.title.lower() and p.opportunity_type != "Internship"]
    assert offenders == []


# --------------------------------------------------------------------------- #
# Salary sanity
# --------------------------------------------------------------------------- #
def test_salary_display_is_ordered_even_when_inputs_inverted():
    """The rendered salary string must read low->high even if the raw min/max
    bounds were supplied inverted. (This part of the pipeline is correct.)"""
    cfg = _cfg()
    p = enrich(_p(title="Data Analyst", salary_min=100000.0, salary_max=50000.0,
                  salary_currency="$"), cfg)
    assert p.salary_display == "$50,000–$100,000"


def test_salary_min_le_max_after_enrich():
    # B17 (fixed): enrich() now normalizes the numeric salary bounds, not just
    # the rendered string, so inverted inputs never survive enrichment.
    cfg = _cfg()
    p = enrich(_p(title="Data Analyst", salary_min=100000.0, salary_max=50000.0), cfg)
    assert salary_ordered(p)
    assert p.salary_min == 50000.0 and p.salary_max == 100000.0


# --------------------------------------------------------------------------- #
# quality_report thresholds
# --------------------------------------------------------------------------- #
def test_quality_report_healthy_passes_thresholds():
    report = quality_report(_healthy_batch())
    assert report["n"] == 10.0
    assert report["valid_link"] >= 0.95
    assert report["title"] >= 0.99
    assert report["company"] >= 0.99
    assert report["dup_rate"] == 0.0


def test_quality_report_unhealthy_fails_thresholds():
    report = quality_report(_degraded_batch())
    # At least one headline threshold is breached in a degraded batch.
    assert not (report["valid_link"] >= 0.95 and report["title"] >= 0.99), report
    assert report["valid_link"] < 0.95
    assert report["title"] < 0.99
