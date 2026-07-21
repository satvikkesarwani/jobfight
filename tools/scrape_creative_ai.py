"""Special creative-AI pipeline: prompt-engineering / AI-artist / 3D-visualizer
and adjacent creative-media roles, FRESHER-ONLY, written to the shared DB.

Built for subscribers targeting the creative field (media/commercial): AI art,
prompt engineering, 3D visualization, motion/VFX, generative content. Pulls
from three public APIs (no keys) and keeps only postings that classify as
fresher; upsert by dedup_key means re-runs never duplicate.

  python3 tools/scrape_creative_ai.py            # full run -> DB
  python3 tools/scrape_creative_ai.py --dry-run  # fetch + filter, no DB write

Sources: The Muse (creative categories, Entry Level/Internship), Remotive
(keyword searches), RemoteOK (full feed, title-filtered). Expiry is skipped
(empty observed-set): this run sees only a creative SLICE of each source, so
it must never expire the rest of that source's rows.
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

MUSE_API = "https://www.themuse.com/api/public/jobs"
MUSE_CATEGORIES = ["Design and UX", "Arts", "Media, PR, and Communications",
                   "Advertising and Marketing", "Entertainment and Travel Services"]
MUSE_PAGES = 8  # per category (20/page)

REMOTIVE_API = "https://remotive.com/api/remote-jobs"
REMOTIVE_SEARCHES = [
    "prompt engineer", "ai artist", "generative ai", "3d artist", "3d visualizer",
    "3d modeler", "motion designer", "vfx", "graphic designer", "video editor",
    "creative designer", "animator",
]

REMOTEOK_API = "https://remoteok.com/api"

# A posting is "creative-AI relevant" if its TITLE hits one of these. Title-only
# (like the mailer's role_matches): descriptions mention 'creative'/'AI' far too
# freely. Plain 'media'/'design' are excluded as too broad (UX-manager noise).
_REL = re.compile(
    r"\b(prompt|3d|visualiz\w*|visualis\w*|artist|creative|generative|gen ?ai|"
    r"ai art\w*|midjourney|stable diffusion|comfyui|motion (design\w*|graphic\w*)|"
    r"vfx|animat\w*|cgi|concept art\w*|character art\w*|environment art\w*|"
    r"texture|render\w*|blender|houdini|maya|cinema ?4d|after effects|unreal|"
    r"graphic design\w*|video edit\w*|video product\w*|content creat\w*|"
    r"storyboard|illustrat\w*)\b", re.I)


def _relevant(title: str) -> bool:
    return bool(_REL.search(title or ""))


async def fetch_themuse(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for cat in MUSE_CATEGORIES:
        for page in range(MUSE_PAGES):
            try:
                r = await client.get(MUSE_API, params={
                    "page": page, "category": cat,
                    "level": ["Entry Level", "Internship"]})
                if r.status_code != 200:
                    break
                results = r.json().get("results", [])
            except Exception:  # noqa: BLE001
                break
            if not results:
                break
            for item in results:
                title = (item.get("name") or "").strip()
                if not _relevant(title):
                    continue
                locs = [(l.get("name") or "") for l in (item.get("locations") or [])]
                levels = [(l.get("name") or "") for l in (item.get("levels") or [])]
                cats = [(c.get("name") or "") for c in (item.get("categories") or [])]
                landing = (item.get("refs") or {}).get("landing_page") or ""
                if not landing:
                    continue
                out.append(Posting(
                    source="themuse", external_id=str(item.get("id") or ""),
                    title=title,
                    company=((item.get("company") or {}).get("name") or "").strip(),
                    apply_url=landing.strip(),
                    posted_date=parse_date(item.get("publication_date")),
                    location_raw=", ".join(l for l in locs if l),
                    region_raw=", ".join(l for l in locs if l),
                    remote_flag=any("remote" in l.lower() for l in locs),
                    seniority_raw=", ".join(l for l in levels if l),
                    description_text=clean_html(item.get("contents")),
                    tags=[c for c in cats if c] + ["creative-ai"]))
            await asyncio.sleep(0.15)
    return out


async def fetch_remotive(client: httpx.AsyncClient) -> list[Posting]:
    out: list[Posting] = []
    for term in REMOTIVE_SEARCHES:
        try:
            r = await client.get(REMOTIVE_API, params={"search": term})
            if r.status_code != 200:
                continue
            jobs = r.json().get("jobs", [])
        except Exception:  # noqa: BLE001
            continue
        for j in jobs:
            title = (j.get("title") or "").strip()
            # search matches descriptions too — re-check the title
            if not _relevant(title):
                continue
            url = (j.get("url") or "").strip()
            if not url:
                continue
            loc = (j.get("candidate_required_location") or "").strip() or "Remote"
            out.append(Posting(
                source="remotive", external_id=str(j.get("id") or ""),
                title=title, company=(j.get("company_name") or "").strip(),
                apply_url=url, posted_date=parse_date(j.get("publication_date")),
                location_raw=loc, region_raw=loc, remote_flag=True,
                work_mode="Remote",
                job_type_raw=(j.get("job_type") or ""),
                salary_raw=(j.get("salary") or ""),
                description_text=clean_html(j.get("description"))[:4000],
                tags=(j.get("tags") or []) + ["creative-ai"]))
        await asyncio.sleep(0.2)
    return out


async def fetch_remoteok(client: httpx.AsyncClient) -> list[Posting]:
    try:
        r = await client.get(REMOTEOK_API)
        if r.status_code != 200:
            return []
        items = r.json()
    except Exception:  # noqa: BLE001
        return []
    out: list[Posting] = []
    for j in items:
        if not isinstance(j, dict) or not j.get("position"):
            continue  # first element is the API legal notice
        title = (j.get("position") or "").strip()
        if not _relevant(title):
            continue
        url = (j.get("apply_url") or j.get("url") or "").strip()
        if not url:
            continue
        loc = (j.get("location") or "").strip() or "Remote"
        out.append(Posting(
            source="remoteok", external_id=str(j.get("id") or ""),
            title=title, company=(j.get("company") or "").strip(),
            apply_url=url, posted_date=parse_date(j.get("date")),
            location_raw=loc, region_raw=loc, remote_flag=True,
            work_mode="Remote",
            description_text=clean_html(j.get("description"))[:4000],
            tags=(j.get("tags") or []) + ["creative-ai"]))
    return out


async def main_async(dry_run: bool) -> list[Posting]:
    cfg = Config(tier_name="creative_ai", include_undated=True,
                 keep_only_fresher=False)
    cfg.resolve_dates()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True,
                                 headers={"User-Agent": cfg.user_agent}) as client:
        batches = await asyncio.gather(
            fetch_themuse(client), fetch_remotive(client), fetch_remoteok(client))

    seen: set[str] = set()
    postings: list[Posting] = []
    for p in (p for batch in batches for p in batch):
        key = p.apply_url.split("?")[0].lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            enrich.enrich(p, cfg)
        except Exception:  # noqa: BLE001
            continue
        if p.is_fresher:  # FRESHER-ONLY, per the subscriber promise
            postings.append(p)

    if postings and not dry_run:
        # empty observed-set: never expire rows outside this creative slice
        n, u, _ = db_writer.write(postings, cfg, set())
        print(f"[db] {n} new, {u} updated -> {cfg.db_path}")
    print(f"\nTOTAL creative-AI fresher roles: {len(postings)}")
    for p in sorted(postings, key=lambda x: (x.posted_date is not None, x.posted_date),
                    reverse=True):
        d = p.posted_date.date() if p.posted_date else "n/a"
        print(f"  • {p.title[:48]:48} | {p.company[:18]:18} | "
              f"{p.location_raw[:26]:26} | {p.source[:9]:9} | {d}")
    return postings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="fetch + filter, no DB write")
    args = ap.parse_args()
    asyncio.run(main_async(args.dry_run))


if __name__ == "__main__":
    main()
