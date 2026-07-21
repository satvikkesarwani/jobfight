"""Deterministic fake async HTTP layer for offline adapter tests.

Adapters go through pipelines.common.utils, which call `client.request(...)`,
so a FakeAsyncClient implementing `request` drives every adapter with no network.
"""
from __future__ import annotations

import json as _json
from typing import Any, Callable, List, Optional

import httpx


class FakeResponse:
    def __init__(self, status_code: int = 200, *, json_data: Any = None,
                 text: str = "", headers: Optional[dict] = None):
        self.status_code = status_code
        self._json = json_data
        self.text = text if text else (_json.dumps(json_data) if json_data is not None else "")
        self.headers = headers or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            req = httpx.Request("GET", "http://test.local")
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}", request=req, response=self)  # type: ignore[arg-type]

    def json(self) -> Any:
        if self._json is None:
            return _json.loads(self.text)  # invalid body raises (ValueError subclass)
        return self._json


class FakeAsyncClient:
    """`handler(method, url, params) -> FakeResponse`, or a fixed `response`, or
    a `sequence` of responses/exceptions yielded per call (to simulate retries)."""

    def __init__(self, *, handler: Optional[Callable] = None,
                 response: Optional[FakeResponse] = None,
                 sequence: Optional[List[Any]] = None):
        self._handler = handler
        self._response = response
        self._sequence = list(sequence) if sequence is not None else None
        self.calls: List[dict] = []

    async def request(self, method: str, url: str, *, params=None,
                      json=None, headers=None):
        self.calls.append({"method": method, "url": url, "params": params,
                           "headers": headers})
        if self._sequence is not None:
            item = self._sequence.pop(0) if self._sequence else FakeResponse(200, json_data={})
            if isinstance(item, Exception):
                raise item
            return item
        if self._handler is not None:
            return self._handler(method, url, params)
        return self._response or FakeResponse(200, json_data={})

    async def get(self, url: str, *, params=None, headers=None):
        return await self.request("GET", url, params=params, headers=headers)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False
