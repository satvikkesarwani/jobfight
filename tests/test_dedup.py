"""Deduplication correctness + idempotency. Covers B2 (over-merge)."""
import pytest

from pipelines.common.dedup import dedupe
from pipelines.common.models import Posting

pytestmark = pytest.mark.idempotency


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Eng", company="Acme",
                apply_url="https://acme.com/1")
    base.update(kw)
    return Posting(**base)


def test_merges_true_duplicates():
    a = mk(apply_url="https://acme.com/j/1?utm_source=x")
    b = mk(apply_url="http://www.acme.com/j/1/")
    assert len(dedupe([a, b])) == 1


def test_does_not_merge_different_query_ids():
    # B2: distinct jobs on the same path (different job id) stay separate.
    a = mk(apply_url="https://boards.greenhouse.io/x/jobs?gh_jid=111", title="SWE")
    b = mk(apply_url="https://boards.greenhouse.io/x/jobs?gh_jid=222", title="Data")
    assert len(dedupe([a, b])) == 2


def test_does_not_merge_different_jobs_with_empty_url():
    a = mk(apply_url="", external_id="A", title="Engineer, Bangalore")
    b = mk(apply_url="", external_id="B", title="Engineer, Delhi")
    assert len(dedupe([a, b])) == 2


def test_dedupe_is_idempotent():
    items = [mk(apply_url="https://acme.com/j/1"),
             mk(apply_url="https://www.acme.com/j/1/"),
             mk(apply_url="https://acme.com/j/2")]
    once = dedupe(items)
    twice = dedupe(once)
    assert len(once) == len(twice) == 2


def test_dedupe_deterministic_keeps_richer_record():
    from datetime import datetime, timezone
    poor = mk(apply_url="https://acme.com/j/5")
    rich = mk(apply_url="https://acme.com/j/5",
              posted_date=datetime(2026, 7, 1, tzinfo=timezone.utc),
              salary_min=50000, description_text="x" * 500)
    out = dedupe([poor, rich])
    assert len(out) == 1 and out[0].salary_min == 50000
