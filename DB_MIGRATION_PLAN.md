# DB Persistence Layer — Migration Plan

**Goal:** every scraping pipeline persists scraped jobs (with dates + dedup +
first-seen/last-seen) into a database. The mailer then queries the DB (e.g.
"new in the last 24h"), filters by each subscriber's requirements, and sends —
with per-user "never send the same job twice" memory. This replaces reading the
Google Sheet and the `personalized_mail.txt` cooldown file.

**Status:** PLAN ONLY. No code changed. Phased so the Google Sheet stays a live
safety net until cutover; every phase is revertible by one flag.

---

## 0. Headline decisions (the ones that matter)

| Decision | Recommendation | Why |
|---|---|---|
| **Engine** | **SQLite** (WAL mode), single file `data/jobfight.db`. Move to Postgres later. | Scale is trivial for SQLite (100k+ rows fine); tiers already run **sequentially** (one writer); zero ops; stdlib `sqlite3` = **no new dependency**; FTS5 + JSON1 built in. |
| **Job identity (the #1 thing to get right)** | Reuse **`Posting.dedup_key()` verbatim** as the `UNIQUE` key. | Every guarantee (no dup rows, "new since last run", per-user dedup, sheet↔DB reconciliation) rests on this. Do NOT invent a new key. |
| **"Last 24h" means** | **`first_seen_at`** (when the job first entered *our* DB). | `posted_at` is often missing/re-stamped; `last_seen_at` re-selects the whole corpus daily. `first_seen_at` = truly "new to us / new to the user". |
| **Two independent guards** | **Cooldown** (≤1 email / 24h per person) **+ per-job dedup** (`sends` table: never re-show a job to a person). | Different questions; both needed. Cooldown alone re-sends yesterday's still-open jobs; dedup alone could email 5×/hour. |
| **Sheet role** | Becomes a **derived export** (human-readable mirror), no longer the source of truth. Kept alive until Phase 3. | It's a lossy read model today; DB becomes authoritative. |
| **Relevance logic** | **Unchanged.** Coarse filter in SQL, `rank`/`role_matches`/`score` run in Python over the small result set. | Keeps the proven, tested matching identical; avoids forking logic into SQL. |
| **Postgres switch when** | concurrent writers, multi-host, or a web app appears. | `db.py` is a thin façade so it's a swap, not a rewrite. |

---

## 1. Schema (SQLite, WAL)

Pragmas on every connect: `journal_mode=WAL`, `synchronous=NORMAL`,
`foreign_keys=ON`, `busy_timeout=30000`.

### `jobs` — one row per canonical job
Key columns (mapped to today's `Posting`/`enrich` fields):
- `dedup_key TEXT UNIQUE` = `Posting.dedup_key()` — **the identity**
- `content_hash TEXT` — sha256(title|company|location|desc|salary) for change detection
- descriptive: `source, external_id, title, normalized_title, company, apply_url` (canonical), `source_job_url`
- location: `location_raw, region_raw, city, country, remote_flag, remote_type`
- classification: `role_category, opportunity_type, experience_required, seniority, required_skills (JSON), is_fresher, india_eligible, graduation_batch`
- comp: `salary_min, salary_max, salary_currency, salary_period, salary_raw`
- content: `description, tags (JSON)`
- dates (ISO-8601 UTC `…Z`): `posted_at, deadline`
- **lifecycle: `status ('active'|'expired'|'closed'), first_seen_at, last_seen_at, discovered_at, last_verified_at, expires_at`**
- audit: `raw_json, created_at, updated_at`

### `job_sources` — every board sighting (preserve provenance)
`(id, job_id FK, source, external_id, source_job_url, apply_url, posted_at, first_seen_at, last_seen_at, raw_json)`, `UNIQUE(source, external_id)`. Keeps the fact a job appeared on Greenhouse *and* LinkedIn (today `dedupe()` throws the losers away).

### `subscribers` — replaces `personalized_mail.txt`
`(id, email UNIQUE COLLATE NOCASE, name, roles (JSON), location (JSON), boost_aiml, strict, top_n=20, cooldown_hours=24, last_sent_at, active, created_at, updated_at)`. Per-subscriber `boost_aiml` means the AI/ML cohort is just `boost_aiml=1` rows — no separate batch file.

### `sends` — per-user job dedup + cooldown source of truth
`(id, subscriber_id FK, job_id FK, sent_at, channel, status, batch_id, subject, + snapshot: job_title/company/apply_url)`, **`UNIQUE(subscriber_id, job_id)`**. Snapshot survives job pruning.

### Indexes
```
UNIQUE(jobs.dedup_key)                                   -- upsert
idx_jobs_active_firstseen ON jobs(first_seen_at) WHERE status='active'   -- the mailer window
idx_jobs_filter ON jobs(status, role_category, is_fresher, india_eligible, first_seen_at)
idx_sends_sub_job ON sends(subscriber_id, job_id)        -- anti-join
idx_sends_sub_sent ON sends(subscriber_id, sent_at)      -- cooldown
idx_job_sources_job ON job_sources(job_id)
-- Optional FTS5 (jobs_fts on title/company/skills) — only if Python matching ever gets slow.
```

---

## 2. Write path (ingestion)

- New `pipelines/common/db.py` — `connect(cfg)`, `init_schema`, `transaction()` (BEGIN IMMEDIATE → commit/rollback).
- New `pipelines/common/db_writer.py` — `write(postings, cfg, observed_sources) -> (new, updated, expired)`:
  - **Upsert** `INSERT … ON CONFLICT(dedup_key) DO UPDATE`: insert sets `first_seen=last_seen=discovered=now, status='active'`; conflict bumps `last_seen/last_verified`, refreshes volatile fields, **keeps `first_seen`**, resurrects `expired→active`. `executemany` the whole batch in **one transaction** (37k rows = one fsync under WAL).
  - **`job_sources`** upsert keyed `(source, external_id)` — extra board refs without duplicating the job.
  - **Expiry** (crash-safe, isolation-aware): `UPDATE jobs SET status='expired' WHERE status='active' AND source IN (observed_sources) AND last_seen_at < now-Ndays`. Two guards: (1) only sources actually observed this run — a **failed source that returned `[]` never expires its jobs**; (2) an N-day grace window so a flaky partial fetch doesn't kill missed rows.
- **`runner.run()`**: compute `observed_sources = {p.source for p in raw}`; add `if cfg.write_db: write_db(kept, cfg, observed_sources)`. DB write is **best-effort/isolated** — a DB failure logs a warning and never breaks the run or the sheet write.
- Map `Posting → row` with a **dedicated `posting_to_db_row`** (NOT `to_row`, which emits stale display strings like "🔥 Today"). Store raw typed values + `raw_json = asdict(p)`.

## 3. Query / send path

- New `pipelines/common/db_query.py`: coarse SQL gate → Python ranking.
  - `unsent_recent_jobs(conn, sub_id, since_hours=24)` = window on `first_seen_at` + `is_fresher=1` + `india_eligible IN ('Yes','Maybe')` + `status='active'` + `apply_url LIKE 'http%'` + **`NOT EXISTS` in `sends`** (per-job dedup).
  - `match_for_subscriber(...)` shapes rows into the **exact `(rows, idx)` contract the mailer already consumes** (column names = `OUTPUT_COLUMNS`, plus a trailing `__id` the renderer ignores), then calls the existing `rank(...)`. Ranking/render/send code is **untouched**.
  - `record_sends(sub_id, job_ids, ts)` + `update_last_sent(sub_id, ts)` after a successful send (send → then record, in one txn; crash worst-case = a few repeat cards, never a phantom-sent job).
- **Empty result → skip** (nothing *new* for that person today — don't send an empty email).
- `tools/jobfight_mailer.py`: replace `load_rows(sheet)`/`parse_subscribers`/`_last_sent_for` with `db_query` calls; **keep all CLI flags, `rank`, `render`, `send_smtp`, cooldown**. New flags `--db-path`, `--since-hours` (default 24). Optionally extract `role_matches/score/rank/_terms/_AIML_RE/ROLE_HINTS` into `pipelines/common/relevance.py` so both mailer and `db_query` share one copy.

---

## 4. Phased rollout (each revertible)

| Phase | What | Exit criteria | Rollback |
|---|---|---|---|
| **0 — DB layer, no behavior change** | `db.py` + schema + idempotent `init_schema`; `Config` gets `db_path`, `write_db=False`. Nothing calls it. | migrate twice = no-op; full 212-test suite still green; DB unit tests pass on temp SQLite. | delete `db.py` (unreferenced). |
| **1 — DUAL-WRITE** | pipelines write **DB and Sheet**. `write_db=True` in `run_all.sh`. DB failure isolated. | DB `dedup_key` set matches sheet's apply-link set (± the known URL-less delta); re-run = no dup rows, `last_seen` bumped; forced DB error → run still completes + sheet written. | `--no-db`. Sheet untouched. |
| **2 — Mailer reads DB (flag) + compare** | `--source=db\|sheet` (default sheet); `--compare` diffs DB vs sheet `picks` per subscriber, no send. | DB picks match sheet picks for ≥ agreed threshold; every divergence explained. | default stays `sheet`. |
| **3 — Cutover** | mailer default `db`; Sheet = optional export; `personalized_mail.txt → subscribers` (one-time importer, file kept as backup 1 cycle). | full send reads DB, records `last_sent` in DB, cooldown matches old behavior, no double-send; sheet can be disabled. | flip default to `sheet`; file resumes. |
| **4 — Dedup + expiry + retention** | `sends` per-job dedup live; job expiry by `last_seen`; nightly `db_maintenance.py` (checkpoint, expire, prune, VACUUM). | same job→same user twice = sent once; expiry marks stale w/o deleting audit; maintenance reclaims space. | feature-flag each off. |

**Effort:** ~7–10 focused engineer-days, dominated by verification (Phase 2 compare is the highest-risk correctness step). Phases 0–1 can start immediately (dead-path until wired).

---

## 5. Files added / changed

**Add:** `pipelines/common/db.py`, `pipelines/common/db_writer.py`, `pipelines/common/db_query.py`, (optional) `pipelines/common/relevance.py`, `tools/db_maintenance.py`, tests (`test_db.py`, `test_db_writepath.py`, `test_db_query.py`, `test_db_integration.py`, `test_migrations.py`), `conftest.py` `db` fixture.
**Change:** `pipelines/common/runner.py` (write_db fan-out + `--no-db`/`--db-path`), `pipelines/common/config.py` (`write_db`, `db_path`, `expiry_grace_days`, `db_busy_timeout`), `tools/jobfight_mailer.py` (DB query path), `tools/run_all.sh` (surface `[db]` line), `.gitignore` (ignore `data/*.db*`), docs (RUNBOOK / FAILURE_RECOVERY / PRODUCTION_READINESS).
**No change:** all tier configs/adapters (inherit DB defaults); `requirements.txt` (sqlite3 stdlib).

---

## 6. Ops, safety, risks

- **WAL** = mailer can read while a tier writes; **one transaction per batch** = crash rolls back cleanly (DB analog of atomic CSV). **Backup:** nightly `sqlite3 .backup` (hot copy) + Sheet as rebuild source through Phase 3. `data/jobfight.db` **git-ignored**, owner-only perms (holds subscriber emails). **Retention:** grace-expire at 14d, hard-prune expired at 90d, periodic `VACUUM`. **Size:** ~1–3 KB/row → ~100–300 MB at 100k jobs (trivial for SQLite).
- **Top risks:** (a) window semantics change *which* jobs go out vs the sheet — surface in Phase-2 compare, get sign-off; (b) naive/aware datetime at the 24h boundary — store UTC-aware, boundary tests; (c) subscriber-migration double-send — keep file backup + parity test; (d) formula-injection must survive the DB round-trip — security test.

---

## 7. Decisions I need from you before building

1. **"Last 24h" = `first_seen_at`** (new-to-us)? *(recommended)* — or posted-date?
2. **Per-job dedup = never re-send the same job to a person, ever** *(recommended)* — or allow re-send after a long gap (e.g. deadline approaching)?
3. **Retention:** grace-expire 14d, hard-prune 90d — OK?
4. **`required_skills`/`tags` → JSON arrays** in the DB *(recommended)* — or keep as strings?
5. **Start now?** I'd begin with **Phase 0 + Phase 1 (dual-write)** — zero risk, Sheet untouched, DB silently backfills. Green-light?
