# SOURCE ADAPTERS

Every adapter is `async fetch(client, cfg) -> list[Posting]` registered in its
tier's `sources/__init__.py::REGISTRY`. Shared logic (classify, enrich, dedup,
sheets, HTTP retries) lives in `pipelines/common/`. All adapters normalize into
the single `Posting` model (`pipelines/common/models.py`) and the fixed
20-column output.

## Contract (enforced by tests/test_adapter_contract.py)
1. `fetch` is an async callable taking `(client, cfg)`.
2. Returns a `list[Posting]` — never raises on empty, list-shaped, or garbage
   responses (per-record and per-page/slug `try/except`).
3. One malformed record is skipped, not fatal.
4. HTTP-level failures are isolated by `runner.fetch_all` (one source failing
   never stops the others).

## Tiers & sources
| Tier | Legal | Sources | Shape | Auth |
|---|---|---|---|---|
| 1a_remote | ✅ clean | remoteok, remotive, jobicy, himalayas, arbeitnow, weworkremotely | public JSON/RSS | none |
| 1b_ats | ✅ clean | greenhouse, lever, ashby, workable, smartrecruiters, recruitee, personio | public per-company JSON/XML | none (needs slugs) |
| 1c_gov | ✅ clean | themuse, usajobs, adzuna | public/official API | themuse none; usajobs+adzuna free env keys |
| 2_india | ✅ clean | internshala, unstop, freshersworld, hn_whoishiring | HTML + public JSON | none |
| 3_linkedin | ⚠️ **ToS-gray** | linkedin (guest endpoint) | public HTML | none; personal use only |

## Field-mapping notes (post-hardening)
- **greenhouse** — `posted_date` uses `first_published` (falls back to
  `updated_at`); null nested `location.name` is coerced to `""`.
- **lever** — response is a JSON list; guarded with `isinstance(data, list)`.
- **unstop** — currency maps FontAwesome icons AND ISO codes; unknown → `""`
  (not silently `₹`); salary strings like `"90,000"` coerced via `_num`.
- **internshala** — doubled mobile+desktop salary markup de-duplicated; card
  experience ("1 year(s)", "No experience required") fed to the classifier;
  `external_id` falls back to a title+company hash if the card has no id.
- **remoteok / remotive** — retain `source` and a source link (attribution).
- **All paginated JSON adapters** — a transient page error `break`s and keeps
  already-collected pages; a non-dict response is guarded before `.get`.

## Adding a source
1. Create `pipelines/<tier>/sources/<name>.py` with `async fetch(client, cfg)`.
2. Populate `Posting` fields; set `remote_flag=True` only if genuinely remote.
3. Wrap per-record parsing in `try/except` (skip bad records).
4. Register in the tier `REGISTRY` and add to `ENABLED_SOURCES` in the tier config.
5. Add a fixture-based parser test in `tests/test_source_parsers.py`.

## Politeness
Per-request timeout (30s default), exponential backoff + jitter, `Retry-After`
honored, permanent 4xx not retried. HTML tiers (2, 3) run low concurrency, small
page caps, desktop UA, no login, no detail-page fanout. Tier 3 additionally
enforces a per-request delay. No CAPTCHA/proxy/account-rotation evasion is used
anywhere.
