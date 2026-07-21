# Tier 1B — ATS Public Endpoints (Fresher Pipeline)

Pulls **fresher/just-passout** jobs & internships from public, no-key ATS feeds,
queried **per company** by board slug. Same 20-column output + Google Sheet as
every tier (shared logic in `../common/`). Part of the plan in
[`../../job_portals.txt`](../../job_portals.txt).

## Sources (public JSON/XML, no key)
| key | endpoint pattern | live-tested |
|---|---|---|
| `greenhouse` | `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` | ✅ |
| `lever` | `api.lever.co/v0/postings/{slug}?mode=json` | ✅ |
| `ashby` | `api.ashbyhq.com/posting-api/job-board/{slug}` | ✅ |
| `smartrecruiters` | `api.smartrecruiters.com/v1/companies/{slug}/postings` | ✅ |
| `recruitee` | `{slug}.recruitee.com/api/offers/` | ✅ |
| `personio` | `{slug}.jobs.personio.de/xml?language=en` | ✅ |
| `workable` | `apply.workable.com/api/v1/widget/accounts/{slug}?details=true` | shape ✅ |

## The key knob: company slugs
Coverage = how many company board-slugs you list in
[`companies.py`](companies.py). The seed list is a **starter** — grow it
(levels.fyi, career-page URLs, awesome-lists). Unknown/renamed slugs 404 and are
skipped, so a wrong entry never breaks a run.

## Run (later)
```bash
python3 -m pip install -r ../../requirements.txt
python -m pipelines.tier1b_ats.pipeline --lookback-days 30
python -m pipelines.tier1b_ats.pipeline --sources greenhouse,lever --no-sheets
```
CLI flags and output columns are identical to Tier 1A — see `../tier1a_remote/README.md`.

## Notes
- These are mostly global tech employers → many rows are US/EU; India eligibility
  shows `Maybe`/`No` unless the role is worldwide/remote. Indian ATS slugs can be
  added to `companies.py` to raise India coverage.
- ATS descriptions are rich, so the fresher filter (experience parsing + seniority)
  does most of the work here.
