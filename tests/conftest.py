"""Shared pytest fixtures. The fake HTTP layer lives in tests/fakes.py."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from fakes import FakeAsyncClient, FakeResponse  # noqa: F401  (re-exported for tests)

from pipelines.common.config import Config
from pipelines.common.models import Posting


@pytest.fixture
def cfg() -> Config:
    c = Config(tier_name="test_tier")
    c.resolve_dates()
    return c


@pytest.fixture
def make_posting():
    def _make(**kw) -> Posting:
        base = dict(source="test", external_id="1", title="Software Engineer",
                    company="Acme", apply_url="https://acme.com/jobs/1")
        base.update(kw)
        return Posting(**base)
    return _make


def utc(y, m, d) -> datetime:
    return datetime(y, m, d, tzinfo=timezone.utc)
