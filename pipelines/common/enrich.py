"""Enrichment: derive India eligibility, freshness, salary text, deadlines, batch.

Then assemble the exact 20-column output row.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from . import classify
from .config import Config
from .models import Posting
from .utils import now_utc

# --------------------------------------------------------------------------- #
# India eligibility
# --------------------------------------------------------------------------- #
# Whole-word matching (via \b) so short tokens don't hit inside other words —
# e.g. the old "ist" substring matched Br-ist-ol / Ist-anbul (false positives).
_INDIA_RE = re.compile(
    r"\b(india|indian|asia|apac|asia[- ]pacific|bangalore|bengaluru|mumbai|"
    r"delhi|hyderabad|pune|chennai|gurgaon|gurugram|noida|kolkata|ahmedabad|"
    r"jaipur|indore|coimbatore|kochi|ist)\b", re.IGNORECASE)
_WORLDWIDE_RE = re.compile(
    r"\b(worldwide|anywhere|global|any location|everywhere|"
    r"location independent)\b", re.IGNORECASE)
# Region phrasing that clearly excludes India.
_EXCLUSIVE_RE = re.compile(
    r"\b(us only|usa only|u\.s\. only|united states only|us-only|canada only|"
    r"north america only|uk only|u\.k\. only|europe only|eu only|emea only|"
    r"latam only|americas only|australia only|us based|usa based|u\.s\. based|"
    r"must be based in the us|united states|us residents|eu residents|"
    r"european union)\b", re.IGNORECASE)


def india_eligible(p: Posting, cfg: Config) -> str:
    region = f"{p.region_raw} {p.location_raw}".strip()
    if not region:
        return cfg.unknown_region_verdict
    if _INDIA_RE.search(region):
        return "Yes"
    if _WORLDWIDE_RE.search(region):
        return "Yes"
    # Restricted to a specific non-India region.
    if _EXCLUSIVE_RE.search(region):
        return "No"
    # Mentions specific countries but none is India -> likely region-locked.
    return cfg.unknown_region_verdict


# --------------------------------------------------------------------------- #
# Salary / stipend text
# --------------------------------------------------------------------------- #
def _to_number(val) -> Optional[float]:
    """Coerce int/float/str (with commas/currency) to a number, else None."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[,\s$₹€£]", "", str(val))
    try:
        return float(cleaned)
    except (ValueError, TypeError):
        return None


def salary_display(p: Posting) -> str:
    if p.salary_raw:
        return p.salary_raw.strip()
    lo, hi = _to_number(p.salary_min), _to_number(p.salary_max)
    if lo is None and hi is None:
        return ""
    cur = p.salary_currency or "$"
    # `is not None` so a legitimate 0 isn't dropped; order so min<=max.
    if lo is not None and hi is not None:
        lo, hi = sorted((lo, hi))
        return f"{cur}{int(lo):,}–{cur}{int(hi):,}"
    one = lo if lo is not None else hi
    return f"{cur}{int(one):,}"


# --------------------------------------------------------------------------- #
# Freshness / deadlines
# --------------------------------------------------------------------------- #
def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Coerce a possibly-naive datetime to aware UTC so arithmetic never crashes."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def freshness_label(posted: Optional[datetime]) -> str:
    posted = _as_utc(posted)
    if posted is None:
        return "Unknown"
    days = (now_utc() - posted).days
    if days <= 0:
        return "🔥 Today"
    if days == 1:
        return "🔥 1 day ago"
    if days <= 2:
        return "Very fresh (≤2d)"
    if days <= 7:
        return "This week"
    if days <= 14:
        return "≤2 weeks"
    if days <= 30:
        return "This month"
    return f"Older ({days}d)"


def closing_soon(deadline: Optional[datetime], within_days: int) -> str:
    deadline = _as_utc(deadline)
    if deadline is None:
        return ""
    days = (deadline - now_utc()).days
    if days < 0:
        return "Closed"
    if days <= within_days:
        return f"⚠️ {days}d left"
    return "No"


