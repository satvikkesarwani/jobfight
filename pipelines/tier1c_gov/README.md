# Tier 1C — Government / Official APIs (Fresher Pipeline)

Pulls **fresher/just-passout** jobs & internships from official government and
aggregator APIs. Same 20-column output + Google Sheet as every tier (shared
logic in `../common/`). Part of the plan in
[`../../job_portals.txt`](../../job_portals.txt).

## Sources
| key | endpoint | credentials | live-tested |
|---|---|---|---|
| `themuse` | `themuse.com/api/public/jobs` (level=Entry Level/Internship) | none (optional key) | ✅ |
| `usajobs` | `data.usajobs.gov/api/search` (US federal) | `USAJOBS_API_KEY`, `USAJOBS_EMAIL` (free) | code ✅ / needs key |
| `adzuna` | `api.adzuna.com/v1/api/jobs/{country}/search` | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` (free) | code ✅ / needs key |

`usajobs`/`adzuna` **skip gracefully** (logged) when their env keys are absent,
so the pipeline always runs on `themuse` out of the box.

## India coverage
`adzuna` is the India workhorse — `extra.adzuna_countries` defaults to
`["in","gb","us"]` (India first). Get free keys at developer.adzuna.com, then:
```bash
export ADZUNA_APP_ID=xxxx ADZUNA_APP_KEY=yyyy
python -m pipelines.tier1c_gov.pipeline --lookback-days 14
```

## Run (later)
```bash
python3 -m pip install -r ../../requirements.txt
python -m pipelines.tier1c_gov.pipeline --sources themuse --no-sheets   # no creds
python -m pipelines.tier1c_gov.pipeline                                  # all + Sheet
```
CLI flags and output columns are identical to Tier 1A.

## Env vars
`USAJOBS_API_KEY`, `USAJOBS_EMAIL`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`,
optional `THEMUSE_API_KEY`. Configure countries/queries in `config.py` → `extra`.
