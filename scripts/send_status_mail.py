#!/usr/bin/env python3
"""Send a status mail for the enrich-translate workflow via SMTP.

Usage: python scripts/send_status_mail.py <job_status> <run_url>

Secrets/env: SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASS,
STATUS_MAIL_TO, STATUS_MAIL_FROM (defaults to SMTP_USER).
Silently skips when STATUS_MAIL_TO or SMTP_HOST are not configured.
"""

import json
import os
import smtplib
import sys
from email.message import EmailMessage


def main():
    job_status = sys.argv[1] if len(sys.argv) > 1 else "unknown"
    run_url = sys.argv[2] if len(sys.argv) > 2 else ""
    to = os.environ.get("STATUS_MAIL_TO")
    host = os.environ.get("SMTP_HOST")
    if not to or not host:
        print("STATUS_MAIL_TO/SMTP_HOST not configured - skipping status mail")
        return

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    state = {}
    if os.path.exists(state_file):
        state = json.load(open(state_file))

    failed = state.get("failed", [])
    lines = [
        f"Workflow-Status: {job_status}",
        "",
        f"Artikel verarbeitet: {state.get('articles_done', 0)} (davon fehlgeschlagen: {len(failed)})",
        f"Entitaeten uebersetzt: {state.get('entities_done', 0)}",
        f"Arcs aktualisiert: {state.get('arcs_done', 0)}",
        f"Tokens (Artikel / Follow-up): {state.get('tokens_this_run', 0)} / {state.get('tokens_followup', 0)}",
        "",
    ]
    for item in state.get("processed", []):
        lines.append(f"- OK {item['path']} (arc: {item.get('arc_id') or '-'})")
    for item in failed:
        lines.append(f"- FEHLER {item.get('path')}: {item.get('error')}")
    lines += [
        "",
        "Alle Fehlerdetails (inkl. Raw-Responses): logs/llm_errors.jsonl im Repository",
        f"Details: {run_url}",
    ]

    msg = EmailMessage()
    msg["Subject"] = f"[ed-lore] Enrich & Translate: {job_status} ({state.get('articles_done', 0)} Artikel)"
    msg["From"] = os.environ.get("STATUS_MAIL_FROM") or os.environ.get("SMTP_USER")
    msg["To"] = to
    msg.set_content("\n".join(lines))

    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.starttls()
        if os.environ.get("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        smtp.send_message(msg)
    print(f"Status mail sent to {to}")


if __name__ == "__main__":
    main()
