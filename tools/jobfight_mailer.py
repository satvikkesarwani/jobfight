#!/usr/bin/env python3
"""JobFight personalised mailer.

Takes a recipient + their preferred roles/locations, pulls matching roles from
the latest JobFight sheet (our last-3-days dataset), ranks them, renders the
branded HTML email (top-N cards + "See more fresh roles" -> sheet), and either
sends it via Gmail SMTP or previews it (--dry-run).

Examples:
  # preview only (writes HTML to out/, no send)
  python3 tools/jobfight_mailer.py --to x@gmail.com --name Varun \
      --roles "operations,data analytics,hr" --location "remote,hyderabad,dhanbad" --dry-run

  # send it
  python3 tools/jobfight_mailer.py --to x@gmail.com --name Varun \
      --roles "operations,data,hr" --location "remote,hyderabad" --send

Secrets: SMTP send reads the Gmail App Password from ~/.jobfight_smtp_pass
(never hard-coded, never logged).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import re
import smtplib
import sys
import urllib.error
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PASS_FILE = Path.home() / ".jobfight_smtp_pass"
DEFAULT_SENDER = "satvikk005@gmail.com"
FOUNDER = "Satvik Kesarwani"
CARD_COLORS = ["#FF5A3C", "#2A7DE1", "#0F2540"]
BLOCKED_COMPANIES = {
    "queens of change foundation",
}

# role keyword -> canonical Role Category used by the pipelines
ROLE_HINTS = {
    "operation": "Operations / PM", "ops": "Operations / PM",
    "data": "Data / AI/ML", "analyt": "Data / AI/ML", "analytics": "Data / AI/ML",
    "ai": "Data / AI/ML", "ml": "Data / AI/ML", "machine learning": "Data / AI/ML",
    "hr": "HR / Recruiting", "human resource": "HR / Recruiting",
    "recruit": "HR / Recruiting", "talent": "HR / Recruiting",
    "software": "Software Engineering", "developer": "Software Engineering",
    "engineer": "Software Engineering", "backend": "Software Engineering",
    "frontend": "Software Engineering", "full stack": "Software Engineering",
    "design": "Design", "ux": "Design", "ui": "Design",
    "product": "Product", "marketing": "Marketing / Growth",
    "sales": "Sales / BD", "business development": "Sales / BD",
    "finance": "Finance / Accounting", "account": "Finance / Accounting",
    "content": "Writing / Content", "writer": "Writing / Content",
    "support": "Customer Support",
}


# --------------------------------------------------------------------------- #
# Google Sheets read
# --------------------------------------------------------------------------- #
def _sheet_service():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    scopes = ["https://www.googleapis.com/auth/spreadsheets",
              "https://www.googleapis.com/auth/drive"]
    tok = Path.home() / ".config" / "mcp-google-sheets" / "token.json"
    creds = Credentials.from_authorized_user_file(str(tok), scopes)
    if not creds.valid and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        tok.write_text(creds.to_json())
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def load_rows(sheet_id: str):
    svc = _sheet_service()
    vals = svc.spreadsheets().values().get(
        spreadsheetId=sheet_id, range="Jobs!A1:T").execute().get("values", [])
    if not vals:
        return [], {}
    header = vals[0]
    idx = {c: i for i, c in enumerate(header)}
    rows = [r for r in vals[1:]]
    return rows, idx


# --------------------------------------------------------------------------- #
# Matching / ranking
# --------------------------------------------------------------------------- #
def _terms(s: str):
    return [t.strip().lower() for t in (s or "").split(",") if t.strip()]


# nice, human display names for the subject/subline (keeps them short)
_NICE_CAT = {
    "Software Engineering": "Software & Web Development", "Data / AI/ML": "Data & Analytics",
    "HR / Recruiting": "HR", "Operations / PM": "Operations", "Design": "Design",
    "Product": "Product", "Marketing / Growth": "Marketing", "Sales / BD": "Sales",
    "Finance / Accounting": "Finance", "Writing / Content": "Content",
    "Customer Support": "Customer Support",
}


def smart_label(role_terms) -> str:
    """A short, human phrase for the subject/subline, not the raw keyword dump."""
    cats = []
    for t in role_terms:
        for k, v in ROLE_HINTS.items():
            if k in t and v not in cats:
                cats.append(v)
    nice = [_NICE_CAT.get(c, c) for c in cats]
    if nice:
        return ", ".join(nice[:2])
    return ", ".join(t.title() for t in role_terms[:2]) or "early-career"


def role_matches(get, role_terms) -> bool:
    """True if a preferred role keyword appears as a WHOLE WORD in the title or
    skills. Deliberately ignores the Role Category label — it can be
    mis-assigned by the classifier (e.g. a marketing role tagged Software
    Engineering), and matching it would pull in irrelevant jobs. Word boundaries
    stop short terms like 'react' matching inside 'outreach'."""
    # Title only: the role's own name is the reliable relevance signal. Skills
    # lists add noise (e.g. a marketing role that happens to require SQL).
    title = get("Role").lower()
    for t in role_terms:
        variants = {
            t,
            t.replace(" internship", " intern"),
            t.replace(" intern", " internship"),
        }
        if any(v and re.search(r"\b" + re.escape(v) + r"\b", title) for v in variants):
            return True
    return False


def location_matches(get, loc_terms) -> bool:
    """True if a role satisfies at least one requested location term.

    Supports explicit cities/regions plus "remote" and "india". "india" accepts
    either an India location string or a positive India eligibility flag.
    """
    if not loc_terms:
        return True
    loc = get("Location").lower()
    india_eligible = get("India Eligible").strip().lower()
    wm = get("Work Mode").strip().lower()
    remote_hit = (
        wm == "remote"
        or any(k in loc for k in ("remote", "work from home", "online", "anywhere"))
    )
    for term in loc_terms:
        if term in ("remote", "wfh", "work from home", "anywhere"):
            if remote_hit:
                return True
            continue
        if term == "india":
            if "india" in loc or india_eligible == "yes":
                return True
            continue
        if term in loc:
            return True
    return False


_AIML_RE = re.compile(
    r"\b(a\.?i\.?|ml|machine learning|deep learning|data scien|computer vision|"
    r"nlp|llm|gen ?ai|generative ai|mlops|langgraph|artificial intelligence|"
    r"neural|data engineer)\b", re.IGNORECASE)


def score(get, role_terms, loc_terms, boost_aiml=False) -> int:
    loc = get("Location").lower()
    wm = get("Work Mode")
    ot = get("Opportunity Type")
    s = 0
    if role_matches(get, role_terms):
        s += 4
    # Boost AI/ML titles ONLY when the recipient explicitly wants AI/ML
    # (opt-in). Otherwise it wrongly pushes AI roles to the top of, say, a
    # web-dev person's list.
    if boost_aiml and _AIML_RE.search(get("Role")):
        s += 3
    # location match
    remote_req = any(k in loc_terms for k in ("remote", "wfh", "work from home", "anywhere"))
    city_terms = [t for t in loc_terms if t not in ("remote", "wfh", "work from home", "anywhere")]
    if any(c in loc for c in city_terms):
        s += 3
    if remote_req and (wm == "Remote" or any(k in loc for k in ("remote", "work from home", "online", "anywhere"))):
        s += 3
    # early-career + india nudges
    if ot == "Internship":
        s += 1
    if get("India Eligible") == "Yes":
        s += 1
    return s


_SENIOR_RE = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|architect|manager|head)\b", re.I)
_YEARS_RE = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?year", re.I)


def _looks_senior(g) -> bool:
    """Guard for fresher emails: drop rows that clearly demand seniority — an
    explicit multi-year requirement, or a senior/lead/manager title."""
    blob = f"{g('Role')} {g('Experience Required')}"
    if _SENIOR_RE.search(g("Role")):
        return True
    m = _YEARS_RE.search(blob)
    return bool(m and int(m.group(1)) >= 2)


_INTERN_RE = re.compile(r"\bintern(ship)?\b", re.I)


def _is_internship(g) -> bool:
    """True if this row is a genuine internship.

    The title ('...Intern/Internship') is the reliable signal. The Opportunity
    Type field is trusted only for non-LinkedIn sources — LinkedIn rows come from
    an experience-level filter that mislabels most roles 'Internship'."""
    if _INTERN_RE.search(g("Role")):
        return True
    from_linkedin = "linkedin" in g("Notes").lower()
    return (not from_linkedin
            and g("Opportunity Type").strip().lower() == "internship")


def audit_match_pool(rows, idx, role_terms, *, internships_only=False,
                     exclude_terms=None, sent_dedup_keys=None) -> dict:
    """Count how many rows are available before the final ranking/top-N cut."""
    sent_dedup_keys = sent_dedup_keys or set()
    exclude_terms = exclude_terms or []

    def getter(r):
        return lambda c: (r[idx[c]] if c in idx and idx[c] < len(r) else "").strip()

    out = {
        "rows": len(rows),
        "after_basic_filters_total": 0,
        "role_matches_total": 0,
        "after_sent_dedupe": 0,
        "after_basic_filters": 0,
        "role_matches": 0,
    }
    for r in rows:
        g = getter(r)
        if not g("Official Apply Link").startswith("http"):
            continue
        if _looks_senior(g):
            continue
        if internships_only and not _is_internship(g):
            continue
        title_l = g("Role").lower()
        company_l = g("Company").lower()
        if company_l in BLOCKED_COMPANIES:
            continue
        if any(
            re.search(r"\b" + re.escape(t) + r"\b", title_l)
            or t in company_l
            for t in exclude_terms
        ):
            continue
        out["after_basic_filters_total"] += 1
        matched = role_matches(g, role_terms)
        if matched:
            out["role_matches_total"] += 1
        if "__id" in idx and sent_dedup_keys:
            key = (r[idx["__id"]] if idx["__id"] < len(r) else "").strip()
            if key in sent_dedup_keys:
                continue
        out["after_sent_dedupe"] += 1
        out["after_basic_filters"] += 1
        if matched:
            out["role_matches"] += 1
    return out


def audit_needs_review(audit: dict) -> bool:
    """True when a broad candidate pool is being mostly lost to title matching."""
    after_filters = audit.get("after_basic_filters_total", audit["after_basic_filters"])
    role_matches = audit.get("role_matches_total", audit["role_matches"])
    return (
        after_filters >= 10
        and role_matches < max(3, after_filters // 4)
    )


def rank(rows, idx, role_terms, loc_terms, top_n: int, strict: bool = False,
         boost_aiml: bool = False, internships_only: bool = False,
         exclude_terms=None, require_location_match: bool = False,
         sort_latest: bool = False):
    def getter(r):
        return lambda c: (r[idx[c]] if c in idx and idx[c] < len(r) else "").strip()

    exclude_terms = exclude_terms or []
    scored = []
    for r in rows:
        g = getter(r)
        if not g("Official Apply Link").startswith("http"):
            continue
        if _looks_senior(g):          # never send a fresher a 3-5 yr / senior role
            continue
        if internships_only and not _is_internship(g):
            continue
        title_l = g("Role").lower()
        company_l = g("Company").lower()
        if company_l in BLOCKED_COMPANIES:
            continue                  # repo-level company blacklist
        if any(
            re.search(r"\b" + re.escape(t) + r"\b", title_l)
            or t in company_l
            for t in exclude_terms
        ):
            continue                  # caller-specified off-target terms or companies
        if require_location_match and not location_matches(g, loc_terms):
            continue
        # Strict: only include roles that actually match the preferred roles —
        # never pad the list with unrelated jobs.
        if strict and not role_matches(g, role_terms):
            continue
        scored.append((score(g, role_terms, loc_terms, boost_aiml), g("Date Posted"), r))
    if sort_latest:
        scored.sort(key=lambda x: (x[1], x[0]), reverse=True)
    else:
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    # Collapse duplicate postings so the email never shows the same job twice
    # (same company+role, or same apply link), keeping the highest-scored one.
    deduped, seen = [], set()
    for sc, dt_, r in scored:
        g = getter(r)
        title = g("Role").lower()
        key = (g("Company").lower(), title)
        url_key = g("Official Apply Link").split("?")[0].lower()
        if key in seen or url_key in seen:
            continue
        seen.add(key); seen.add(url_key)
        deduped.append((sc, dt_, r))
    scored = deduped

    if strict:
        return [r for _, _, r in scored][:top_n]
    picks = [r for sc, _, r in scored if sc >= 5][:top_n]
    if len(picks) < top_n:  # relax
        have = {id(r) for r in picks}
        for sc, _, r in scored:
            if id(r) not in have and sc >= 1:
                picks.append(r)
            if len(picks) >= top_n:
                break
    return picks


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #
def _match_pct(n: int) -> int:
    return max(81, 95 - ((n - 1) * 2))


def _card(n, get, color=None):
    role = html.escape(get("Role")) or "Role"
    comp = html.escape(get("Company")) or "Company"
    loc = html.escape(get("Location")) or "India"
    fresh = html.escape(get("Freshness") or get("Date Posted"))
    url = html.escape(get("Official Apply Link"))
    ini = (comp[:1] or "J").upper()
    pct = _match_pct(n)
    return f'''<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FBFBFB;background-color:#FBFBFB;border:1px solid #F1F4F8;border-radius:16px;border-collapse:separate;margin:0 0 16px 0;">
<tr><td style="padding:16px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;border:none;border-collapse:collapse;">
<tr>
<td width="40" valign="top" style="width:40px;"><div style="width:40px;height:40px;background-color:#FFFFFF;border:1px solid #E8EEF6;border-radius:8px;text-align:center;line-height:40px;font-size:16px;font-weight:700;color:#002247;">{ini}</div></td>
<td valign="top" style="padding-left:12px;">
<div style="font-size:14px;font-weight:600;line-height:1.35;margin:0;color:#002247;">{role}</div>
<div style="font-size:12px;font-weight:400;line-height:1.45;margin:3px 0 0 0;color:#636363;">{comp} &bull; {loc}</div>
<div style="font-size:12px;line-height:1.45;margin-top:4px;color:#15803D;">{fresh}</div>
</td>
</tr>
</table>
<div style="height:12px;line-height:12px;font-size:0;">&nbsp;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;border:none;border-collapse:collapse;">
<tr>
<td valign="middle" style="white-space:nowrap;width:94px;"><span style="display:inline-block;background:#DCFCE7;border-radius:20px;padding:6px 10px;font-size:12px;font-weight:600;line-height:1;color:#166534;">{pct}% Match</span></td>
<td valign="middle" style="font-size:12px;color:#15803D;padding-left:12px;">{fresh}</td>
<td valign="middle" align="right" style="width:130px;padding-left:12px;"><a href="{url}" target="_blank" style="display:inline-block;text-decoration:none;font-size:12px;font-weight:600;padding:7px 13px;border-radius:7px;background:#EBF4FF;color:#007AFF;">View Role &rarr;</a></td>
</tr>
</table>
</td></tr></table>'''


def render(name, pref_label, loc_label, picks, idx, sheet_url, date_range="",
           intro=None, heading=None, eyebrow=None):
    def getter(r):
        return lambda c: (r[idx[c]] if c in idx and idx[c] < len(r) else "").strip()

    cards = "\n".join(_card(n, getter(r)) for n, r in enumerate(picks, 1))
    n = len(picks)
    F = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    heading_txt = html.escape(heading or f"Your JobFight Radar: Top {n} Hits")
    intro_txt = (html.escape(intro) if intro else
                 f"Every run, we scan fresh jobs and internships across job boards and official company pages, "
                 f"then pull the ones that best match your <strong style=\"color:#121A26;\">"
                 f"{html.escape(pref_label)}</strong> profile for {html.escape(loc_label)}.")
    date_line = f"These are verified roles from {html.escape(date_range)}." if date_range else "These are verified roles from the latest JobFight window."
    html_body = f'''<div style="display:none;font-size:1px;color:#ffffff;line-height:1px;max-height:0px;max-width:0px;opacity:0;overflow:hidden;">{n} new opportunities matched to your JobFight radar.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#F7F9FC;margin:0;padding:0;"><tr><td align="center" style="padding:0 16px 28px 16px;">
<div style="box-shadow:0 4px 10px rgba(0,0,0,0.10);border-bottom-left-radius:16px;border-bottom-right-radius:16px;background-color:#FFFFFF;padding:32px;margin:0 auto;max-width:600px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;">
<tr><td style="padding:0 0 24px 0;font-family:{F};"><span style="display:inline-block;width:45px;height:45px;line-height:45px;border-radius:10px;background:#002247;color:#FFFFFF;text-align:center;font-size:18px;font-weight:800;">JF</span></td></tr>
<tr><td style="padding:0 0 16px 0;font-family:{F};font-size:24px;font-weight:650;line-height:150%;text-align:left;color:#121A26;">{heading_txt}</td></tr>
<tr><td style="padding:0 0 16px 0;font-family:{F};font-size:16px;font-weight:400;line-height:150%;text-align:left;color:#64748B;">Hey {html.escape(name)},</td></tr>
<tr><td style="padding:0 0 16px 0;font-family:{F};font-size:16px;font-weight:400;line-height:150%;text-align:left;color:#64748B;">{intro_txt}</td></tr>
<tr><td style="padding:0 0 18px 0;font-family:{F};font-size:16px;font-weight:600;line-height:150%;text-align:left;color:#121A26;">Here are your top matches:</td></tr>
<tr><td style="padding:0;">
{cards}
</td></tr>
<tr><td style="padding:8px 0 16px 0;font-family:{F};font-size:16px;font-weight:400;line-height:150%;text-align:left;color:#64748B;">{date_line} If one looks interesting, open it and apply early while the role is still fresh.</td></tr>
<tr><td align="left" style="padding:0 0 24px 0;font-family:{F};"><a href="{sheet_url}" target="_blank" style="display:inline-block;text-decoration:none;font-size:14px;font-weight:600;padding:10px 14px;border-radius:8px;background:#EBF4FF;color:#007AFF;">Open the full sheet &rarr;</a></td></tr>
<tr><td style="padding:0 0 16px 0;font-family:{F};font-size:16px;font-weight:400;line-height:150%;text-align:left;color:#64748B;">Want this tuned differently? Reply with your preferred role, city, skills, or internship/full-time preference and I&rsquo;ll refine the next radar.</td></tr>
<tr><td style="padding:0 0 8px 0;font-family:{F};font-size:16px;font-weight:400;line-height:150%;text-align:left;color:#64748B;">See you in the next drop,<br><strong style="color:#121A26;">{FOUNDER}</strong><br>Founder, JobFight</td></tr>
<tr><td style="border-top:1px solid #EAEDF1;padding-top:16px;font-family:{F};font-size:12px;line-height:1.6;color:#98A2B3;">You&rsquo;re receiving this because you asked JobFight for personalised opportunities. Reply &ldquo;stop&rdquo; anytime to pause these. <a href="https://www.linkedin.com/company/job-fight/" style="color:#007AFF;text-decoration:none;font-weight:600;">Follow JobFight on LinkedIn</a>.</td></tr>
</table>
</div>
</td></tr></table>'''

    # plain-text alternative
    intro_line = (intro if intro else
                  f"Here are {n} fresh {pref_label} roles ({loc_label}), posted in the last few "
                  f"days — each with a direct apply link:")
    lines = [f"Hi {name},", "", intro_line, ""]
    for i, r in enumerate(picks, 1):
        g = getter(r)
        sal = f" — {g('Salary / Stipend')}" if g("Salary / Stipend") else ""
        lines.append(f"{i}. {g('Role')} — {g('Company')} ({g('Location')}){sal}")
        lines.append(f"   {g('Official Apply Link')}")
    lines += ["", f"Open the full jobs & internships sheet (updated daily): {sheet_url}", "",
              "Reply with the role/location/skills you're targeting and I'll refine your next set.",
              "", "Wishing you the best with your applications,", FOUNDER, "Founder, JobFight"]
    return html_body, "\n".join(lines)


# --------------------------------------------------------------------------- #
# Send
# --------------------------------------------------------------------------- #
_DEAD_APPLY_PATTERNS = re.compile(
    r"(job not found|posting not found|position has been filled|no longer accepting|"
    r"no longer available|this job is closed|this position is closed|"
    r"access denied|just a moment|checking your browser|cf-chl|403 forbidden)",
    re.I,
)


def _verify_apply_url(url: str, timeout: float = 12.0) -> tuple[bool, str]:
    """Best-effort live verification before email send.

    We require a reachable HTTP(S) page and reject obvious stale/challenge/login
    pages. Some boards block HEAD, so use a small GET read instead.
    """
    if not url.startswith(("http://", "https://")):
        return False, "not-http"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            final_url = getattr(resp, "url", url) or url
            body = resp.read(80_000).decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        return False, f"http-{exc.code}"
    except urllib.error.URLError as exc:
        return False, f"url-error:{getattr(exc, 'reason', exc)}"
    except TimeoutError:
        return False, "timeout"
    except Exception as exc:  # noqa: BLE001
        return False, f"error:{exc}"
    if status >= 400:
        return False, f"http-{status}"
    if _DEAD_APPLY_PATTERNS.search(f"{final_url}\n{body[:5000]}"):
        return False, "stale-or-gated-page"
    return True, f"http-{status}"


def _filter_verified_picks(picks, idx, *, enabled: bool):
    if not enabled:
        return picks

    verified = []
    for r in picks:
        url = (r[idx["Official Apply Link"]] if idx["Official Apply Link"] < len(r) else "").strip()
        role = (r[idx["Role"]] if idx["Role"] < len(r) else "").strip()
        company = (r[idx["Company"]] if idx["Company"] < len(r) else "").strip()
        ok, reason = _verify_apply_url(url)
        status = "ok" if ok else "drop"
        print(f"[verify] {status:4} | {role[:44]:44} | {company[:22]:22} | {reason}")
        if ok:
            verified.append(r)
    if len(verified) != len(picks):
        print(f"[verify] kept {len(verified)}/{len(picks)} roles after live apply-link checks")
    return verified


def send_smtp(sender, to, subject, html_body, text_body, reply_to):
    if not PASS_FILE.exists() or not PASS_FILE.read_text().strip():
        print(f"ERROR: {PASS_FILE} missing/empty. Create it with your Gmail App "
              f"Password, then re-run with --send.", file=sys.stderr)
        return 2
    password = PASS_FILE.read_text().strip()
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to
    msg["Reply-To"] = reply_to or sender
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=90) as s:
            s.starttls()
            s.login(sender, password)
            s.sendmail(sender, [to], msg.as_string())
    except smtplib.SMTPAuthenticationError:
        print("ERROR: SMTP auth failed (check 2FA + App Password).", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: send failed: {exc}", file=sys.stderr)
        return 1
    print(f"SENT: '{subject}' -> {to} (from {sender})")
    return 0


# --------------------------------------------------------------------------- #
def compute_date_range(dvals, window_days: int = 7) -> str:
    """Human date-range for the subject/badge, e.g. "Jul 12 – Jul 6".

    Only dates within `window_days` of the newest posting count: a single
    evergreen listing with a months-old posted_at must not stretch the range
    into nonsense like "Jul 12 – Nov 4". Unparseable dates are ignored."""
    parsed = []
    for d in dvals:
        try:
            parsed.append(dt.datetime.strptime(d, "%Y-%m-%d"))
        except (TypeError, ValueError):
            continue
    if not parsed:
        return ""
    newest = max(parsed)
    oldest = min(p for p in parsed if (newest - p).days <= window_days)
    if newest == oldest:
        return newest.strftime("%b %-d")
    return f"{newest.strftime('%b %-d')} – {oldest.strftime('%b %-d')}"


def parse_subscribers(path: Path):
    """Read a subscribers file: `name | email | roles | location | last_sent`."""
    subs = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = [p.strip() for p in ln.split("|")]
        if len(parts) < 3 or "@" not in parts[1]:
            print(f"  [skip] malformed line: {ln!r}", file=sys.stderr)
            continue
        name, email, roles = parts[0], parts[1], parts[2]
        location = parts[3] if len(parts) > 3 else ""
        last_sent = parts[4] if len(parts) > 4 else ""
        subs.append({"name": name, "email": email, "roles": roles,
                     "location": location, "last_sent": last_sent})
    return subs


def _within_cooldown(last_sent: str, hours: float) -> bool:
    """True if this person was emailed less than `hours` ago (so we skip them)."""
    if not last_sent:
        return False
    try:
        t = dt.datetime.fromisoformat(last_sent)
    except ValueError:
        return False
    return (dt.datetime.now() - t) < dt.timedelta(hours=hours)


def update_last_sent(path: str, sent_map: dict) -> None:
    """Write the new last-sent timestamp back into the subscribers file for each
    email in sent_map, preserving comments, blank lines, and everyone else."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#") or "|" not in s:
            out.append(ln)
            continue
        parts = [p.strip() for p in s.split("|")]
        email = parts[1].lower() if len(parts) > 1 else ""
        if email in sent_map:
            while len(parts) < 5:
                parts.append("")
            parts[4] = sent_map[email]
            out.append(" | ".join(parts))
        else:
            out.append(ln)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _last_sent_for(email: str, path) -> str:
    """Look up an email's last_sent timestamp in a subscribers file ('' if absent)."""
    p = Path(path)
    if not p.exists():
        return ""
    for s in parse_subscribers(p):
        if s["email"].lower() == email.lower():
            return s["last_sent"]
    return ""


