"""Live smoke tests — hit a FEW real public endpoints to confirm availability
and schema compatibility. DESELECTED by default (marked 'live').

Run explicitly:  python3 -m pytest -m live -q
These make a handful of requests, use short timeouts, do not paginate deeply,
and do not test any blocking-evasion technique. Only clean, public,
no-auth endpoints are exercised.
"""
import httpx
import pytest

from pipelines.common.config import Config
from pipelines.tier1a_remote.sources import remoteok, remotive
from pipelines.tier1b_ats.sources import greenhouse

pytestmark = [pytest.mark.live]


def _cfg(**extra) -> Config:
    c = Config(tier_name="live", per_source_page_limit=1, request_timeout=15.0,
               max_retries=1, extra=extra)
    c.resolve_dates()
    return c


async def _client():
    return httpx.AsyncClient(
        headers={"User-Agent": "fresher-job-aggregator/1.0 (smoke test)"},
        timeout=httpx.Timeout(15.0), follow_redirects=True)


async def test_remoteok_live_schema():
    async with await _client() as client:
        out = await remoteok.fetch(client, _cfg())
    assert out, "RemoteOK returned no postings"
    p = out[0]
    assert p.source == "remoteok" and p.title and p.apply_url  # attribution + basics


async def test_remotive_live_schema():
    async with await _client() as client:
        out = await remotive.fetch(client, _cfg())
    assert out
    assert out[0].source == "remotive" and out[0].apply_url


async def test_greenhouse_live_known_board():
    # Stripe's public Greenhouse board is a stable smoke target.
    async with await _client() as client:
        out = await greenhouse.fetch(client, _cfg(companies={"greenhouse": ["stripe"]}))
    assert out, "Greenhouse stripe board returned nothing"
    assert out[0].source == "greenhouse" and out[0].apply_url.startswith("http")
