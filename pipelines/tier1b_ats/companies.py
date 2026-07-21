"""Seed company board-slugs per ATS for Tier 1B.

These are the "board tokens" each public ATS endpoint is keyed on. This is a
STARTER list — grow it over time (levels.fyi, company career-page URLs, awesome
lists). Unknown/renamed slugs simply 404 and are skipped, so a wrong entry never
breaks a run. Mix of global + India-friendly employers.
"""
from __future__ import annotations

from typing import Dict, List

SEED_COMPANIES: Dict[str, List[str]] = {
    # https://boards-api.greenhouse.io/v1/boards/{slug}/jobs
    "greenhouse": [
        "stripe", "airbnb", "gitlab", "databricks", "robinhood", "coinbase",
        "dropbox", "figma", "discord", "reddit", "brex", "ramp", "retool",
        "plaid", "benchling", "samsara", "doordash", "instacart", "lyft",
        "asana", "gusto", "hashicorp", "sofi", "affirm", "airtable",
        "cloudflare", "twilio", "postman", "freshworks", "zscaler",
    ],
    # https://api.lever.co/v0/postings/{slug}?mode=json
    "lever": [
        "spotify", "palantir", "leverdemo", "voleon", "attentive", "kong",
        "plaid", "netflix",
    ],
    # https://api.ashbyhq.com/posting-api/job-board/{slug}
    "ashby": [
        "openai", "ramp", "notion", "linear", "vercel", "runway", "cursor",
        "anthropic", "clerk", "replit", "loom", "posthog", "browserbase",
    ],
    # https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true
    "workable": [
        "trafilea", "cint", "hostaway", "swordhealth", "remote", "deel",
    ],
    # https://api.smartrecruiters.com/v1/companies/{slug}/postings
    "smartrecruiters": [
        "Visa", "Bosch", "McDonalds", "Ubisoft", "Publicis", "Avery",
    ],
    # https://{slug}.recruitee.com/api/offers/
    "recruitee": [
        "channable", "recruitee", "usabilla", "framer", "messagebird",
    ],
    # https://{slug}.jobs.personio.de/xml?language=en
    "personio": [
        "personio", "getyourguide", "wefox",
    ],
}