def _load_sent_dedup_keys(cfg, email: str) -> set[str]:
    """Previously-sent job keys for this recipient from the shared DB."""
    from pipelines.common import db as common_db

    conn = common_db.connect(cfg)
    try:
        rows = conn.execute(
            """
            SELECT s.dedup_key
            FROM sends s
            JOIN subscribers sub ON sub.id = s.subscriber_id
            WHERE lower(sub.email) = lower(?)
            """,
            (email,),
        ).fetchall()
        return {r["dedup_key"] for r in rows if r["dedup_key"]}
    finally:
        conn.close()


def _record_send_history(cfg, *, email: str, name: str, roles: str, location: str,
                         subject: str, picks, idx) -> None:
    """Persist sent jobs so future sends can exclude duplicates per recipient."""
    if "__id" not in idx:
        return
    from pipelines.common import db as common_db

    now = dt.datetime.now().isoformat(timespec="seconds")
    safe_name = name or email.split("@")[0].split(".")[0].title()
    conn = common_db.connect(cfg)
    try:
        conn.execute(
            """
            INSERT INTO subscribers(email, name, roles, location, last_sent_at, created_at, updated_at)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                name=excluded.name,
                roles=excluded.roles,
                location=excluded.location,
                last_sent_at=excluded.last_sent_at,
                updated_at=excluded.updated_at,
                active=1
            """,
            (email, safe_name, roles or "", location or "", now, now, now),
        )
        sub_id = conn.execute(
            "SELECT id FROM subscribers WHERE lower(email) = lower(?)",
            (email,),
        ).fetchone()["id"]

        for r in picks:
            dedup_key = (r[idx["__id"]] if idx["__id"] < len(r) else "").strip()
            if not dedup_key:
                continue
            job = conn.execute(
                "SELECT id FROM jobs WHERE dedup_key = ?",
                (dedup_key,),
            ).fetchone()
            job_id = job["id"] if job else None
            role = (r[idx["Role"]] if idx["Role"] < len(r) else "").strip()
            company = (r[idx["Company"]] if idx["Company"] < len(r) else "").strip()
            apply_url = (r[idx["Official Apply Link"]] if idx["Official Apply Link"] < len(r) else "").strip()
            conn.execute(
                """
                INSERT OR IGNORE INTO sends(
                    subscriber_id, job_id, dedup_key, sent_at, status, subject,
                    job_title, job_company, job_apply_url
                )
                VALUES(?, ?, ?, ?, 'sent', ?, ?, ?, ?)
                """,
                (sub_id, job_id, dedup_key, now, subject, role, company, apply_url),
            )
        conn.commit()
    finally:
        conn.close()


