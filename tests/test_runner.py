"""Runner: source isolation, enrich isolation, date filter, atomic CSV write.
Covers B11 (enrich isolation) + source-isolation + CSV injection reaching disk."""
import csv

import pytest

from pipelines.common import runner
from pipelines.common.config import OUTPUT_COLUMNS, Config
from pipelines.common.models import Posting

pytestmark = pytest.mark.resilience


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Software Intern", company="C",
                apply_url="https://c.com/1", fresher_site=True)
    base.update(kw)
    return Posting(**base)


async def test_one_failing_source_does_not_kill_others():
    async def good(client, cfg):
        return [mk(external_id="g")]

    async def bad(client, cfg):
        raise RuntimeError("boom")

    cfg = Config(tier_name="t", enabled_sources=("good", "bad"))
    cfg.resolve_dates()
    out = await runner.fetch_all(cfg, {"good": good, "bad": bad})
    assert [p.external_id for p in out] == ["g"]  # good survived, bad isolated


def test_enrich_failure_isolated(monkeypatch):
    # B11: a single posting that blows up enrich must not drop the whole batch.
    real = runner.enrich

    def flaky(p, cfg):
        if p.external_id == "bad":
            raise ValueError("kaboom")
        return real(p, cfg)

    monkeypatch.setattr(runner, "enrich", flaky)
    cfg = Config(tier_name="t")
    cfg.resolve_dates()
    kept = runner.process([mk(external_id="ok"), mk(external_id="bad")], cfg)
    assert [p.external_id for p in kept] == ["ok"]


def test_in_range_filters_by_date():
    from datetime import datetime, timezone
    cfg = Config(tier_name="t")
    cfg.resolve_dates()
    inside = mk(posted_date=cfg.end_date and datetime.combine(
        cfg.end_date, datetime.min.time(), tzinfo=timezone.utc))
    old = mk(posted_date=datetime(2000, 1, 1, tzinfo=timezone.utc))
    assert runner._in_range(inside, cfg) is True
    assert runner._in_range(old, cfg) is False


def test_undated_kept_when_configured():
    cfg = Config(tier_name="t", include_undated=True)
    cfg.resolve_dates()
    assert runner._in_range(mk(posted_date=None), cfg) is True


def test_write_csv_atomic_and_sanitized(tmp_path):
    cfg = Config(tier_name="t")
    cfg.csv_path = tmp_path / "out.csv"
    cfg.resolve_dates()
    p = mk(company="=HYPERLINK(\"evil\")")
    runner.enrich(p, cfg)
    runner.write_csv([p], cfg)
    assert cfg.csv_path.exists()
    assert not (tmp_path / "out.csv.tmp").exists()  # temp cleaned up
    rows = list(csv.reader(cfg.csv_path.open(encoding="utf-8")))
    assert rows[0] == OUTPUT_COLUMNS
    company = rows[1][OUTPUT_COLUMNS.index("Company")]
    assert company.startswith("'")  # formula neutralized on disk
