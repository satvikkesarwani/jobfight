"""Shared pipeline orchestrator + CLI, reused by every tier.

A tier calls `runner.main(REGISTRY, default_config, description)`; everything
below (fetch -> date filter -> enrich -> fresher filter -> dedupe -> CSV/Sheet)
is identical across tiers so output stays consistent.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable, Dict, List, Optional

import httpx

from .config import OUTPUT_COLUMNS, Config
from .dedup import dedupe
from .enrich import enrich, row_as_list, to_row
from .models import Posting

log = logging.getLogger("pipelines")

SourceFn = Callable[[httpx.AsyncClient, Config], Awaitable[List[Posting]]]
Registry = Dict[str, SourceFn]


# --------------------------------------------------------------------------- #
# Steps
# --------------------------------------------------------------------------- #
async def fetch_all(cfg: Config, registry: Registry) -> List[Posting]:
    headers = {"User-Agent": cfg.user_agent, "Accept": "application/json, text/xml, */*"}
    limits = httpx.Limits(max_connections=cfg.concurrency,
                          max_keepalive_connections=cfg.concurrency)
    timeout = httpx.Timeout(cfg.request_timeout)
    async with httpx.AsyncClient(headers=headers, timeout=timeout, limits=limits,
                                 follow_redirects=True) as client:

        async def run_source(key: str) -> List[Posting]:
            fn = registry.get(key)
            if fn is None:
                log.warning("unknown source '%s' — skipping", key)
                return []
            try:
                return await fn(client, cfg)
            except Exception as exc:  # noqa: BLE001 — isolate source failures
                log.error("source '%s' failed entirely: %s", key, exc)
                return []

        results = await asyncio.gather(*(run_source(k) for k in cfg.enabled_sources))

    postings: List[Posting] = []
    for group in results:
        postings.extend(group)
    log.info("fetched %d raw postings from %d sources", len(postings),
             len(cfg.enabled_sources))
    return postings


def _in_range(p: Posting, cfg: Config) -> bool:
    if p.posted_date is None:
        return cfg.include_undated
    return cfg.start_date <= p.posted_date.date() <= cfg.end_date


def process(postings: List[Posting], cfg: Config) -> List[Posting]:
    cfg.resolve_dates()  # idempotent; guards direct process() calls
    kept: List[Posting] = []
    enrich_failures = 0
    for p in postings:
        if not _in_range(p, cfg):
            continue
        try:
            enrich(p, cfg)
        except Exception as exc:  # noqa: BLE001 — one bad posting must not kill the batch
            enrich_failures += 1
            log.warning("enrich failed for %s/%s (%r): %s — skipping",
                        p.source, p.external_id, (p.title or "")[:60], exc)
            continue
        if cfg.keep_only_fresher and not p.is_fresher:
            continue
        kept.append(p)
    kept = dedupe(kept)
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    kept.sort(key=lambda x: x.posted_date or oldest, reverse=True)
    if enrich_failures:
        log.warning("%d postings dropped due to enrich errors", enrich_failures)
    log.info("kept %d fresher postings after filtering + dedupe", len(kept))
    return kept


def write_csv(postings: List[Posting], cfg: Config) -> None:
    # Write to a temp file then atomically replace, so a crash mid-write never
    # truncates the previous good CSV.
    tmp = cfg.csv_path.with_suffix(cfg.csv_path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(OUTPUT_COLUMNS)
        for p in postings:
            writer.writerow(row_as_list(to_row(p, is_new=False), OUTPUT_COLUMNS))
    os.replace(tmp, cfg.csv_path)
    log.info("wrote CSV -> %s (%d rows)", cfg.csv_path, len(postings))
    print(f"[csv] {len(postings)} rows -> {cfg.csv_path}")


def write_sheet(postings: List[Posting], cfg: Config) -> None:
    from . import sheets_writer  # lazy: --no-sheets needs no Google libs
    num_new, num_updated = sheets_writer.write(postings, cfg, OUTPUT_COLUMNS)
    print(f"[sheets] {num_new} new, {num_updated} updated")


def write_db(postings: List[Posting], cfg: Config, observed_sources) -> None:
    # Best-effort + isolated: a DB failure must never break the run or the sheet.
    try:
        from . import db_writer
        n_new, n_upd, n_exp = db_writer.write(postings, cfg, observed_sources)
        print(f"[db] {n_new} new, {n_upd} updated, {n_exp} expired -> {cfg.db_path}")
    except Exception as exc:  # noqa: BLE001
        log.error("db write failed (run continues): %s", exc)
        print(f"[db] FAILED (run continues): {exc}")


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
async def run(cfg: Config, registry: Registry) -> List[Posting]:
    cfg.resolve_dates()
    log.info("[%s] date window: %s -> %s", cfg.tier_name, cfg.start_date, cfg.end_date)
    raw = await fetch_all(cfg, registry)
    # Sources that actually produced any posting this run — used to scope expiry
    # so a failed/empty source never expires its jobs.
    observed_sources = {p.source for p in raw}
    kept = process(raw, cfg)
    if cfg.write_csv:
        write_csv(kept, cfg)
    if cfg.write_db:
        write_db(kept, cfg, observed_sources)
    if cfg.write_sheet:
        write_sheet(kept, cfg)
    return kept


def _parse_date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def apply_cli(cfg: Config, args: argparse.Namespace) -> Config:
    if args.start:
        cfg.start_date = _parse_date(args.start)
    if args.end:
        cfg.end_date = _parse_date(args.end)
    if args.lookback_days is not None:
        cfg.lookback_days = args.lookback_days
    if args.sources:
        cfg.enabled_sources = tuple(s.strip() for s in args.sources.split(",") if s.strip())
    if args.limit_pages is not None:
        cfg.per_source_page_limit = args.limit_pages
    if args.sheet_id:
        cfg.spreadsheet_id = args.sheet_id
    cfg.write_sheet = not args.no_sheets
    cfg.write_csv = not args.no_csv
    cfg.write_db = not args.no_db
    if args.db_path:
        cfg.db_path = Path(args.db_path)
    if args.include_all:
        cfg.keep_only_fresher = False
    return cfg


def build_arg_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--start", help="start date YYYY-MM-DD (inclusive)")
    parser.add_argument("--end", help="end date YYYY-MM-DD (inclusive)")
    parser.add_argument("--lookback-days", type=int, default=None,
                        help="used when --start not given (default 30)")
    parser.add_argument("--sources", help="comma-separated subset of sources")
    parser.add_argument("--limit-pages", type=int, default=None,
                        help="max paginated requests per source")
    parser.add_argument("--sheet-id", help="write to this spreadsheet id")
    parser.add_argument("--no-sheets", action="store_true", help="skip Google Sheet output")
    parser.add_argument("--no-csv", action="store_true", help="skip CSV output")
    parser.add_argument("--no-db", action="store_true", help="skip database write")
    parser.add_argument("--db-path", help="override the shared DB path")
    parser.add_argument("--include-all", action="store_true",
                        help="do NOT restrict to freshers (debug)")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(registry: Registry,
         default_config: Callable[[], Config],
         description: str,
         argv: Optional[List[str]] = None) -> None:
    parser = build_arg_parser(description)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not args.verbose:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
    cfg = apply_cli(default_config(), args)
    kept = asyncio.run(run(cfg, registry))
    print(f"\nDone [{cfg.tier_name}]. {len(kept)} fresher postings in window "
          f"{cfg.start_date} .. {cfg.end_date}.")
