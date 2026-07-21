# FAILURE RECOVERY

How the pipeline behaves under failure, and what an operator must do.

## Design principles
- **Stateless batch.** Each run is independent and idempotent. Recovery is
  usually "just run it again."
- **Isolation at two levels.** `runner.fetch_all` wraps each source; adapters
  wrap each record/page/slug. One failure never cascades.
- **Atomic outputs.** CSV via temp-file + `os.replace`; Sheets via idempotent
  upsert keyed on the apply link.

## Failure scenarios & handling
| Failure | What happens | Operator action |
|---|---|---|
| One source endpoint down (5xx/timeout) | Retried (exp backoff+jitter, bounded); if still failing, that source logs a warning and returns `[]`; other sources unaffected | None; investigate if persistent (RUNBOOK) |
| Permanent 4xx (404/403) | NOT retried; slug/page skipped, source continues | Fix the slug/URL if it should exist |
| 429 rate-limit | Honors `Retry-After`, else backoff; bounded retries | Lower `--limit-pages` / concurrency if frequent |
| Malformed record (bad JSON field, null nested) | That record skipped, logged; rest of source parsed | None |
| List/garbage response where object expected | Guarded; source returns `[]` | Re-inspect adapter if the API changed |
| One posting crashes enrichment | That posting dropped + logged; batch continues | None |
| Crash mid-CSV-write | Previous CSV intact (atomic rename); `.tmp` may remain | Delete the `.tmp` file |
| Crash mid-Sheets-write | Next run re-upserts idempotently; no duplicate rows | Re-run |
| Sheets token expired / missing (headless) | Fails fast with a clear message (no browser hang) | Re-auth (RUNBOOK) |
| Spreadsheet created but id not saved (rare) | Next run may create a second sheet | Set `--sheet-id`/`.<tier>_sheet_id` to the intended one |
| Whole run interrupted | No partial DB state exists; just re-run the window | Re-run same command |

## Chaos checks you can run
```bash
# Source that raises -> others survive:
python3 -m pytest tests/test_runner.py::test_one_failing_source_does_not_kill_others
# Retry policy under 429/5xx/transport:
python3 -m pytest tests/test_utils.py -k retry_or_429_or_500_or_transport
# Idempotent re-run (no duplicate sheet rows):
python3 -m pytest tests/test_sheets_writer.py::test_second_run_is_idempotent
```

## Known gaps (need building for true production)
- No dead-letter/replay queue: a source that fails ALL runs is just empty until
  fixed; there's no automatic backfill of the missed window.
- No persistent store: `discovered_at`/`last_seen_at`/status-history are not
  retained across runs (the sheet is the only state). Expiry/`status`
  transitions are best-effort per run.
- No alerting on source-health regression. Recommend wiring the warning logs to
  a monitor (see PRODUCTION_READINESS).
