# PRODUCTION READINESS

Honest assessment of what this system is, what was hardened, and what must be
built before it is a true always-on production **service**.

## What this system actually is
A **stateless batch pipeline**: `fetch → classify → enrich → dedup → CSV/Sheets`,
invoked per-run (CLI or cron). It is **not** a long-running service. There is no
database, queue, scheduler daemon, worker pool, or notification system. That is a
legitimate design for a personal/scheduled aggregator — but it means large parts
of a generic "productionize the service" rubric are **N/A by absence**, not by
test omission.

## Acceptance criteria (from the QA brief §21)
| Criterion | Status | Evidence |
|---|---|---|
| All adapters follow one contract | ✅ | test_adapter_contract (21 sources) |
| Invalid external data cannot crash the run | ✅ | contract + per-record try/except + list/garbage guards |
| One failing source cannot stop others | ✅ | test_runner isolation |
| Repeated runs are idempotent | ✅ | test_dedup, test_sheets_writer |
| Duplicate jobs handled correctly | ✅ | dedup_key canonical URL; B2 fixed |
| Duplicate notifications prevented | ➖ N/A | no notification component |
| Temp source failures don't expire valid jobs | ✅ | failures return `[]`, isolated; no destructive expiry |
| Timeouts + bounded retries | ✅ | 30s timeout; retries bounded; test_utils |
| 429 handled properly | ✅ | Retry-After honored; test_utils |
| Parsing failures visible in logs | ✅ | per-record/-source WARNINGs |
| Data-quality checks active | ✅ (tests) | test_data_quality metrics + thresholds |
| Database writes transactional | ➖ N/A | no database |
| Spreadsheet exports safe | ✅ | formula-injection neutralized; idempotent upsert |
| Security tests pass | ✅ | test_security (injection, traversal, token perms) |
| Core tests deterministic | ✅ | offline fakes; no network in default suite |
| Live tests isolated | ✅ | `-m live`, deselected by default |
| Health checks work | ⚠️ partial | source warnings only; no health endpoints |
| CI quality gates pass | ⚠️ not set up | see "Next steps" |
| Recovery procedures documented | ✅ | FAILURE_RECOVERY.md, RUNBOOK.md |

## Bugs fixed this pass (all had reproduced evidence, all now regression-tested)
Security: **CSV/Sheets formula injection** (B1). Correctness: dedup over-merge
(B2), sheet-upsert non-idempotency on empty apply URL (B3), work_mode default
(B4), senior-vs-fresher labels (B5), India "ist" false-positive (B6), salary
inverted/0/str + naive-datetime crashes (B13), greenhouse date + internshala
salary (B14), experience-range/graphic/batch (B15). Resilience: himalayas/
arbeitnow page-loss (B7), 8+ adapters crash on list-shaped JSON (B8), null nested
field drops record (B9), parse_date OSError (B10), enrich not isolated (B11),
retry-on-permanent-4xx + linear-no-jitter backoff (B12). Hardening: token perms,
tier_name traversal, headless-auth hang (B16).

## Readiness scores
- **As a personal / cron-scheduled batch aggregator to Google Sheets: 82/100.**
  Correctness, safety, idempotency, and isolation are solid and tested.
- **As an always-on multi-worker production service (the full §1–21 rubric): ~55/100.**
  Whole subsystems (persistence, scheduler, queue, workers, notifications,
  metrics/health endpoints, CI) are not built.

## Go / No-Go
- ✅ **GO** for: running these pipelines on a schedule (cron / the repo's
  `schedule` tooling) writing to Google Sheets/CSV for personal or small-team job
  discovery. It is safe, idempotent, and fault-isolated.
- ⛔ **NO-GO** for: a continuously-running, horizontally-scaled service with
  alerting and SLAs — until the gaps below are built.

## Next steps to close the service gap (prioritized)
1. **Persistence** (SQLite/Postgres): store jobs with `discovered_at`,
   `last_seen_at`, `status` history; enables true expiry, "new since last run",
   and load testing. Add unique index on `dedup_key`; upsert transactionally.
2. **Observability**: emit the per-run structured metrics already logged
   (jobs_fetched/parsed/rejected/new/updated/duplicates/duration) to a metrics
   sink; add `/health` for API/DB/source-adapter checks; alert on source-success
   regression.
3. **Scheduling & ret/replay**: wrap runs in the `schedule` cloud-agent tooling
   or cron; add a dead-letter/backfill for windows a source missed.
4. **CI gates**: GitHub Actions running ruff + pytest (offline) + coverage +
   bandit + pip-audit on every PR; live smoke on a separate cron.
5. **Google API robustness**: wrap Sheets `batchUpdate/append` in the same
   retry-with-backoff used for source fetches (chunking is already in place).
6. **Notifications** (if desired): dedupe alerts on `dedup_key` + a sent-state
   table.
