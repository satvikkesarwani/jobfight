# Tier 2 — India Portals (Fresher Pipeline)

The **India-density tier**: scrapes fresher/just-passout jobs & internships from
Indian job portals (HTML + hidden JSON APIs). Same 20-column output + Google
Sheet as every tier (shared logic in `../common/`). Part of the plan in
[`../../job_portals.txt`](../../job_portals.txt).

## Sources (recon-verified 2026-07, all live-tested)
| key | method | yield/run | notes |
|---|---|---|---|
| `internshala` | server-rendered HTML (`/internships/`, `/jobs/` + `page-N/`) | ~260 | stipend ₹, duration, "N days ago", fresher-by-construction |
| `unstop` | **public JSON API** (`/api/public/opportunity/search-result`) | ~300 | deadline on 100% of rows, salary, skills, eligibility |
| `freshersworld` | server-rendered HTML | ~19 | exp "0 to 2 Years", salary, "Posted: N days ago" |
| `hn_whoishiring` | Algolia JSON (latest "Ask HN: Who is hiring?") | ~200 raw, few pass filter | exact timestamps; skews senior — bonus source |

**Skipped after recon** (documented honestly): TimesJobs (rebuilt as SPA — old
HTML + mobile API gone), Hirist (SPA), Cutshort (Next.js `__NEXT_DATA__`
parseable but too fragile for v1), IIMJobs (not fresher-focused), Wellfound
(login-walled).

## Tier-2-specific machinery added to `common/`
- `utils.parse_relative_date()` — "6 days ago" / "Today" / "Few hours ago" →
  UTC datetime (Indian boards rarely expose absolute dates).
- `Posting.fresher_site` — Internshala/Freshersworld target freshers by
  construction, so signal-less postings are kept; senior titles / high
  experience requirements are still excluded.
- `work_mode()` fallback fixed: concrete city + no remote signal → **Onsite**
  (previously everything defaulted to Remote).
- Internshala adapter dedupes the doubled salary markup ("₹ X ₹ X /year") and
  feeds card experience ("1 year(s)", "No experience required") to the
  classifier.

## Run (later)
```bash
python -m pipelines.tier2_india.pipeline --lookback-days 14          # CSV + Sheet
python -m pipelines.tier2_india.pipeline --sources internshala,unstop --no-sheets
```
CLI flags and output columns identical to every other tier.

## Politeness / fragility notes
- HTML scraping is capped at ~3 listing pages per section, low concurrency (4),
  desktop UA, no detail-page fanout. Keep it that way.
- Internshala/Freshersworld markup can change without notice — if a run's count
  drops to 0, re-inspect the card selectors (documented at the top of each
  adapter file).
- Test snapshot (2026-07-11, lookback 30d): **756 raw → 457 fresher**,
  456/457 India-eligible, 100% coverage on Company/Role/Date/Link/Location,
  84% salary, 52% deadline.
