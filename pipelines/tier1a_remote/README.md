# Tier 1A — Remote-feeds Fresher Pipeline

Scrapes **fresher / just-passout** jobs and internships from public,
no-API-key remote job feeds, normalizes them to a single schema, filters by a
date window, dedupes across sources, and writes to a **Google Sheet** (and CSV).

This is **Phase 1** of the multi-tier plan in [`../../job_portals.txt`](../../job_portals.txt).
Later tiers (ATS feeds, Internshala/TimesJobs, Naukri/Indeed) get their own
pipelines under `pipelines/`.

## Sources (all public JSON/RSS, no key)
| key | endpoint | notes |
|---|---|---|
| `remoteok` | `https://remoteok.com/api` | epoch dates, tags, salary |
| `remotive` | `https://remotive.com/api/remote-jobs` | ISO dates, job_type |
| `jobicy` | `https://jobicy.com/api/v2/remote-jobs` | `jobLevel` (fresher signal), geo |
| `himalayas` | `https://himalayas.app/jobs/api` | paginated, seniority[], expiryDate |
| `arbeitnow` | `https://www.arbeitnow.com/api/job-board-api` | Europe + remote, paginated |
| `weworkremotely` | official RSS feeds | master + category feeds |

## Install
```bash
python3 -m pip install -r ../../requirements.txt
```

## Run (later — do not run during setup)
```bash
# default: last 30 days, all sources, CSV + Google Sheet
python -m pipelines.tier1a_remote.pipeline

# explicit date window
python -m pipelines.tier1a_remote.pipeline --start 2026-06-01 --end 2026-06-30

# CSV only (no Google libs / no auth needed)
python -m pipelines.tier1a_remote.pipeline --no-sheets

# subset of sources, more pages each
python -m pipelines.tier1a_remote.pipeline --sources remoteok,jobicy --limit-pages 10
```

### CLI flags
`--start` `--end` `--lookback-days` `--sources` `--limit-pages` `--sheet-id`
`--no-sheets` `--no-csv` `--include-all` (disable the fresher filter, for debugging) `-v`.

## Output → Google Sheet
- First run **creates** a spreadsheet and stores its id in `.tier1a_sheet_id`
  (reused on later runs). Auth reuses `~/.config/mcp-google-sheets/token.json`.
- Upsert key is **Official Apply Link**: new links are appended and flagged
  `🆕`; existing rows get volatile fields (Freshness / Last Verified / Status /
  Closing Soon) refreshed.

### Columns
`New, Company, Role, Role Category, Opportunity Type, Location, Work Mode,
India Eligible, Graduation Batch, Experience Required, Required Skills,
Salary / Stipend, Date Posted, Freshness, Deadline, Closing Soon, Last Verified,
Status, Official Apply Link, Notes`

## How the derived fields are computed (`classify.py` / `enrich.py`)
- **Fresher filter** — internships always in; else uses source seniority label,
  parsed "N years" (cutoff = `fresher_max_years`, default 1), and title/desc
  keywords. Hard-senior titles (senior/lead/principal/staff/director…) are
  excluded; `associate/junior/graduate` rescue softer terms like *manager*.
- **India Eligible** — `Yes` for worldwide/anywhere/India/Asia; `No` for feeds
  explicitly locked to another region (e.g. "US only"); otherwise `Maybe`.
- **Graduation Batch** — explicit "batch/class of 20XX" in text if present,
  else inferred `Y-1 / Y / Y+1` from the run date.
- **Freshness / Closing Soon** — from `Date Posted` and `Deadline` vs. run time.

## Notes / limits
- These feeds are **remote-first**, so most rows are Work Mode = Remote and
  many are worldwide (hence India-eligible). Country-specific fresher volume
  comes from later India-tier pipelines.
- Arbitrary date ranges aren't queryable at the source; we pull recent jobs and
  filter by parsed `posted_date` locally. Undated rows are kept by default
  (`include_undated`) and marked Freshness = Unknown.
