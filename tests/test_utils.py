"""utils: date parsing, relative dates, html cleaning, and HTTP retry policy.
Covers bugs B10 (parse_date OSError), B12 (retry policy), B16 (relative dates)."""
import httpx
import pytest

from pipelines.common import utils
from fakes import FakeAsyncClient, FakeResponse


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(utils.asyncio, "sleep", _noop)


# ------------------------------- parse_date ------------------------------- #
def test_parse_date_iso_naive_becomes_utc():
    dt = utils.parse_date("2026-07-01")
    assert dt is not None and dt.tzinfo is not None and dt.year == 2026


def test_parse_date_epoch_seconds_and_ms_agree():
    s = utils.parse_date(1751328000)
    ms = utils.parse_date(1751328000000)
    assert s == ms


def test_parse_date_huge_epoch_returns_none_not_crash():
    # B10: a 20-digit id mistaken for a timestamp used to raise OSError.
    assert utils.parse_date(99999999999999999999) is None


@pytest.mark.parametrize("bad", [None, "", "not a date", float("inf")])
def test_parse_date_bad_input_returns_none(bad):
    assert utils.parse_date(bad) is None


# --------------------------- parse_relative_date -------------------------- #
@pytest.mark.parametrize("text", ["6 days ago", "Today", "Just now", "Yesterday",
                                  "3 weeks ago", "1 month ago", "a month ago",
                                  "an hour ago", "Few hours ago"])
def test_parse_relative_date_recognized(text):
    assert utils.parse_relative_date(text) is not None


@pytest.mark.parametrize("text", [None, "", "banana", "sometime"])
def test_parse_relative_date_unrecognized(text):
    assert utils.parse_relative_date(text) is None


def test_relative_days_ordering():
    a = utils.parse_relative_date("1 day ago")
    b = utils.parse_relative_date("10 days ago")
    assert a > b  # 1 day ago is more recent than 10 days ago


# ------------------------------- clean_html ------------------------------- #
def test_clean_html_strips_tags_and_scripts():
    out = utils.clean_html("<p>Hello <script>alert(1)</script><b>World</b></p>")
    assert "alert" not in out
    assert "Hello" in out and "World" in out


def test_clean_html_none_and_empty():
    assert utils.clean_html(None) == ""
    assert utils.clean_html("") == ""


# ----------------------------- retry policy ------------------------------- #
async def test_permanent_404_not_retried():
    # B12: permanent 4xx must NOT be retried.
    client = FakeAsyncClient(sequence=[FakeResponse(404)])
    with pytest.raises(httpx.HTTPStatusError):
        await utils.fetch_json(client, "http://x", max_retries=3, backoff=0.01)
    assert len(client.calls) == 1


async def test_429_is_retried_then_succeeds():
    client = FakeAsyncClient(sequence=[FakeResponse(429),
                                       FakeResponse(200, json_data={"ok": 1})])
    out = await utils.fetch_json(client, "http://x", max_retries=3, backoff=0.01)
    assert out == {"ok": 1}
    assert len(client.calls) == 2


async def test_500_retried_until_max_then_raises():
    client = FakeAsyncClient(sequence=[FakeResponse(500)] * 3)
    with pytest.raises(httpx.HTTPStatusError):
        await utils.fetch_json(client, "http://x", max_retries=3, backoff=0.01)
    assert len(client.calls) == 3


async def test_transport_error_is_retried():
    client = FakeAsyncClient(sequence=[httpx.ConnectError("boom"),
                                       FakeResponse(200, json_data={"ok": 1})])
    out = await utils.fetch_json(client, "http://x", max_retries=3, backoff=0.01)
    assert out == {"ok": 1}
    assert len(client.calls) == 2


async def test_malformed_json_not_retried():
    # B12: a stable-but-bad JSON body would be identical on retry -> don't retry.
    client = FakeAsyncClient(sequence=[FakeResponse(200, text="<<not json>>")])
    with pytest.raises(ValueError):
        await utils.fetch_json(client, "http://x", max_retries=3, backoff=0.01)
    assert len(client.calls) == 1


def test_retry_after_header_parsed():
    req = httpx.Request("GET", "http://x")
    resp = FakeResponse(429, headers={"Retry-After": "12"})
    exc = httpx.HTTPStatusError("429", request=req, response=resp)  # type: ignore[arg-type]
    assert utils._retry_after_seconds(exc) == 12.0
