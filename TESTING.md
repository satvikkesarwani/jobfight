# TESTING

Deterministic, offline test suite for the fresher-job pipelines. No test in the
default suite touches the network; live checks are opt-in.

## Install
```bash
python3 -m pip install -r requirements-dev.txt
```

## Run
```bash
python3 -m pytest                    # full offline suite (live tests excluded)
python3 -m pytest -m security        # only security tests
python3 -m pytest -m idempotency     # dedup / sheet-upsert idempotency
python3 -m pytest -m resilience      # retry / isolation
python3 -m pytest -m contract        # adapter interface contract
python3 -m pytest tests/test_utils.py -q          # one module
python3 -m pytest -m live            # LIVE smoke tests (hit real endpoints)
python3 -m pytest --cov=pipelines --cov-report=term-missing   # coverage
```

## Layout
```
tests/
  conftest.py            fixtures (cfg, make_posting)
  fakes.py               FakeAsyncClient / FakeResponse (offline HTTP)
  test_models.py         Posting, canonical_url, dedup_key
  test_classify.py       fresher gate, role category, work mode, experience
  test_enrich.py         India eligibility, salary, freshness, batch, row build
  test_utils.py          date parsing, relative dates, HTML clean, RETRY POLICY
  test_dedup.py          dedup correctness + idempotency
  test_runner.py         source isolation, enrich isolation, atomic CSV
  test_sheets_writer.py  Sheets upsert idempotency (fake service), col math
  test_security.py       formula injection, path traversal, token perms
  test_adapter_contract.py   every adapter: empty/list/garbage -> [] not crash
  test_source_parsers.py     per-source field mapping (crafted fixtures)
  test_data_quality.py       data-quality metrics + thresholds
  test_live_smoke.py     [live] a few real public endpoints
```

## The offline HTTP fake
Adapters call `pipelines.common.utils.fetch_json/fetch_text`, which call
`client.request(...)`. `FakeAsyncClient` implements `request`, so any adapter can
be driven with canned JSON/HTML or a `sequence` of responses/exceptions (to
exercise retries) — no network, fully deterministic. `asyncio.sleep` is patched
to a no-op in retry tests so they run instantly.

## Markers
`live` (deselected by default), `security`, `contract`, `idempotency`,
`resilience`. Registered in `pytest.ini`; `--strict-markers` rejects typos.

## What is deliberately NOT tested here
The system is a **stateless batch pipeline**. There is no database, queue,
scheduler daemon, or notification service, so the DB/Redis/worker-crash/
notification-dedup scenarios in a generic test plan are **N/A** — see
`PRODUCTION_READINESS.md` for how that changes the go/no-go.
