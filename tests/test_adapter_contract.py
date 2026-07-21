"""Adapter contract: every source is an async (client, cfg) -> list[Posting]
that never crashes on empty / list-shaped / malformed responses (offline)."""
import inspect

import pytest

from fakes import FakeAsyncClient, FakeResponse
from pipelines.common import utils
from pipelines.common.models import Posting

from pipelines.tier1a_remote.sources import REGISTRY as R1A
from pipelines.tier1a_remote.config import default_config as cfg1a
from pipelines.tier1b_ats.sources import REGISTRY as R1B
from pipelines.tier1b_ats.config import default_config as cfg1b
from pipelines.tier1c_gov.sources import REGISTRY as R1C
from pipelines.tier1c_gov.config import default_config as cfg1c
from pipelines.tier2_india.sources import REGISTRY as R2
from pipelines.tier2_india.config import default_config as cfg2

pytestmark = pytest.mark.contract

REGISTRIES = {"1a": (R1A, cfg1a), "1b": (R1B, cfg1b), "1c": (R1C, cfg1c),
              "2": (R2, cfg2)}

ALL_SOURCES = [(tier, name, fn, cfg_factory)
               for tier, (reg, cfg_factory) in REGISTRIES.items()
               for name, fn in reg.items()]


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(utils.asyncio, "sleep", _noop)


def _small_cfg(cfg_factory):
    cfg = cfg_factory()
    cfg.per_source_page_limit = 1
    cfg.resolve_dates()
    return cfg


def test_every_source_is_async_callable():
    for tier, name, fn, _ in ALL_SOURCES:
        assert inspect.iscoroutinefunction(fn), f"{tier}:{name} not async"


@pytest.mark.parametrize("tier,name,fn,cfg_factory", ALL_SOURCES,
                         ids=[f"{t}:{n}" for t, n, _, _ in ALL_SOURCES])
async def test_empty_response_yields_empty_list(tier, name, fn, cfg_factory):
    client = FakeAsyncClient(handler=lambda m, u, p: FakeResponse(200, json_data={}, text=""))
    out = await fn(client, _small_cfg(cfg_factory))
    assert isinstance(out, list)
    assert all(isinstance(p, Posting) for p in out)


@pytest.mark.parametrize("tier,name,fn,cfg_factory", ALL_SOURCES,
                         ids=[f"{t}:{n}" for t, n, _, _ in ALL_SOURCES])
async def test_list_shaped_response_does_not_crash(tier, name, fn, cfg_factory):
    # B8: a JSON array where an object was expected must not crash the adapter.
    client = FakeAsyncClient(handler=lambda m, u, p: FakeResponse(200, json_data=[1, 2, 3]))
    out = await fn(client, _small_cfg(cfg_factory))
    assert isinstance(out, list)


@pytest.mark.parametrize("tier,name,fn,cfg_factory", ALL_SOURCES,
                         ids=[f"{t}:{n}" for t, n, _, _ in ALL_SOURCES])
async def test_garbage_html_does_not_crash(tier, name, fn, cfg_factory):
    client = FakeAsyncClient(handler=lambda m, u, p: FakeResponse(
        200, text="<html><body><div>not the expected markup</div></body></html>"))
    out = await fn(client, _small_cfg(cfg_factory))
    assert isinstance(out, list)
