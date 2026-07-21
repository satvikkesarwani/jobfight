"""Write enriched postings to a Google Sheet with the exact 20-column schema.

Shared by every tier. Reuses the OAuth token minted during the
mcp-google-sheets setup (~/.config/mcp-google-sheets/token.json). Google
libraries are imported lazily so --no-sheets runs work without them installed.

Behaviour:
  * Creates the spreadsheet on first run and remembers its id in the tier's
    state file (cfg.sheet_id_state_file). Each tier gets its own spreadsheet.
  * Ensures the header row matches OUTPUT_COLUMNS.
  * Upserts by "Official Apply Link": new links are appended and flagged New;
    existing links get volatile fields refreshed when cfg.update_existing.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Dict, List, Tuple

from .config import GOOGLE_SCOPES, Config
from .enrich import row_as_list, to_row
from .models import Posting

log = logging.getLogger("pipelines")


def _write_token(path: Path, data: str) -> None:
    """Persist the OAuth token with owner-only perms (it holds a refresh token)."""
    path.write_text(data)
    try:
        os.chmod(path, 0o600)
    except OSError:  # non-POSIX fs — best effort
        pass


def _col_letter(n: int) -> str:
    """1-based column number -> spreadsheet letter (1->A, 26->Z, 27->AA)."""
    s = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


def _load_credentials(cfg: Config):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = None
    if cfg.token_path.exists():
        creds = Credentials.from_authorized_user_file(str(cfg.token_path), GOOGLE_SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _write_token(cfg.token_path, creds.to_json())
        return creds
    # No usable token. The interactive browser flow would hang a headless run,
    # so require a TTY (or an explicit opt-in) before falling into it.
    if not (os.environ.get("SHEETS_ALLOW_INTERACTIVE_AUTH") or _has_tty()):
        raise RuntimeError(
            "No valid Google token and no TTY for interactive auth. "
            "Run once interactively, or set SHEETS_ALLOW_INTERACTIVE_AUTH=1.")
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(cfg.credentials_path), GOOGLE_SCOPES)
    creds = flow.run_local_server(port=0)
    _write_token(cfg.token_path, creds.to_json())
    return creds


def _has_tty() -> bool:
    import sys
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


def _service(cfg: Config):
    from googleapiclient.discovery import build
    creds = _load_credentials(cfg)
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def _ensure_spreadsheet(svc, cfg: Config) -> str:
    sid = cfg.resolve_spreadsheet_id()
    if sid:
        return sid
    body = {
        "properties": {"title": cfg.spreadsheet_title},
        "sheets": [{"properties": {"title": cfg.worksheet_name}}],
    }
    created = svc.spreadsheets().create(body=body, fields="spreadsheetId").execute()
    sid = created["spreadsheetId"]
    if cfg.sheet_id_state_file:
        cfg.sheet_id_state_file.write_text(sid)
    log.info("created spreadsheet %s", sid)
    print(f"\n[sheets] Created new spreadsheet for {cfg.tier_name}.\n"
          f"        id : {sid}\n"
          f"        url: https://docs.google.com/spreadsheets/d/{sid}\n"
          f"        (saved to {cfg.sheet_id_state_file.name if cfg.sheet_id_state_file else '-'})\n")
    return sid


def _ensure_header(svc, sid: str, cfg: Config, columns: List[str]) -> None:
    last = _col_letter(len(columns))
    rng = f"{cfg.worksheet_name}!A1:{last}1"
    resp = svc.spreadsheets().values().get(spreadsheetId=sid, range=rng).execute()
    current = resp.get("values") or [[]]
    current = current[0] if current else []
    if current != columns:
        svc.spreadsheets().values().update(
            spreadsheetId=sid, range=rng, valueInputOption="RAW",
            body={"values": [columns]},
        ).execute()
        log.info("wrote/updated header row")


def _read_existing_links(svc, sid: str, cfg: Config, columns: List[str],
                         apply_idx: int) -> Dict[str, int]:
    last = _col_letter(len(columns))
    rng = f"{cfg.worksheet_name}!A2:{last}"
    resp = svc.spreadsheets().values().get(spreadsheetId=sid, range=rng).execute()
    rows = resp.get("values", [])
    mapping: Dict[str, int] = {}
    for i, row in enumerate(rows):
        if len(row) > apply_idx:
            link = (row[apply_idx] or "").strip()
            if link and link not in mapping:  # keep FIRST occurrence, refresh it
                mapping[link] = i + 2
    return mapping


_CHUNK = 500  # rows per Sheets API request, to stay under size/rate limits


def write(postings: List[Posting], cfg: Config, columns: List[str]) -> Tuple[int, int]:
    """Idempotently upsert postings into the sheet, keyed on the apply link.

    Postings without a stable apply URL cannot be upserted idempotently (they'd
    duplicate every run), so they are skipped and counted, not appended blindly.
    Returns (num_new, num_updated).
    """
    svc = _service(cfg)
    sid = _ensure_spreadsheet(svc, cfg)
    _ensure_header(svc, sid, cfg, columns)
    # Derive the key column from the actual schema, not a hardcoded index.
    apply_idx = columns.index("Official Apply Link")
    existing = _read_existing_links(svc, sid, cfg, columns, apply_idx)

    appends: List[List[str]] = []
    updates: List[dict] = []
    num_new = num_updated = num_skipped = 0
    seen_new: set = set()
    last = _col_letter(len(columns))

    for p in postings:
        link = (p.apply_url or "").strip()
        if not link:
            num_skipped += 1  # no stable identity -> can't upsert idempotently
            continue
        if link in existing:
            if cfg.update_existing:
                rownum = existing[link]
                row = row_as_list(to_row(p, is_new=False), columns)
                updates.append({
                    "range": f"{cfg.worksheet_name}!A{rownum}:{last}{rownum}",
                    "values": [row],
                })
                num_updated += 1
        elif link not in seen_new:  # de-dupe within this batch too
            seen_new.add(link)
            appends.append(row_as_list(to_row(p, is_new=True), columns))
            num_new += 1

    for i in range(0, len(updates), _CHUNK):
        svc.spreadsheets().values().batchUpdate(
            spreadsheetId=sid,
            body={"valueInputOption": "RAW", "data": updates[i:i + _CHUNK]},
        ).execute()
    for i in range(0, len(appends), _CHUNK):
        svc.spreadsheets().values().append(
            spreadsheetId=sid,
            range=f"{cfg.worksheet_name}!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": appends[i:i + _CHUNK]},
        ).execute()

    if num_skipped:
        log.warning("sheet: skipped %d postings with no apply URL (not upsertable)",
                    num_skipped)
    log.info("sheet upsert complete: %d new, %d updated", num_new, num_updated)
    return num_new, num_updated
