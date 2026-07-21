"""Canonical job category buckets used for DB routing and email pre-filtering."""
from __future__ import annotations

import re
from typing import Iterable, List, Sequence


CATEGORIES = [
    ("software_development", "Software Development"),
    ("data_ai_ml", "Data / AI / ML"),
    ("business_analytics_bi", "Business Analytics / BI"),
    ("hr_recruiting", "HR / Recruiting"),
    ("operations_founders_office", "Operations / Founder's Office"),
    ("product_pm", "Product / PM"),
    ("marketing_growth", "Marketing / Growth"),
    ("sales_bd", "Sales / BD"),
    ("finance_accounting", "Finance / Accounting"),
    ("design_creative", "Design / UI / UX / Creative"),
    ("content_writing", "Content / Writing"),
    ("customer_success_support", "Customer Success / Support"),
    ("mechanical_core", "Mechanical / Core Engineering"),
    ("hardware_vlsi_embedded", "Hardware / VLSI / Embedded"),
    ("other", "Other"),
]

CATEGORY_BY_SLUG = {slug: name for slug, name in CATEGORIES}

ROLE_CATEGORY_TO_SLUG = {
    "Software Engineering": "software_development",
    "Data / AI/ML": "data_ai_ml",
    "HR / Recruiting": "hr_recruiting",
    "Operations / PM": "operations_founders_office",
    "Product": "product_pm",
    "Marketing / Growth": "marketing_growth",
    "Sales / BD": "sales_bd",
    "Finance / Accounting": "finance_accounting",
    "Design": "design_creative",
    "Writing / Content": "content_writing",
    "Customer Support": "customer_success_support",
    "Other": "other",
}

KEYWORDS = {
    "software_development": [
        "software", "sde", "backend", "back end", "back-end",
        "frontend", "front end", "front-end", "full stack", "full-stack",
        "mern", "web developer", "programmer", "java", "python developer",
        "node", "react", "angular", "vue", "javascript", "typescript",
        "android", "ios", "mobile", "qa", "sdet", "devops", "site reliability",
    ],
    "data_ai_ml": [
        "ai", "a.i", "aiml", "ai/ml", "artificial intelligence", "machine learning",
        "ml", "data science", "data scientist", "data engineer", "deep learning",
        "nlp", "llm", "generative ai", "genai", "computer vision", "mlops",
        "analytics engineer",
    ],
    "business_analytics_bi": [
        "data analyst", "data analytics", "business analyst", "business analytics",
        "bi analyst", "business intelligence", "power bi", "tableau", "mis",
        "reporting analyst", "excel analyst", "analista de dados",
    ],
    "hr_recruiting": [
        "hr", "human resources", "recruiter", "recruiting", "recruitment",
        "talent acquisition", "talent", "people ops", "people operations",
    ],
    "operations_founders_office": [
        "operations", "business operations", "revenue operations", "product operations",
        "founder's office", "founders office", "process improvement", "logistics",
        "supply chain", "program coordinator", "project coordinator",
    ],
    "product_pm": [
        "product manager", "product management", "associate product", "product analyst",
        "product owner", "product intern", "apm",
    ],
    "marketing_growth": [
        "marketing", "growth", "seo", "social media", "performance marketing",
        "content marketing", "brand", "community", "ambassador", "email marketing",
    ],
    "sales_bd": [
        "sales", "business development", "bd", "inside sales", "partnership",
        "account executive", "sdr", "bdr",
    ],
    "finance_accounting": [
        "finance", "financial", "accounting", "accountant", "audit", "tax",
        "bookkeeping", "wealth management", "investment",
    ],
    "design_creative": [
        "ui", "ux", "ui/ux", "designer", "graphic", "motion", "video editor",
        "audio editor", "visual", "figma", "creative", "brand design",
    ],
    "content_writing": [
        "writer", "writing", "editor", "copywriter", "journalist", "blog",
        "technical writer", "content",
    ],
    "customer_success_support": [
        "customer success", "customer support", "customer service", "support",
        "technical support", "help desk", "client success",
    ],
    "mechanical_core": [
        "mechanical", "mechatronics", "cad", "solidworks", "autocad", "manufacturing",
        "production engineer", "quality engineer", "maintenance engineer", "civil",
        "site engineering", "construction",
    ],
    "hardware_vlsi_embedded": [
        "vlsi", "rtl", "asic", "soc", "fpga", "verilog", "systemverilog",
        "design verification", "physical design", "embedded", "firmware",
        "electronics", "electrical", "hardware", "iot",
    ],
}

