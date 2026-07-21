# RUNBOOK

Operational procedures for the fresher-job pipelines.

## Run a pipeline
```bash
python3 -m pipelines.tier1a_remote.pipeline --lookback-days 14          # CSV + Sheet
python3 -m pipelines.tier1b_ats.pipeline   --no-sheets                  # CSV only
python3 -m pipelines.tier2_india.pipeline  --sources internshala,unstop
python3 -m pipelines.tier1c_gov.pipeline                                # needs keys for adzuna/usajobs
# NOTE: LinkedIn scraping (tier3_linkedin) was REMOVED after a LinkedIn ToS warning.
# Previously-collected LinkedIn jobs remain in the DB; there is no LinkedIn scraper anymore.
```
Flags: `--start/--end YYYY-MM-DD`, `--lookback-days`, `--sources a,b`,
`--limit-pages N`, `--sheet-id ID`, `--no-sheets`, `--no-csv`, `--include-all`, `-v`.

## Run the tests
```bash
python3 -m pytest                      # full offline suite
python3 -m pytest tests/test_source_parsers.py       # one adapter layer
python3 -m pytest -m "resilience or security"        # by risk area
python3 -m pytest -m live              # live smoke (few real requests)
python3 -m pytest --cov=pipelines --cov-report=term-missing
```

## Investigate a failing source
1. Run just that source verbosely:
   `python3 -m pipelines.<tier>.pipeline --sources <name> --no-sheets -v`
2. Look for `WARNING pipelines: <name> ... failed` lines — these show the URL,
   HTTP status, and whether it was a per-page/per-slug skip.
3. `0 postings` + no warnings usually means the site markup/JSON shape changed —
   re-inspect the selectors/keys documented at the top of the adapter file.
4. Confirm the endpoint by hand: `curl -A "Mozilla/5.0" "<url>"`.

## Disable a source
Edit the tier's `config.py` and remove the source key from `ENABLED_SOURCES`
(or run with `--sources` listing only the ones you want). No code change needed
to skip it for one run: `--sources a,b`.

## Add / fix ATS company slugs (Tier 1b)
Edit `pipelines/tier1b_ats/companies.py`. Invalid slugs 404 and are skipped
safely. Verify a slug: `curl -s "https://boards-api.greenhouse.io/v1/boards/<slug>/jobs" | head -c 200`.

## Replay / re-run
Runs are **idempotent** — re-running the same window does not duplicate sheet
rows (upsert keyed on the apply link) and rewrites the CSV atomically. Just
re-run the same command. Use `--start/--end` to replay a specific historical
window.

## Recover a broken/empty CSV
CSV is written to `out/<tier>_fresher_jobs.csv.tmp` then atomically renamed, so a
crash mid-write leaves the previous good CSV intact. If the `.tmp` file is
present after a crash, it is safe to delete.

## Google Sheets auth / recovery
- First interactive run mints `~/.config/mcp-google-sheets/token.json` (perms 600).
- Headless runs will NOT open a browser; if the token is missing/expired they
  fail fast with a clear message. To re-auth: run once interactively, or set
  `SHEETS_ALLOW_INTERACTIVE_AUTH=1`.
- Each tier writes its OWN spreadsheet; the id is cached in `.<tier>_sheet_id`.
  To point a tier at a specific sheet: `--sheet-id <ID>` or set
  `TIER<...>_SPREADSHEET_ID`.

## Identify duplicate-job problems
- In-pipeline dedup key = canonicalized apply URL (tracking params stripped,
  identity params kept) or `source|external_id` when no URL.
- To audit: dump the CSV and group by the `Official Apply Link` column; true
  duplicates should already be collapsed. If you see dupes, check whether the
  two rows have genuinely different apply URLs (then they are different jobs).

## Verify alert/notification duplication
Not applicable — there is no notification component in this system. (See
`PRODUCTION_READINESS.md`; if added later, dedupe alerts on `dedup_key` + a
sent-state store.)

## Roll back
No deployment system yet. To revert code, use your VCS to check out the previous
commit. The pipeline holds no migration state, so rollback is just reverting
files and re-running.
