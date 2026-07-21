"""Base types for source adapters.

Each adapter is an async callable: fetch(client, cfg) -> list[Posting].
It should be self-contained and must NOT raise for a single bad record —
skip and continue, so one malformed posting never kills a whole source.
"""
from __future__ import annotations

import logging
from typing import Awaitable, Callable, List

import httpx

from ...common.config import Config
from ...common.models import Posting

log = logging.getLogger("tier1a")

SourceFn = Callable[[httpx.AsyncClient, Config], Awaitable[List[Posting]]]