ROLE_EXPANSIONS = {
    "data_ai_ml": {
        "triggers": [
            "ai", "ai engineer", "ai/ml", "aiml", "artificial intelligence",
            "machine learning", "ml engineer", "ml", "data science",
            "data scientist", "generative ai", "genai", "llm",
        ],
        "related": [
            "ai intern", "ai engineer intern", "ai engineer internship",
            "ml intern", "machine learning intern", "machine learning internship",
            "data science intern", "data science internship", "data scientist intern",
            "data engineer intern", "data engineer internship", "python intern",
            "python development", "generative ai intern", "genai intern",
            "ai content", "ai product intern", "ai product internship",
            "prompt engineer", "ai prompt engineer", "computer vision intern",
            "nlp intern", "ai developer", "ai development", "research support",
        ],
    },
    "software_development": {
        "triggers": [
            "software engineer", "software developer", "software development", "sde",
            "developer internship",
        ],
        "related": [
            "software intern", "software engineer intern", "software developer intern",
            "software developer internship", "software engineering internship",
            "software development internship", "software development engineering",
            "sde intern", "sde internship", "developer internship",
        ],
        "groups": [
            {
                "triggers": [
                    "frontend", "front end", "web developer", "web development",
                    "full stack", "full-stack", "mern", "react", "node", "javascript",
                    "nextjs", "next.js",
                ],
                "related": [
                    "software developer internship", "software development internship",
                    "software development engineering",
                    "frontend developer intern", "frontend developer internship",
                    "frontend internship", "front end development",
                    "front end developer internship", "full stack developer intern",
                    "full stack developer internship", "full stack development",
                    "full-stack development", "web development",
                    "web development internship", "web developer intern",
                    "web developer internship", "web application development",
                    "ai assisted web application development",
                    "mern stack developer internship", "react developer internship",
                    "react.js developer internship", "nextjs frontend internship",
                    "next.js frontend internship",
                ],
            },
            {
                "triggers": ["backend", "back end", "back-end"],
                "related": [
                    "backend developer intern", "backend developer internship",
                    "backend engineer intern", "backend engineer internship",
                ],
            },
            {
                "triggers": ["python developer", "python development", "java developer", "java development"],
                "related": ["python development", "python intern", "java development", "java intern"],
            },
            {
                "triggers": ["devops", "site reliability", "sre"],
                "related": ["devops intern", "devops internship", "sre intern"],
            },
        ],
    },
    "business_analytics_bi": {
        "triggers": [
            "data analyst", "data analytics", "business analyst", "business analytics",
            "bi analyst", "business intelligence", "power bi", "tableau", "mis",
        ],
        "related": [
            "data analyst intern", "data analytics intern", "business analyst intern",
            "business analytics intern", "bi intern", "business intelligence intern",
            "power bi intern", "tableau intern", "mis intern", "reporting analyst intern",
            "analytics intern", "excel intern", "data analytics", "business analytics",
            "data analysis", "business analysis", "market analyst intern",
            "regulation analyst intern",
        ],
    },
    "hr_recruiting": {
        "triggers": [
            "hr", "human resources", "recruitment", "recruiter",
            "talent acquisition", "people operations",
        ],
        "related": [
            "hr intern", "hr internship", "human resources intern",
            "human resources internship", "recruitment intern",
            "talent acquisition intern", "people operations intern",
            "hr operations", "hr executive", "hr generalist",
        ],
    },
    "operations_founders_office": {
        "triggers": [
            "operations", "business operations", "founder's office",
            "founders office", "customer success", "process improvement",
        ],
        "related": [
            "operations intern", "operations internship", "business operations intern",
            "founder's office internship", "founders office internship",
            "product operations intern", "customer success intern",
            "operations associate", "process improvement intern",
        ],
    },
    "product_pm": {
        "triggers": ["product manager", "product management", "product analyst", "apm"],
        "related": [
            "product intern", "product internship", "product management intern",
            "associate product manager", "product analyst intern", "apm intern",
            "product operations intern",
        ],
    },
    "marketing_growth": {
        "triggers": ["marketing", "growth", "seo", "social media", "content marketing"],
        "related": [
            "marketing intern", "marketing internship", "growth intern", "seo intern",
            "social media intern", "content marketing intern", "performance marketing intern",
            "brand intern", "community intern", "digital marketing intern",
            "marketing", "digital marketing", "social media marketing",
            "search engine optimization", "seo", "content and social media marketing",
            "influencer marketing", "sales and marketing", "growth internship",
            "community management internship",
        ],
    },
    "sales_bd": {
        "triggers": ["sales", "business development", "bd", "inside sales", "partnership"],
        "related": [
            "sales intern", "sales internship", "business development intern",
            "bd intern", "inside sales intern", "partnerships intern",
            "sales development representative", "sdr intern",
        ],
    },
    "finance_accounting": {
        "triggers": ["finance", "accounting", "accountant", "audit", "tax"],
        "related": [
            "finance intern", "finance internship", "accounting intern",
            "accounts intern", "audit intern", "tax intern", "financial analyst intern",
            "wealth management intern", "finance", "finance trainee",
            "finance & accounting", "finance and accounting", "accounting",
            "accounting & tally", "accounting and tally", "accounting & taxation",
            "accounting and taxation", "accounting & bookkeeping",
            "accounting and bookkeeping", "financial analyst", "investment advisory",
            "investment banker", "cfo office", "working student finance",
            "founders associate finance", "wealth management operations",
        ],
    },
    "design_creative": {
        "triggers": [
            "ui designer", "ux designer", "ui/ux", "graphic designer",
            "video editor", "motion designer", "audio editor",
        ],
        "related": [
            "ui intern", "ux intern", "ui/ux intern", "product design intern",
            "graphic design intern", "graphic designer intern", "video editor intern",
            "motion design intern", "visual design intern", "creative intern",
            "graphic design", "graphic designer", "ui/ux design", "ui ux design",
            "ui/ux internship", "ui ux internship", "ui/ux developer internship",
            "video editor", "video editing", "video editing/making",
            "reel editor", "reel creator", "social media creative intern",
            "graphic design and social media management",
        ],
    },
    "content_writing": {
        "triggers": ["content", "writer", "copywriter", "editor", "technical writer"],
        "related": [
            "content writing intern", "content writer intern", "copywriting intern",
            "editorial intern", "blog writing", "technical writing intern",
            "ai content", "seo content intern", "content writing", "content writer",
            "content creator", "content creator internship", "content creation",
            "content creation / writer internship", "short-form video content creator",
            "ai content & video generation", "technical content engineer internship",
            "content and social media marketing",
        ],
    },
    "customer_success_support": {
        "triggers": ["customer support", "customer success", "technical support", "support"],
        "related": [
            "customer success intern", "customer support intern", "technical support intern",
            "client success intern", "support associate", "customer service intern",
        ],
    },
    "mechanical_core": {
        "triggers": ["mechanical", "cad", "solidworks", "autocad", "manufacturing"],
        "related": [
            "mechanical intern", "mechanical internship", "mechanical engineer intern",
            "cad intern", "solidworks intern", "autocad intern", "manufacturing intern",
            "production intern", "quality engineer intern", "maintenance intern",
        ],
    },
    "hardware_vlsi_embedded": {
        "triggers": ["vlsi", "embedded", "firmware", "rtl", "asic", "electronics", "iot"],
        "related": [
            "vlsi intern", "design verification intern", "rtl intern", "asic intern",
            "physical design intern", "embedded intern", "embedded systems intern",
            "firmware intern", "electronics intern", "hardware intern", "iot intern",
        ],
    },
}

