# JobFight — Session Handoff

## 1. Objective
JobFight scrapes fresher/early-career **jobs & internships** from many public sources into a
central DB, and emails **personalized daily digests** to individual subscribers. Also has a
public marketing **website** (early-access signups) deployed on Vercel.

## 2. Architecture & stack
- **Scrapers**: Python 3.13 async (httpx, BeautifulSoup/lxml, feedparser, defusedxml).
  Shared code in `pipelines/common/` (`models.Posting`, `classify`, `enrich`, `dedup`,
  `runner` orchestrator, `sheets_writer`, `db`, `db_writer`, `db_query`, `utils`, `config`).
- **DB**: `data/jobfight.db` — SQLite (WAL). **Source of truth** (~2,552 jobs). Idempotent
  upsert by `dedup_key` (canonical apply-url → source|external_id → source|company|title);
  `first_seen_at`/`last_seen_at`, status active/expired. Never duplicates on re-run.
- **Mailer**: `tools/jobfight_mailer.py` (Gmail SMTP). **Frontend**: `frontend/` (Vite + React
  + TS + Tailwind + Framer Motion), dark "space/monospace" theme.
- **Google Sheets**: API via OAuth token at `~/.config/mcp-google-sheets/token.json` (acct
  satvikk005@gmail.com). NOTE: `CLAUDE.md` says use a "merge" CLI — that was abandoned; we use
  direct Google Sheets + custom scrapers.

## 3. Pipelines (tiers) — 20+ sources
- `tier1a_remote`: remoteok, remotive, jobicy, himalayas, arbeitnow, weworkremotely, **working_nomads**, **thehub**
- `tier1b_ats`: greenhouse, lever, ashby, workable, smartrecruiters, recruitee, personio
- `tier1c_gov`: themuse, usajobs, adzuna *(adzuna needs ADZUNA_APP_ID/KEY env — not set)*
- `tier2_india`: internshala, unstop, freshersworld, hn_whoishiring, **instahyre**, **cutshort**, **apna**
- `tier_bulk`: auto-probes ~2,776 companies across 6 ATS
- **LinkedIn (tier3) was DELETED** after a ToS warning. Its 969 rows remain in the DB (private
  email matching only; excluded from all shared sheets). Do NOT re-add LinkedIn scraping.
- **Special standalone scrapers** (write to DB, reusable):
  - `tools/scrape_workday.py` — semiconductor Workday early-career (Intel, NVIDIA, Micron, NXP, Analog Devices, Marvell, GlobalFoundries, Applied Materials)
  - `tools/scrape_vlsi.py` — VLSI/design-verification variant
  - `tools/scrape_gupy.py` — **Brazil** internships via Gupy API (`employability-portal.gupy.io/api/v1/jobs`)

## 4. Subscribers & mailer
- `personalized_mail.txt`: `Name | email | roles | location | last_sent` (~50 subscribers;
  `#` comment lines hold per-person notes). 24h cooldown prevents double-mailing.
- Send flow: `printf '%s' '<AppPassword>' > ~/.jobfight_smtp_pass` → run mailer with `--send`
  → `rm ~/.jobfight_smtp_pass`. Sends from **satvikk005@gmail.com**, `--reply-to satvikk005`.
- Key mailer flags: `--db` (read DB) or `--sheet-id`; `--internships-only`, `--boost-aiml`,
  `--exclude "a,b"`, `--strict`/`--loose`, `--intro/--heading/--eyebrow` (custom email copy),
  `--top N`, `--ignore-cooldown`, `--dry-run`/`--send`. Has dedup + senior-guard + title-based
  internship detection (LinkedIn opp-type is unreliable).

## 5. Sheets & state files
- `.jobfight_master_sheet_id` — master mirror of all non-LinkedIn DB jobs (`tools/sync_master_sheet.py`, idempotent). Linked in every email.
- `.jobfight_public_sheet_id` — public daily sheet (LinkedIn-free). `tools/make_daily_sheet.py`.
- `.jobfight_sheet_id` — original master (has LinkedIn rows).
- `.jobfight_leads_sheet_id` = `1J2jiSgNv2FN7L01x-FQ7deN14XuzklCm1PIgEYyQE7c` (website leads).
- `tools/make_personal_sheet.py` — strict per-person sheets. `tools/run_all.sh` — full scrape → sheets (+ master sync).

## 6. Website (Vercel)
- **Live: https://jobfight.vercel.app** (project `jobfight`, team `team_o9fshRcO4uKRejIQ77c6Hwei`).
- Sections: Hero (ghost headline + inbox card), Pipeline marquee, How-it-works, Testimonials,
  Early-access form (email + searchable 198-role multiselect + location), FAQ, Footer.
- Deploy: `mcp__vercel__deploy_to_vercel` with **inline files** (buildCommand `vite build`,
  framework `vite`). Local: `cd frontend && npm install && npm run dev`.
- Early-access form is in **DEMO mode** — `frontend/src/config.ts` `LEADS_ENDPOINT` is empty.
  To capture leads: deploy `frontend/apps-script/Code.gs` as a Web App on the leads sheet, put
  the `/exec` URL in `config.ts`, redeploy.

## 7. Important decisions / constraints
- Freshers only (`keep_only_fresher`), latest-window scraping, idempotent everything.
- LinkedIn: data kept, scraping removed (ToS). Not on shared sheets.
- India-only "remote" internships (Internshala etc.) are NOT offered to non-India users (e.g. Brazil).
- India VLSI internships are scarce; big employers (Qualcomm/AMD/Arm/TI/Cadence/Synopsys) are
  on Workday paths we couldn't resolve (returned 422).

## 8. Known issues
- ⚠️ **Gmail App Password `kosvmerilytuyhke` was exposed in chat — REVOKE & regenerate** (Google → Security → App passwords → "JobFight").
- Mailer subject date-range can show stale dates (e.g. "Jul 12 – Nov 4") from evergreen listings — cosmetic only.
- Website form not wired to sheet yet (demo mode, see §6).
- ~490 DB jobs land in "Other" role_category (classifier gap; doesn't affect title-based matching).

## 9. Run & test
```bash
# full scrape into DB + sheets
tools/run_all.sh
# a single tier (last-3-days)
python3 -m pipelines.tier2_india.pipeline --start 2026-07-08 --no-sheets --no-csv
# special scrapers
python3 tools/scrape_gupy.py            # Brazil internships
python3 tools/scrape_workday.py         # semiconductor early-career
# sync master sheet from DB
python3 tools/sync_master_sheet.py
# preview a personalized email (no send)
python3 tools/jobfight_mailer.py --to x@gmail.com --name X --roles "data analyst" \
  --location "remote,india" --db --internships-only --top 20 --dry-run
# tests
python3 -m pytest -q          # ~234 passing
# frontend
cd frontend && npm install && npm run build
```

## 10. Exact next steps (open items)
1. **Revoke the exposed Gmail App Password** and update the send flow with a new one.
2. **Wire the website early-access form** to the leads sheet (deploy `apps-script/Code.gs`, set `LEADS_ENDPOINT`, redeploy).
3. Optional: resolve Workday site paths for Qualcomm/AMD/Arm/TI to unlock India VLSI internships.
4. Optional: build daily automation (cron) — scrape → sync master → mail subscribers from
   last-24h `first_seen_at`; add per-user `sends`-table dedup so a job is never re-sent to the same person.
5. Optional: fix mailer subject date-range to use only recent posted dates.
