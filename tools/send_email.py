#!/usr/bin/env python3
"""Send a JobFight HTML email via Gmail SMTP (App Password).

Secrets are read from a local file (never hard-coded / never in chat):
  ~/.jobfight_smtp_pass   -> the 16-char Gmail App Password

Usage:
  python3 tools/send_email.py \
      --from satvikk005@gmail.com \
      --to varunvashista326@gmail.com \
      --subject "Varun — 10 fresh internships for you (Operations · Data · HR)" \
      --html /path/to/email.html \
      --text-file /path/to/plain.txt   # optional plain-text alternative

Nothing is logged except a success/failure line (no password, no body).
"""
from __future__ import annotations

import argparse
import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
PASS_FILE = Path.home() / ".jobfight_smtp_pass"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="sender", required=True)
    ap.add_argument("--to", dest="to", required=True)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--html", required=True, help="path to the HTML body file")
    ap.add_argument("--text-file", help="optional plain-text alternative file")
    ap.add_argument("--reply-to", help="optional Reply-To address")
    args = ap.parse_args()

    if not PASS_FILE.exists():
        print(f"ERROR: {PASS_FILE} not found. Create it with your Gmail App "
              f"Password (see tools/send_email.py docstring).", file=sys.stderr)
        return 2
    password = PASS_FILE.read_text().strip()
    if not password:
        print("ERROR: App-password file is empty.", file=sys.stderr)
        return 2

    html = Path(args.html).read_text(encoding="utf-8")
    text = (Path(args.text_file).read_text(encoding="utf-8")
            if args.text_file else "Please view this email in an HTML-capable client.")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = args.subject
    msg["From"] = args.sender
    msg["To"] = args.to
    if args.reply_to:
        msg["Reply-To"] = args.reply_to
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as s:
            s.starttls()
            s.login(args.sender, password)
            s.sendmail(args.sender, [args.to], msg.as_string())
    except smtplib.SMTPAuthenticationError:
        print("ERROR: SMTP auth failed. Check that 2-Step Verification is on and "
              "the App Password is correct (16 chars, no spaces).", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: send failed: {exc}", file=sys.stderr)
        return 1

    print(f"SENT: '{args.subject}' -> {args.to} (from {args.sender})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