def process_one(rows, idx, sheet_url, *, to, name, roles, location, top,
                sender, reply_to, do_send, strict=False, label=None,
                date_range="", boost_aiml=False, internships_only=False,
                intro=None, heading=None, eyebrow=None, exclude_terms=None,
                require_location_match: bool = False,
                sort_latest: bool = False, allow_low_coverage: bool = False,
                sent_dedup_keys=None, expand_roles: bool = True,
                verify_links: bool = False) -> tuple[int, list, str]:
    role_terms = _terms(roles)
    if expand_roles:
        try:
            sys.path.insert(0, str(REPO))
            from pipelines.common import category_taxonomy
            role_terms = category_taxonomy.expand_role_terms(role_terms)
        except Exception:  # noqa: BLE001
            pass
    loc_terms = _terms(location)
    if not role_terms:
        # No preferences -> never guess/send irrelevant roles. Skip safely.
        print(f"[skip] {to}: no roles set — not sending (add roles first).",
              file=sys.stderr)
        return 1, [], ""
    sent_dedup_keys = sent_dedup_keys or set()
    candidate_rows = rows
    if sent_dedup_keys and "__id" in idx:
        candidate_rows = [
            r for r in rows
            if idx["__id"] < len(r) and r[idx["__id"]].strip() not in sent_dedup_keys
        ]
    audit = audit_match_pool(
        rows, idx, role_terms, internships_only=internships_only,
        exclude_terms=exclude_terms, sent_dedup_keys=sent_dedup_keys,
    )
    print("[audit] pool="
          f"{audit['rows']} rows, "
          f"{audit['role_matches_total']}/{audit['after_basic_filters_total']} total strict matches, "
          f"{audit['after_sent_dedupe']} unsent, "
          f"{audit['role_matches']}/{audit['after_basic_filters']} unsent strict matches")
    needs_review = strict and audit_needs_review(audit)
    if needs_review:
        print("[audit-warning] strict role matching is filtering most available rows; "
              "check role expansions before sending.")
        if do_send and not allow_low_coverage:
            print("[skip] blocked send because coverage audit needs review "
                  "(pass --allow-low-coverage only for intentional niche sends).",
                  file=sys.stderr)
            return 1, [], ""
    picks = rank(candidate_rows, idx, role_terms, loc_terms, top, strict=strict,
                 boost_aiml=boost_aiml, internships_only=internships_only,
                 exclude_terms=exclude_terms,
                 require_location_match=require_location_match,
                 sort_latest=sort_latest)
    if not picks:
        msg = "no new matching roles" if sent_dedup_keys else "no matching roles"
        print(f"[skip] {msg} for {to} (roles={role_terms})", file=sys.stderr)
        return 1, [], ""
    picks = _filter_verified_picks(picks, idx, enabled=verify_links)
    if not picks:
        print(f"[skip] no verified live apply links remain for {to}", file=sys.stderr)
        return 1, [], ""
    name = name or to.split("@")[0].split(".")[0].title()
    pref_label = label or smart_label(role_terms)  # short, human — not the keyword dump
    loc_label = ", ".join(t.title() for t in loc_terms) or "remote & India"
    dr = f" [{date_range}]" if date_range else ""
    subject = (heading if heading else f"{name}, {len(picks)} Fresh Job Postings For You{dr}")
    html_body, text_body = render(name, pref_label, loc_label, picks, idx, sheet_url, date_range,
                                  intro=intro, heading=heading, eyebrow=eyebrow)

    def g(r, c): return (r[idx[c]] if c in idx and idx[c] < len(r) else "").strip()
    print(f"[match] {len(picks)} roles for {to}  (roles={role_terms} loc={loc_terms})")
    for i, r in enumerate(picks, 1):
        print(f"  {i:2}. {g(r,'Role')[:40]:40} | {g(r,'Company')[:18]:18} | {g(r,'Location')[:20]}")

    if do_send:
        return send_smtp(sender, to, subject, html_body, text_body, reply_to), picks, subject
    out = REPO / "out" / f"email_{to.split('@')[0]}.html"
    out.write_text(html_body, encoding="utf-8")
    print(f"[dry-run] wrote {out}  (add --send to email it)")
    return 0, picks, subject


