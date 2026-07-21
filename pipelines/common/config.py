"""Shared configuration for all job pipelines (Tier 1A / 1B / 1C ...).

A single Config class parameterized by `tier_name`. Each tier package supplies a
factory that fills in tier-specific defaults (enabled_sources, spreadsheet_title,
and any per-tier data in `extra`, e.g. ATS company slugs or gov API creds).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "out"
OUT_DIR.mkdir(exist_ok=True)

# Reuse the OAuth credentials created during the Google Sheets MCP setup.
DEFAULT_CREDENTIALS_PATH = Path.home() / ".config" / "mcp-google-sheets" / "credentials.json"
DEFAULT_TOKEN_PATH = Path.home() / ".config" / "mcp-google-sheets" / "token.json"

# --------------------------------------------------------------------------- #
# Output schema — MUST match the Google Sheet columns, in order.
# Identical across every tier so all pipelines feed the same sheet shape.
# --------------------------------------------------------------------------- #
OUTPUT_COLUMNS = [
    "New",
    "Company",
    "Role",
    "Role Category",
    "Opportunity Type",
    "Location",
    "Work Mode",
    "India Eligible",
    "Graduation Batch",
    "Experience Required",
    "Required Skills",
    "Salary / Stipend",
    "Date Posted",
    "Freshness",
    "Deadline",
    "Closing Soon",
    "Last Verified",
    "Status",
    "Official Apply Link",
    "Notes",
]

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


@dataclass
class Config:
    # --- identity ---
    tier_name: str = "tier"
    spreadsheet_title: str = "Fresher Jobs Tracker"

    # --- date range (inclusive). If start/end are None, a lookback window is used.
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    lookback_days: int = 30
    include_undated: bool = True

    # --- which sources to run (keys into the tier's REGISTRY) ---
    enabled_sources: tuple = ()

    # --- tier-specific config (ATS company slugs, gov API creds, etc.) ---
    extra: Dict[str, Any] = field(default_factory=dict)

    # --- politeness / limits ---
    per_source_page_limit: int = 5
    request_timeout: float = 30.0
    max_retries: int = 3
    retry_backoff: float = 2.0
    concurrency: int = 6
    user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36 fresher-job-aggregator/1.0"
    )

    # --- fresher filter ---
    fresher_max_years: int = 1
    keep_only_fresher: bool = True

    # --- India eligibility default when region is unknown ---
    unknown_region_verdict: str = "Maybe"

    # --- freshness / deadline ---
    closing_soon_days: int = 7

    # --- output ---
    write_csv: bool = True
    write_sheet: bool = True
    csv_path: Optional[Path] = None
    sheet_id_state_file: Optional[Path] = None

    # --- database (shared across ALL tiers, not per-tier) ---
    write_db: bool = True
    db_path: Optional[Path] = None
    db_busy_timeout: float = 30.0
    expiry_grace_days: int = 14

    # --- Google Sheet ---
    spreadsheet_id: Optional[str] = None
    worksheet_name: str = "Jobs"
    credentials_path: Path = DEFAULT_CREDENTIALS_PATH
    token_path: Path = DEFAULT_TOKEN_PATH
    update_existing: bool = True

    def __post_init__(self) -> None:
        # Sanitize tier_name before it goes into filesystem paths so a value
        # like "../etc/passwd" can't escape the intended directories.
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", self.tier_name) or "tier"
        if self.csv_path is None:
            self.csv_path = OUT_DIR / f"{safe}_fresher_jobs.csv"
        if self.sheet_id_state_file is None:
            self.sheet_id_state_file = REPO_ROOT / f".{safe}_sheet_id"
        # ONE shared DB across every tier (env override supported).
        if self.db_path is None:
            env = os.environ.get("JOBFIGHT_DB_PATH")
            self.db_path = Path(env) if env else (REPO_ROOT / "data" / "jobfight.db")

    # --- helpers ---
    def resolve_dates(self) -> "Config":
        today = datetime.now(timezone.utc).date()
        if self.end_date is None:
            self.end_date = today
        if self.start_date is None:
            self.start_date = self.end_date - timedelta(days=self.lookback_days)
        return self

    @property
    def spreadsheet_id_env(self) -> str:
        return f"{self.tier_name.upper().replace('-', '_')}_SPREADSHEET_ID"

    def resolve_spreadsheet_id(self) -> Optional[str]:
        if self.spreadsheet_id:
            return self.spreadsheet_id
        env = os.environ.get(self.spreadsheet_id_env)
        if env:
            return env
        if self.sheet_id_state_file and self.sheet_id_state_file.exists():
            return self.sheet_id_state_file.read_text().strip() or None
        return None