# --------------------------------------------------------------------------- #
# Graduation batch
# --------------------------------------------------------------------------- #
def graduation_batch(p: Posting) -> str:
    """Prefer an explicit batch in the text; otherwise infer from the run date."""
    text = f"{p.description_text or ''} {p.title or ''}"
    m = classify._BATCH_RE.search(text) or classify._BATCH_RE_REV.search(text)
    if m:
        raw = m.group(1)
        years = set(re.findall(r"20\d{2}", raw))
        # Expand 2-digit tails like "2023-24"/"2023/25" -> 2024 / 2025.
        for tail in re.findall(r"20\d{2}\s*[-/&,]\s*(\d{2})\b", raw):
            years.add("20" + tail)
        if years:
            return " / ".join(sorted(years))
    # Inferred: "just passout" => this year and the one on either side.
    y = now_utc().year
    return f"{y - 1} / {y} / {y + 1} (inferred)"


# --------------------------------------------------------------------------- #
# Full enrichment + row assembly
# --------------------------------------------------------------------------- #
def enrich(p: Posting, cfg: Config) -> Posting:
    # Normalize numeric salary bounds up-front so downstream consumers never see
    # an inverted min > max (B17). salary_display renders from the same values.
    lo_n, hi_n = _to_number(p.salary_min), _to_number(p.salary_max)
    if lo_n is not None and hi_n is not None and lo_n > hi_n:
        lo_n, hi_n = hi_n, lo_n
    p.salary_min, p.salary_max = lo_n, hi_n

    p.opportunity_type = classify.detect_opportunity_type(p)
    fresher, reason = classify.is_fresher(p, cfg.fresher_max_years)
    p.is_fresher = fresher
    p.fresher_reason = reason

    p.role_category = classify.role_category(p)
    p.work_mode = classify.work_mode(p)
    p.india_eligible = india_eligible(p, cfg)
    p.required_skills = classify.extract_skills(p)
    p.salary_display = salary_display(p)
    p.freshness = freshness_label(p.posted_date)
    p.closing_soon = closing_soon(p.deadline, cfg.closing_soon_days)
    p.graduation_batch = graduation_batch(p)

    yrs = classify.parse_min_experience_years(p.description_text, p.title)
    if p.opportunity_type == "Internship":
        p.experience_required = "Internship (0 yrs)"
    elif yrs is not None:
        p.experience_required = "Fresher (0 yrs)" if yrs == 0 else f"{yrs} yr"
    elif p.seniority_raw:
        p.experience_required = p.seniority_raw.title()
    else:
        p.experience_required = "Fresher / entry-level"

    p.last_verified = now_utc()
    p.notes = f"src={p.source}; fresher={reason}"
    if p.salary_raw and (p.salary_min or p.salary_max):
        p.notes += "; salary parsed"
    return p


def _fmt_date(dt: Optional[datetime]) -> str:
    return dt.strftime("%Y-%m-%d") if dt else ""


def _fmt_dt(dt: Optional[datetime]) -> str:
    return dt.strftime("%Y-%m-%d %H:%M UTC") if dt else ""


def to_row(p: Posting, is_new: bool) -> Dict[str, str]:
    """Map an enriched Posting onto the exact output columns (as a dict)."""
    return {
        "New": "🆕" if is_new else "",
        "Company": p.company,
        "Role": p.title,
        "Role Category": p.role_category,
        "Opportunity Type": p.opportunity_type,
        "Location": p.location_raw or p.region_raw or "Remote",
        "Work Mode": p.work_mode,
        "India Eligible": p.india_eligible,
        "Graduation Batch": p.graduation_batch,
        "Experience Required": p.experience_required,
        "Required Skills": p.required_skills,
        "Salary / Stipend": p.salary_display,
        "Date Posted": _fmt_date(p.posted_date),
        "Freshness": p.freshness,
        "Deadline": _fmt_date(p.deadline),
        "Closing Soon": p.closing_soon,
        "Last Verified": _fmt_dt(p.last_verified),
        "Status": p.status,
        "Official Apply Link": p.apply_url,
        "Notes": p.notes,
    }


# Leading characters that spreadsheet apps interpret as a formula. Scraped
# job data is untrusted, so any cell starting with one of these is neutralized
# with a leading apostrophe before it reaches CSV or Google Sheets.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(value) -> str:
    """Neutralize CSV/Sheets formula injection from untrusted scraped text."""
    s = "" if value is None else str(value)
    if s and s[0] in _FORMULA_PREFIXES:
        return "'" + s
    return s


def row_as_list(row: Dict[str, str], columns: List[str]) -> List[str]:
    return [sanitize_cell(row.get(c, "")) for c in columns]