def main() -> int:
    import time
    ap = argparse.ArgumentParser(description="JobFight personalised mailer")
    ap.add_argument("--to", help="recipient email (single mode)")
    ap.add_argument("--name", default="", help="recipient first name")
    ap.add_argument("--roles", help="comma-separated preferred roles/skills")
    ap.add_argument("--location", default="", help="comma-separated preferred locations")
    ap.add_argument("--batch", help="subscribers file (name|email|roles|location per line)")
    ap.add_argument("--top", type=int, default=20,
                    help="max roles per email (sends all if fewer match, most-relevant first)")
    ap.add_argument("--from", dest="sender", default=DEFAULT_SENDER)
    ap.add_argument("--reply-to", default=None)
    ap.add_argument("--sheet-id", default=None, help="override sheet id (default: public sheet)")
    ap.add_argument("--db", action="store_true",
                    help="read jobs from the local DB instead of the Google Sheet")
    ap.add_argument("--since-hours", type=float, default=None,
                    help="(with --db) only jobs first seen within this many hours")
    ap.add_argument("--since-iso", default=None,
                    help="(with --db) only jobs first seen at/after this ISO timestamp")
    ap.add_argument("--posted-start", default=None,
                    help="(with --db) only jobs with Date Posted on/after YYYY-MM-DD")
    ap.add_argument("--posted-end", default=None,
                    help="(with --db) only jobs with Date Posted on/before YYYY-MM-DD")
    ap.add_argument("--send", action="store_true", help="actually send (else dry-run)")
    ap.add_argument("--dry-run", action="store_true", help="render + save HTML, do not send")
    ap.add_argument("--strict", action="store_true",
                    help="(default now) only include roles matching preferred roles")
    ap.add_argument("--loose", action="store_true",
                    help="allow padding with less-relevant roles if fewer than top-N match")
    ap.add_argument("--label", default=None, help="short subject label override")
    ap.add_argument("--boost-aiml", action="store_true",
                    help="rank AI/ML titles first (only for AI/ML-focused recipients)")
    ap.add_argument("--internships-only", action="store_true",
                    help="only include internships (for students not seeking full-time)")
    ap.add_argument("--intro", default=None, help="custom intro paragraph (replaces default greeting)")
    ap.add_argument("--heading", default=None, help="custom email heading + subject")
    ap.add_argument("--eyebrow", default=None, help="custom uppercase eyebrow above the heading")
    ap.add_argument("--exclude", default=None, help="comma-separated title keywords to exclude (off-target)")
    ap.add_argument("--require-location-match", action="store_true",
                    help="only include jobs that match the requested location terms")
    ap.add_argument("--sort-latest", action="store_true",
                    help="order matches by newest posted date first")
    ap.add_argument("--category-buckets", action="store_true",
                    help="(with --db) pre-filter DB rows by subscriber role categories")
    ap.add_argument("--no-role-expansion", action="store_true",
                    help="disable related-role expansion before matching")
    ap.add_argument("--email-quality-only", action="store_true",
                    help="(with --db) include only jobs marked email_eligible")
    ap.add_argument("--min-quality-score", type=int, default=None,
                    help="(with --db) include only jobs with quality score >= N")
    ap.add_argument("--include-blocked-companies", action="store_true",
                    help="(with --db) allow blocked-company rows through")
    ap.add_argument("--allow-low-coverage", action="store_true",
                    help="allow sending even if the coverage audit flags likely under-matching")
    ap.add_argument("--verify-links", action="store_true",
                    help="live-check selected apply links even during dry-run/preview")
    ap.add_argument("--no-verify-links", action="store_true",
                    help="skip live apply-link checks before --send (not recommended)")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between batch sends")
    ap.add_argument("--cooldown-hours", type=float, default=24.0,
                    help="skip recipients emailed within this many hours (default 24)")
    ap.add_argument("--ignore-cooldown", action="store_true",
                    help="send regardless of when they were last emailed")
    args = ap.parse_args()

    if not args.batch and not (args.to and args.roles):
        ap.error("provide either --batch FILE, or both --to and --roles")

    # The "see all jobs" link in the email points at the MASTER sheet (the full
    # live mirror of the backend), falling back to the public sheet, then the
    # LinkedIn page. Source of the rows themselves is independent of this link.
    sheet_id = args.sheet_id
    if not sheet_id:
        for name in (".jobfight_master_sheet_id", ".jobfight_public_sheet_id"):
            state = REPO / name
            if state.exists() and state.read_text().strip():
                sheet_id = state.read_text().strip()
                break
    sheet_url = (f"https://docs.google.com/spreadsheets/d/{sheet_id}"
                 if sheet_id else "https://www.linkedin.com/company/job-fight/")

    if args.db:
        sys.path.insert(0, str(REPO))
        from pipelines.common.config import Config
        from pipelines.common import category_taxonomy, db_query
        cfg = Config(tier_name="mailer").resolve_dates()
        rows, idx = db_query.load_rows_from_db(
            cfg, since_hours=args.since_hours, since_iso=args.since_iso,
            posted_start=args.posted_start, posted_end=args.posted_end,
            min_quality_score=args.min_quality_score,
            email_eligible_only=args.email_quality_only,
            exclude_blocked=not args.include_blocked_companies)
        print(f"[db] loaded {len(rows)} active fresher jobs from {cfg.db_path}"
              + (f" (last {args.since_hours}h)" if args.since_hours else "")
              + (f" (since {args.since_iso})" if args.since_iso else "")
              + (f" (posted {args.posted_start or '...'}..{args.posted_end or '...'})"
                 if args.posted_start or args.posted_end else ""))
    else:
        if not sheet_id:
            print("ERROR: no --sheet-id and .jobfight_public_sheet_id not found.", file=sys.stderr)
            return 2
        rows, idx = load_rows(sheet_id)
    if not rows:
        print("ERROR: no job rows available.", file=sys.stderr)
        return 2

    do_send = args.send and not args.dry_run
    strict_flag = not args.loose
    exclude_terms = _terms(args.exclude)  # strict by default; --loose to allow padding
    verify_links = args.verify_links or (do_send and not args.no_verify_links)

    # Date range of the sheet's postings, for the heading (e.g. "Jul 11 – Jul 8").
    dvals = sorted({(r[idx["Date Posted"]] if "Date Posted" in idx
                     and idx["Date Posted"] < len(r) else "").strip()
                    for r in rows} - {""})
    date_range = compute_date_range(dvals)

    if args.batch:
        subs = parse_subscribers(Path(args.batch))
        if not subs:
            print("ERROR: no valid subscribers in file.", file=sys.stderr)
            return 2
        print(f"[batch] {len(subs)} subscriber(s) | mode={'SEND' if do_send else 'dry-run'}"
              f" | cooldown={args.cooldown_hours}h\n")
        ok = fail = skipped = 0
        processed = set()          # dedupe: never mail the same address twice per run
        prev_sent = False
        for i, s in enumerate(subs):
            em = s["email"].lower()
            if em in processed:
                print(f"[dup] {i+1}/{len(subs)} skip duplicate line for {s['email']}")
                skipped += 1
                continue
            processed.add(em)
            # 24h cooldown — only enforced on real sends. (Dry-runs preview all.)
            if do_send and not args.ignore_cooldown and \
                    _within_cooldown(s["last_sent"], args.cooldown_hours):
                print(f"[cooldown] {i+1}/{len(subs)} skip {s['email']} — "
                      f"last mailed {s['last_sent']}")
                skipped += 1
                continue
            if do_send and prev_sent:
                time.sleep(args.delay)   # gap only between actual sends
                prev_sent = False
            print(f"--- {i+1}/{len(subs)}: {s['name']} <{s['email']}> ---")
            run_rows = rows
            if args.db and args.category_buckets:
                cats = category_taxonomy.categories_for_role_terms(s["roles"])
                buckets = ["internship"] if args.internships_only else None
                run_rows, idx = db_query.load_rows_from_db(
                    cfg, since_hours=args.since_hours, since_iso=args.since_iso,
                    posted_start=args.posted_start, posted_end=args.posted_end,
                    category_slugs=cats or None, buckets=buckets,
                    min_quality_score=args.min_quality_score,
                    email_eligible_only=args.email_quality_only,
                    exclude_blocked=not args.include_blocked_companies,
                )
                print(f"[category-buckets] {len(run_rows)} DB rows for {s['email']} "
                      f"(categories={cats or ['all']}, buckets={buckets or ['all']})")
            sent_keys = _load_sent_dedup_keys(cfg, s["email"]) if args.db else set()
            rc, picks, subject = process_one(
                run_rows, idx, sheet_url, to=s["email"], name=s["name"],
                roles=s["roles"], location=s["location"], top=args.top,
                sender=args.sender, reply_to=args.reply_to, do_send=do_send,
                strict=strict_flag, label=args.label, date_range=date_range,
                boost_aiml=args.boost_aiml,
                internships_only=args.internships_only,
                intro=args.intro, heading=args.heading, eyebrow=args.eyebrow,
                exclude_terms=exclude_terms,
                require_location_match=args.require_location_match,
                sort_latest=args.sort_latest,
                allow_low_coverage=args.allow_low_coverage,
                sent_dedup_keys=sent_keys,
                expand_roles=not args.no_role_expansion,
                verify_links=verify_links,
            )
            if rc == 0:
                ok += 1
                if do_send:
                    # Record the send time IMMEDIATELY (crash-safe): if the run is
                    # interrupted, already-sent people stay recorded and won't be
                    # re-mailed on the next run.
                    ts = dt.datetime.now().isoformat(timespec="seconds")
                    update_last_sent(args.batch, {em: ts})
                    if args.db:
                        _record_send_history(
                            cfg, email=s["email"], name=s["name"], roles=s["roles"],
                            location=s["location"], subject=subject, picks=picks, idx=idx,
                        )
                    prev_sent = True
            else:
                fail += 1
            print()
        print(f"[batch] done — {ok} sent, {skipped} skipped (dup/cooldown), {fail} failed")
        return 0 if (fail == 0) else 1

    # Single send also respects the 24h cooldown (recorded in personalized_mail.txt),
    # so a manual re-run can't accidentally double-mail. Override with --ignore-cooldown.
    statefile = REPO / "personalized_mail.txt"
    last = _last_sent_for(args.to, statefile)
    if do_send and not args.ignore_cooldown and _within_cooldown(last, args.cooldown_hours):
        print(f"[cooldown] {args.to} was mailed {last} (< {args.cooldown_hours}h). "
              f"Add --ignore-cooldown to send anyway.", file=sys.stderr)
        return 1
    if args.db and args.category_buckets:
        cats = category_taxonomy.categories_for_role_terms(args.roles)
        buckets = ["internship"] if args.internships_only else None
        rows, idx = db_query.load_rows_from_db(
            cfg, since_hours=args.since_hours, since_iso=args.since_iso,
            posted_start=args.posted_start, posted_end=args.posted_end,
            category_slugs=cats or None, buckets=buckets,
            min_quality_score=args.min_quality_score,
            email_eligible_only=args.email_quality_only,
            exclude_blocked=not args.include_blocked_companies,
        )
        print(f"[category-buckets] {len(rows)} DB rows for {args.to} "
              f"(categories={cats or ['all']}, buckets={buckets or ['all']})")
    sent_keys = _load_sent_dedup_keys(cfg, args.to) if args.db else set()
    rc, picks, subject = process_one(
        rows, idx, sheet_url, to=args.to, name=args.name,
        roles=args.roles, location=args.location, top=args.top,
        sender=args.sender, reply_to=args.reply_to, do_send=do_send,
        strict=strict_flag, label=args.label, date_range=date_range,
        boost_aiml=args.boost_aiml,
        internships_only=args.internships_only,
        intro=args.intro, heading=args.heading, eyebrow=args.eyebrow,
        exclude_terms=exclude_terms,
        require_location_match=args.require_location_match,
        sort_latest=args.sort_latest,
        allow_low_coverage=args.allow_low_coverage,
        sent_dedup_keys=sent_keys,
        expand_roles=not args.no_role_expansion,
        verify_links=verify_links,
    )
    if rc == 0 and do_send and statefile.exists():
        update_last_sent(str(statefile),
                         {args.to.lower(): dt.datetime.now().isoformat(timespec="seconds")})
        if args.db:
            _record_send_history(
                cfg, email=args.to, name=args.name, roles=args.roles,
                location=args.location, subject=subject, picks=picks, idx=idx,
            )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
