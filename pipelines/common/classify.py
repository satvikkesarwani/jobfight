"""Classification: fresher detection, role category, work mode, India eligibility.

Pure functions over a Posting so they're easy to unit-test and reason about.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .models import Posting

# --------------------------------------------------------------------------- #
# Keyword banks
# --------------------------------------------------------------------------- #
FRESHER_POSITIVE = [
    "intern", "internship", "graduate", "new grad", "new-grad", "newgrad",
    "entry level", "entry-level", "entrylevel", "junior", "jr ", "jr.",
    "trainee", "apprentice", "apprenticeship", "fresher", "campus",
    "recent graduate", "early career", "early-career", "associate",
    "no experience", "0-1 year", "0 to 1 year", "0-2 year", "graduate program",
    "rotational program", "off campus", "off-campus",
]

# Hard seniority markers in a TITLE => never a fresher role.
HARD_SENIOR_TITLE = [
    "senior", "sr ", "sr.", "principal", "staff ", "lead ", "team lead",
    "tech lead", "architect", "director", "vp ", "vice president", "head of",
    "chief", "expert", " ii ", " iii", " iv ", "level 2", "level 3",
    "10+ years", "5+ years", "manager",  # 'manager' softened below via allow-list
]
# Allow-listed prefixes that rescue an otherwise-senior title (e.g. APM).
SENIOR_RESCUE = ["associate", "assistant", "junior", "graduate", "trainee", "jr"]

# Seniority labels coming from source metadata.
SENIOR_LABELS = {"senior", "mid", "mid-level", "midlevel", "lead", "principal",
                 "executive", "expert", "director", "manager"}
FRESHER_LABELS = {"junior", "entry", "entry-level", "entrylevel", "internship",
                  "intern", "graduate", "trainee", "associate"}
# Whole-word matchers so "senior associate" is senior (not fresher via substring).
_SENIOR_LABEL_RE = re.compile(
    r"\b(senior|sr|mid|mid-level|midlevel|lead|principal|executive|expert|"
    r"director|manager)\b", re.IGNORECASE)
_FRESHER_LABEL_RE = re.compile(
    r"\b(junior|entry|entry-level|entrylevel|internship|intern|graduate|"
    r"trainee|associate)\b", re.IGNORECASE)

INTERNSHIP_MARKERS = ["intern", "internship", "apprentice", "trainee", "co-op", "coop"]
_INTERN_RE = re.compile(
    r"\b(intern|internship|apprentice|apprenticeship|trainee|co[- ]?op)\b",
    re.IGNORECASE)

# Role category — ordered; first match wins.
ROLE_CATEGORIES: List[Tuple[str, List[str]]] = [
    ("Data / AI/ML", ["machine learning", " ml ", "ml engineer", "data scientist",
                       "data science", "data analyst", "data engineer", "analytics",
                       "artificial intelligence", " ai ", "nlp", "computer vision",
                       "deep learning", "llm", "mlops"]),
    ("Software Engineering", ["software", "developer", "engineer", "sde", "backend",
                              "back-end", "frontend", "front-end", "full stack",
                              "full-stack", "programmer", "java", "python", "node",
                              "react", "android", "ios", "mobile", "web developer",
                              "devops", " sre", "site reliability", "cloud", "platform",
                              "qa", "sdet", "test engineer", "embedded", "firmware"]),
    ("Design", ["designer", "ux", "ui ", "ui/ux", "product design", " graphic ",
                "graphic design", "visual design", "motion design", "brand design"]),
    ("Product", ["product manager", "product management", "associate product",
                 "product analyst", "product owner"]),
    ("Marketing / Growth", ["marketing", "seo", "content writer", "content marketing",
                            "social media", "growth", "copywriter", "brand", "community",
                            "email marketing", "performance marketing"]),
    ("Sales / BD", ["sales", "business development", "account executive", "account manager",
                    "inside sales", "sdr", "bdr", "partnerships"]),
    ("Finance / Accounting", ["finance", "financial", "accounting", "accountant",
                              "bookkeep", "fp&a", "audit", "tax "]),
    ("Operations / PM", ["operations", " ops", "program manager", "project manager",
                         "project coordinator", "supply chain", "logistics"]),
    ("HR / Recruiting", ["recruiter", "recruiting", "talent", "human resources", " hr ",
                         "people ops", "people operations"]),
    ("Customer Support", ["customer support", "customer success", "customer service",
                          "support specialist", "technical support", "help desk"]),
    ("Writing / Content", ["writer", "editor", "journalist", "technical writer"]),
]

# Common tech/skill tokens to pull out of tags/title when tags are thin.
SKILL_TOKENS = [
    "python", "java", "javascript", "typescript", "react", "node", "angular", "vue",
    "go", "golang", "rust", "c++", "c#", ".net", "php", "ruby", "rails", "django",
    "flask", "spring", "sql", "postgres", "mysql", "mongodb", "redis", "aws", "gcp",
    "azure", "docker", "kubernetes", "terraform", "git", "html", "css", "tailwind",
    "figma", "sketch", "pandas", "numpy", "pytorch", "tensorflow", "scikit", "spark",
    "hadoop", "tableau", "power bi", "excel", "salesforce", "hubspot", "seo", "sem",
    "android", "kotlin", "swift", "flutter", "graphql", "rest", "linux",
]

# Only match year-counts that clearly refer to an EXPERIENCE REQUIREMENT, so we
# don't trip on "4-year degree" etc. We capture the lower bound of each phrase.
# Pattern 0 captures BOTH bounds of a range ("1 to 3 years experience") so the
# fresher gate uses the UPPER bound — a role needing up to 3 years is not fresher.
_EXP_PATTERNS = [
    re.compile(r"(\d{1,2})\s*(?:\+|-|–|to)?\s*(\d{1,2})?\s*\+?\s*years?[\s’']*"
               r"(?:of\s+)?(?:relevant\s+|professional\s+|work\s+|industry\s+|"
               r"hands[- ]?on\s+)?experience", re.IGNORECASE),
    re.compile(r"(?:minimum|at\s*least|min\.?)\s+(?:of\s+)?(\d{1,2})\s*\+?\s*years?",
               re.IGNORECASE),
    re.compile(r"experience[:\s]+(?:of\s+)?(\d{1,2})\s*\+?\s*years?", re.IGNORECASE),
]
_NO_EXP_RE = re.compile(r"\b(no experience|0 years|zero experience|without experience|"
                        r"no prior experience|fresh graduate|freshers?|"
                        r"no experience (?:required|needed))\b", re.IGNORECASE)
# Trailing seniority marker in a title, e.g. "Account Executive 4", "Engineer III".
_TITLE_LEVEL_RE = re.compile(r"\b(?:ii|iii|iv|v|vi|[2-9]|1[0-9])\)?\s*$", re.IGNORECASE)

# Senior words matched as whole words anywhere in a title.
_SENIOR_WORD_RE = re.compile(
    r"\b(senior|sr|lead|principal|staff|director|vp|vice\s+president|head|chief|"
    r"architect|expert|manager|mgr)\b", re.IGNORECASE)
# Core senior words that even an 'associate/junior' prefix cannot rescue.
_SENIOR_CORE_RE = re.compile(
    r"\b(senior|sr|principal|staff|director|vp|vice\s+president|head|chief|"
    r"architect|expert)\b", re.IGNORECASE)
# Weak fresher markers acceptable in a TITLE only (noisy in descriptions).
_FRESHER_TITLE_RE = re.compile(
    r"\b(junior|jr|graduate|associate|trainee|apprentice|campus|intern|fresher)\b",
    re.IGNORECASE)
# Strong, unambiguous fresher markers acceptable ANYWHERE (title or description).
_STRONG_FRESHER_RE = re.compile(
    r"(new[- ]?grad|recent graduate|entry[- ]?level|0\s*[-to]{1,3}\s*1\s*years?|"
    r"no experience|freshers?\b|campus hire|graduate (?:program|programme|trainee|scheme)|"
    r"rotational program|early[- ]career|apprenticeship|internship|\bintern\b)",
    re.IGNORECASE)
_BATCH_RE = re.compile(
    r"(?:batch|class|pass(?:ing|ed)?[\s-]*out|graduat(?:e|ing|ion)|passout)\D{0,25}?"
    r"(20\d{2}(?:\s*[-/&,]\s*(?:20)?\d{2})*)",
    re.IGNORECASE,
)
# Reverse order: year(s) then the batch keyword, e.g. "2023-24 batch".
_BATCH_RE_REV = re.compile(
    r"(20\d{2}(?:\s*[-/&,]\s*(?:20)?\d{2})*)\s*"
    r"(?:batch|passout|pass\s*out|graduates?)",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- #
# Experience
# --------------------------------------------------------------------------- #
def parse_min_experience_years(*texts: str) -> Optional[int]:
    """Return the REQUIRED years of experience (highest lower-bound found).

    We take the max across all "N years experience"/"minimum N years" phrases:
    if any requirement is high, the role is not fresher — even if a lower number
    also appears elsewhere. Returns 0 for explicit "no experience", else None.
    """
    blob = " ".join(t for t in texts if t)
    if not blob:
        return None
    reqs = []
    for pat in _EXP_PATTERNS:
        for m in pat.finditer(blob):
            # Take the largest bound captured by this match (handles "1 to 3").
            nums = [int(g) for g in m.groups() if g and g.isdigit()]
            if nums:
                reqs.append(max(nums))
    if reqs:
        return max(reqs)
    if _NO_EXP_RE.search(blob):
        return 0
    return None


def _title_is_hard_senior(title_l: str) -> bool:
    if _TITLE_LEVEL_RE.search(title_l.strip()):
        return True
    if any(rescue in title_l for rescue in SENIOR_RESCUE):
        # 'associate/junior/graduate ...' rescues 'manager'/'lead', but NOT core senior.
        return bool(_SENIOR_CORE_RE.search(title_l))
    return bool(_SENIOR_WORD_RE.search(title_l))


# --------------------------------------------------------------------------- #
# Opportunity type / seniority
# --------------------------------------------------------------------------- #
def detect_opportunity_type(p: Posting) -> str:
    # Use title + employment type only — department tags cause false "Internship"
    # hits (e.g. an "Internship Program" department on a senior role).
    hay = f"{p.title or ''} {p.job_type_raw or ''}"
    if _INTERN_RE.search(hay):
        return "Internship"
    jt = (p.job_type_raw or "").lower()
    if "part" in jt:
        return "Part-time"
    if "contract" in jt or "freelance" in jt:
        return "Contract"
    if "temporary" in jt or "temp" in jt:
        return "Temporary"
    return "Full-time"


def is_fresher(p: Posting, max_years: int = 1) -> Tuple[bool, str]:
    """Decide whether a posting targets just-passed-out freshers. Returns (bool, reason)."""
    title_l = (p.title or "").lower()
    desc_l = (p.description_text or "").lower()
    sen = (p.seniority_raw or "").lower().strip()

    # A title literally naming an internship is always a fresher opportunity.
    if _INTERN_RE.search(title_l):
        return True, "internship"
    # A senior title always wins next (guards against internship-typed but
    # senior-titled mislabels like "... Senior Associate").
    if _title_is_hard_senior(title_l):
        return False, "senior title"
    if p.opportunity_type == "Internship":
        return True, "internship (type)"

    yrs = parse_min_experience_years(desc_l, title_l, p.job_type_raw)
    if yrs is not None and yrs > max_years:
        return False, f"requires {yrs}+ yrs"

    # Source seniority metadata is a strong signal when present. Check SENIOR
    # first and match whole words, so "Senior Associate" reads as senior (the
    # old substring test let "associate" win and mislabeled it fresher).
    if sen:
        if _SENIOR_LABEL_RE.search(sen):
            return False, f"seniority={sen}"
        if _FRESHER_LABEL_RE.search(sen):
            return True, f"seniority={sen}"
        # 'any'/'all' -> fall through to title/exp checks.

    # Strong, unambiguous fresher markers anywhere (title or description).
    if _STRONG_FRESHER_RE.search(title_l) or _STRONG_FRESHER_RE.search(desc_l):
        return True, "strong fresher signal"

    # Weaker markers accepted only in the TITLE (too noisy in descriptions,
    # e.g. "graduate degree" / "associate degree").
    if _FRESHER_TITLE_RE.search(title_l):
        return True, "fresher title"

    if yrs is not None and yrs <= max_years:
        return True, f"<= {max_years} yr requirement"

    # Fresher-focused boards (Internshala, Freshersworld, ...): a posting with
    # no explicit signal either way is still a fresher opportunity. Senior
    # titles / high experience requirements were already excluded above.
    if p.fresher_site:
        return True, "fresher-focused site"

    # Default: exclude to keep the sheet strictly fresher-focused.
    return False, "no fresher signal"


# --------------------------------------------------------------------------- #
# Role category / work mode / skills
# --------------------------------------------------------------------------- #
def role_category(p: Posting) -> str:
    hay = f" {(p.title or '').lower()} {' '.join((t or '').lower() for t in p.tags)} "
    for label, keywords in ROLE_CATEGORIES:
        if any(k in hay for k in keywords):
            return label
    return "Other"


def work_mode(p: Posting) -> str:
    hay = f"{p.title or ''} {p.location_raw or ''} {p.region_raw or ''}".lower()
    if "hybrid" in hay:
        return "Hybrid"
    if any(k in hay for k in ("on-site", "onsite", "in office", "in-office", "on site")):
        return "Onsite"
    if p.remote_flag or any(k in hay for k in ("remote", "anywhere", "worldwide",
                                               "work from home", "online")):
        return "Remote"
    # A concrete city/location with no remote signal -> Onsite.
    if (p.location_raw or "").strip():
        return "Onsite"
    return "Remote"


def extract_skills(p: Posting, limit: int = 10) -> str:
    seen: List[str] = []

    def add(tok: str) -> None:
        t = tok.strip()
        if not t:
            return
        low = t.lower()
        # drop tags that are really meta, not skills
        if low in {"remote", "full-time", "part-time", "contract", "internship",
                   "anywhere", "worldwide", "usa", "europe", "junior", "senior",
                   "entry-level", "new", "hiring"}:
            return
        if low not in [s.lower() for s in seen]:
            seen.append(t)

    for tag in p.tags:
        add(tag or "")
    hay = f"{p.title or ''} {p.description_text or ''}".lower()
    for tok in SKILL_TOKENS:
        if tok in hay:
            add(tok)
    return ", ".join(seen[:limit])