_WORDY = re.compile(r"^[a-z0-9+#./-]+(?:\s+[a-z0-9+#./-]+)*$")


def _haystack(*parts: object) -> str:
    return " ".join(str(p or "").lower() for p in parts)


def _matches_keyword(hay: str, keyword: str) -> bool:
    k = keyword.lower().strip()
    if not k:
        return False
    if len(k) <= 3 and _WORDY.match(k):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", hay))
    return k in hay


def assign_categories(*, title: str = "", description: str = "", role_category: str = "",
                      required_skills: str = "", tags: Sequence[str] | str = ()) -> List[str]:
    """Return canonical category slugs for a job, most-specific first.

    A job can belong to multiple buckets. The old single `role_category` remains
    the display fallback, while this function powers the DB folder structure.
    """
    if isinstance(tags, str):
        tags_text = tags
    else:
        tags_text = " ".join(tags)
    # Folder routing should be high precision. Descriptions often contain broad
    # boilerplate ("we build software", "support our operations") that makes
    # unrelated jobs bleed into the wrong bucket, so use title + structured
    # labels/skills/tags for assignment.
    hay = _haystack(title, required_skills, tags_text)

    slugs: List[str] = []
    mapped = ROLE_CATEGORY_TO_SLUG.get(role_category)

    for slug, words in KEYWORDS.items():
        if any(_matches_keyword(hay, word) for word in words):
            if slug not in slugs:
                slugs.append(slug)

    # The legacy single role_category is a useful fallback, but some old
    # classifier rules are intentionally broad ("engineer" can mean software,
    # civil, customer success, VLSI, etc.). Prefer direct taxonomy keyword hits.
    if mapped and mapped not in slugs and (not slugs or mapped != "software_development"):
        slugs.append(mapped)

    if not slugs:
        slugs.append("other")
    if "other" in slugs and len(slugs) > 1:
        slugs = [s for s in slugs if s != "other"]
    return slugs


