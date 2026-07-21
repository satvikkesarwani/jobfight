"""Email quality and blocklist rules for scraped jobs."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from . import category_taxonomy


DEFAULT_BLOCKED_COMPANIES = [
    ("nayepankh foundation", "blocked foundation/noisy reposts", "email"),
    ("naye pankh foundation", "blocked foundation/noisy reposts", "email"),
    ("queens of change foundation", "blocked foundation/noisy reposts", "email"),
    ("queen of change foundation", "blocked foundation/noisy reposts", "email"),
    ("she can foundation", "blocked foundation/noisy reposts", "email"),
    ("inamigos foundation", "blocked foundation for selected sends/noisy reposts", "email"),
]

OFFICIAL_SOURCE_PREFIXES = (
    "greenhouse", "lever", "ashby", "workable", "smartrecruiters", "recruitee",
    "personio", "ats:", "workday:", "himalayas", "themuse",
)
GOOD_BOARD_SOURCES = {"unstop", "internshala", "instahyre", "cutshort", "freshersworld"}

VAGUE_TITLE_RE = re.compile(
    r"\b(work from home internship opportunity|community ambassador|campus ambassador|"
    r"general management|teacher|artist manager|influencer manager)\b",
    re.IGNORECASE,
)
WEAK_ENGINEERING_RE = re.compile(
    r"\b(site engineering|civil|construction)\b",
    re.IGNORECASE,
)
CLEAR_ROLE_RE = re.compile(
    r"\b(intern|internship|software|developer|engineer|analyst|data|ai|ml|"
    r"human resources|hr|recruit|operations|marketing|finance|designer|"
    r"sales|support|product|content|writer|vlsi|embedded|mechanical)\b",
    re.IGNORECASE,
)
EMAIL_BAD_COMPANY_RE = re.compile(
    r"\b(nayepankh|naye\s+pankh|queens?\s+of\s+change|she\s+can|inamigos)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class QualityResult:
    score: int
    email_eligible: bool
    reasons: list[str]
    blocked: bool = False
    blocked_reason: str = ""


def normalize_company(company: str) -> str:
    return " ".join((company or "").lower().replace("&", "and").split())


def is_company_blocked(company: str, blocked_names: Iterable[str] = ()) -> tuple[bool, str]:
    norm = normalize_company(company)
    blocked = {normalize_company(n) for n in blocked_names if n}
    if norm in blocked:
        return True, "blocked company table"
    if EMAIL_BAD_COMPANY_RE.search(company or ""):
        return True, "blocked foundation/noisy company"
    return False, ""


def score_job(*, title: str, company: str, source: str, posted_at: str = "",
              apply_url: str = "", location_raw: str = "",
              role_category: str = "", opportunity_type: str = "",
              required_skills: str = "", tags: Sequence[str] | str = (),
              blocked_names: Iterable[str] = ()) -> QualityResult:
    reasons: list[str] = []
    blocked, blocked_reason = is_company_blocked(company, blocked_names)
    if blocked:
        return QualityResult(0, False, [blocked_reason], True, blocked_reason)

    score = 50
    source_l = (source or "").lower()
    title_l = (title or "").lower()
    apply_l = (apply_url or "").lower()

    if any(source_l.startswith(prefix) for prefix in OFFICIAL_SOURCE_PREFIXES):
        score += 18
        reasons.append("official/company source")
    elif source_l in GOOD_BOARD_SOURCES:
        score += 10
        reasons.append("known job board")

    if posted_at:
        score += 8
        reasons.append("has posted date")
    else:
        score -= 8
        reasons.append("missing posted date")

    if apply_l.startswith("http"):
        score += 8
        reasons.append("direct apply link")
    else:
        score -= 25
        reasons.append("missing apply link")

    if CLEAR_ROLE_RE.search(title or ""):
        score += 10
        reasons.append("clear role title")
    else:
        score -= 12
        reasons.append("vague role title")

    if VAGUE_TITLE_RE.search(title or ""):
        score -= 30
        reasons.append("vague/noisy title")
    if WEAK_ENGINEERING_RE.search(title or ""):
        score -= 25
        reasons.append("weak engineering match")

    slugs = category_taxonomy.assign_categories(
        title=title,
        role_category=role_category,
        required_skills=required_skills,
        tags=tags,
    )
    if slugs and slugs != ["other"]:
        score += 6
        reasons.append("category matched")
    else:
        score -= 8
        reasons.append("category unclear")

    if location_raw:
        score += 3
    if "intern" in title_l or "intern" in (opportunity_type or "").lower():
        score += 4

    score = max(0, min(100, score))
    email_eligible = score >= 60 and not blocked
    return QualityResult(score, email_eligible, reasons, blocked, blocked_reason)
