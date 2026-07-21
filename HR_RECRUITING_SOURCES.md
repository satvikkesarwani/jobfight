# HR / Recruiting Early-Career Source Strategy

This repo now includes a dedicated strict HR / recruiting scraper:

- `tools/scrape_hr_recruiting.py`

It is designed for high precision, not broad generic internship scraping.

## Coverage model

The strongest coverage comes from two layers combined:

1. Public ATS infrastructure already supported in-repo
2. Job boards that reliably surface HR / talent-acquisition internships

The ATS layer is the scale engine:

- `pipelines/tier_bulk/companies_data.py` exports `2699` normalized candidate slugs
- `KNOWN_ATS` contains `76` direct platform mappings
- These slugs are probed across:
  - Greenhouse
  - Lever
  - Ashby
  - Workable
  - SmartRecruiters
  - Recruitee
  - Personio

That gives us broad company coverage without maintaining hundreds of brittle company-specific HTML scrapers.

## Websites that most often post HR-intern / recruiting-intern roles

Primary sources already wired into the HR scraper:

- `internshala`
  - Strong for India HR internships, HR trainee, talent acquisition intern, recruiter intern
- `unstop`
  - Good for campus-facing internships and fresher HR opportunities in India
- `freshersworld`
  - Useful for fresher HR and recruiter openings
- `themuse`
  - Structured company jobs API with cleaner metadata than many boards
- `instahyre`
  - Sometimes surfaces recruiter / talent roles in startup hiring
- `cutshort`
  - Helpful for startup-side recruiting and people-ops openings

Remote / global supporting sources:

- `remotive`
- `himalayas`
- `jobicy`
- `arbeitnow`
- `weworkremotely`
- `working_nomads`
- `thehub`

These are secondary for HR internships, but worth keeping because some remote recruiting coordinator / TA intern roles appear there.

## Why this is robust

- Uses structured JSON / API-like endpoints where possible
- Reuses existing retry, timeout, enrichment, dedupe, and DB-writing pipeline code
- Applies a strict HR-only filter to avoid cross-functional internship noise
- Normalizes ATS candidate slugs before probing, which prevents malformed requests from dirty tokens
- Disables shared-DB expiry for this slice scraper so unrelated records are never removed

## Strict role filter

Accepted examples:

- `HR Intern`
- `Talent Acquisition Intern`
- `Recruiting Coordinator`
- `People Operations Intern`
- `Employer Branding Intern`

Rejected examples:

- `Software Engineering Intern`
- `Marketing Intern`
- `Business Development Associate`
- generic `Operations Intern` unless the title/tag context is explicitly HR

## Suggested run commands

```bash
python3 tools/scrape_hr_recruiting.py --india-only
python3 tools/scrape_hr_recruiting.py --sources bulk,internshala,unstop
python3 tools/scrape_hr_recruiting.py --start 2026-07-15 --end 2026-07-15
```

## Notes

- Live fetch verification needs network-enabled execution.
- In the current sandbox, DNS/network calls fail, so local validation here is limited to compile-time and unit-test verification.
