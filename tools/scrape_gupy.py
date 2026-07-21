"""Special Brazil pipeline: Gupy (employability-portal) public jobs API.

Gupy is the dominant Brazilian recruiting platform. This scrapes INTERNSHIPS
("estágio", type=vacancy_type_internship) matching a set of search terms, filters
to genuinely data-analysis-relevant roles, and writes them to the shared DB.

  python3 tools/scrape_gupy.py                     # default: data-analysis internships
  python3 tools/scrape_gupy.py --terms "estágio dados,analista de dados"
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import db_writer, enrich  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.models import Posting  # noqa: E402
from pipelines.common.utils import clean_html, parse_date  # noqa: E402

API = "https://employability-portal.gupy.io/api/v1/jobs"

DEFAULT_TERMS = [
    "estágio análise de dados", "estágio de dados", "estágio dados",
    "analista de dados", "estágio business intelligence", "estágio power bi",
    "estágio ciência de dados", "data analyst", "estágio BI", "análise de dados",
]

# relevance guard: must look data/analytics-related
_REL = re.compile(r"\b(dados|data|anal[íi]tic|analytics|análise|analista|"
                  r"business intelligence|\bbi\b|power ?bi|sql|ciência de dados|"
                  r"data scien|estat[íi]stic|tableau|looker)\b", re.I)
_INTERN = re.compile(r"est[áa]gi|intern", re.I)


async def _search(client, term, offset):
    try:
        r = await client.get(API, params={"jobName": term, "limit": 20, "offset": offset},
                             headers={"Accept": "application/json"})
        if r.status_code != 200:
            return []
        return r.json().get("data", []) or []
    except Exception:  # noqa: BLE001
        return []


async def main_async(terms):
    cfg = Config(tier_name="gupy_brazil", include_undated=True, keep_only_fresher=False)
    cfg.resolve_dates()
    seen, postings = set(), []
    async with httpx.AsyncClient(timeout=30, follow_redirects=True,
                                 headers={"User-Agent": cfg.user_agent}) as client:
        for term in terms:
            for offset in (0, 20, 40):
                jobs = await _search(client, term, offset)
                if not jobs:
                    break
                for j in jobs:
                    url = (j.get("jobUrl") or "").split("?")[0]
                    jid = str(j.get("id") or url)
                    if not url or jid in seen:
                        continue
                    title = (j.get("name") or "").strip()
                    is_intern = j.get("type") == "vacancy_type_internship" or _INTERN.search(title)
                    if not is_intern:
                        continue
                    blob = f"{title} {clean_html(j.get('description'))[:300]}"
                    if not _REL.search(blob):     # keep only data-analysis relevant
                        continue
                    seen.add(jid)
                    city, state = j.get("city") or "", j.get("state") or ""
                    loc = ", ".join(x for x in (city, state, "Brasil") if x)
                    wp = (j.get("workplaceType") or "").lower()
                    remote = bool(j.get("isRemoteWork")) or wp == "remote"
                    postings.append(Posting(
                        source="gupy", external_id=jid, title=title,
                        company=(j.get("careerPageName") or "").strip(),
                        apply_url=j.get("jobUrl") or url,
                        posted_date=parse_date(j.get("publishedDate")),
                        location_raw=loc, region_raw=loc, remote_flag=remote,
                        job_type_raw="internship",
                        work_mode="Remote" if remote else ("Hybrid" if wp == "hybrid" else "Onsite"),
                        deadline=parse_date(j.get("applicationDeadline")),
                        required_skills=", ".join(s.get("name", "") for s in (j.get("skills") or []) if isinstance(s, dict)),
                        description_text=clean_html(j.get("description")),
                        tags=["brazil", "gupy"]))
                await asyncio.sleep(0.15)

    for p in postings:
        try:
            enrich.enrich(p, cfg)
        except Exception:  # noqa: BLE001
            pass
    if postings:
        n, u, e = db_writer.write(postings, cfg, {"gupy"})
        print(f"[db] {n} new, {u} updated -> {cfg.db_path}")
    print(f"\nTOTAL Brazil data-analysis internships (Gupy): {len(postings)}")
    for p in sorted(postings, key=lambda x: x.posted_date or x.title, reverse=True):
        d = p.posted_date.date() if p.posted_date else "n/a"
        print(f"  • {p.title[:46]:46} | {p.company[:18]:18} | {p.location_raw[:24]:24} | {p.work_mode} | {d}")
    return postings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--terms", default=None, help="comma-separated search terms")
    args = ap.parse_args()
    terms = [t.strip() for t in args.terms.split(",")] if args.terms else DEFAULT_TERMS
    asyncio.run(main_async(terms))


if __name__ == "__main__":
    main()