def bucket_for_job(*, title: str = "", opportunity_type: str = "") -> str:
    hay = _haystack(title, opportunity_type)
    return "internship" if re.search(r"\bintern(ship)?\b", hay) else "fresher_job"


def categories_for_role_terms(roles: str | Iterable[str]) -> List[str]:
    """Map subscriber role preferences to category slugs for coarse SQL gating."""
    if isinstance(roles, str):
        terms = [t.strip() for t in roles.split(",") if t.strip()]
    else:
        terms = [str(t).strip() for t in roles if str(t).strip()]
    slugs: List[str] = []
    for term in terms:
        hay = term.lower()
        for slug, words in KEYWORDS.items():
            if any(_matches_keyword(hay, word) for word in words):
                if slug not in slugs:
                    slugs.append(slug)
        mapped = ROLE_CATEGORY_TO_SLUG.get(term)
        if mapped and mapped not in slugs:
            slugs.append(mapped)
    return slugs


def expand_role_terms(roles: str | Iterable[str]) -> List[str]:
    """Expand requested roles into close adjacent title phrases.

    This is intentionally title-oriented. The mailer still requires title
    matches and can combine this with category buckets and quality thresholds.
    """
    if isinstance(roles, str):
        terms = [t.strip().lower() for t in roles.split(",") if t.strip()]
    else:
        terms = [str(t).strip().lower() for t in roles if str(t).strip()]
    out: List[str] = []
    for term in terms:
        if term not in out:
            out.append(term)
    blob = " ".join(terms)
    for spec in ROLE_EXPANSIONS.values():
        if any(_matches_keyword(blob, trigger) for trigger in spec["triggers"]):
            for related in spec["related"]:
                if related not in out:
                    out.append(related)
        for group in spec.get("groups", []):
            if any(_matches_keyword(blob, trigger) for trigger in group["triggers"]):
                for related in group["related"]:
                    if related not in out:
                        out.append(related)
    return out
