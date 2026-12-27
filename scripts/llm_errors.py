#!/usr/bin/env python3
"""Shared error logging for LLM enrichment/translation and the graph build.

Errors are appended as JSON Lines to logs/llm_errors.jsonl (tracked in git, not
ignored by .gitignore) and printed to stdout. In GitHub Actions a run URL is
attached and `python scripts/llm_errors.py summary` writes a Markdown summary of
this run's errors to the GitHub Step Summary ($GITHUB_STEP_SUMMARY).
"""

import json
import os
import pathlib
import sys
import threading
from collections import Counter
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
ERROR_LOG = ROOT / "logs" / "llm_errors.jsonl"
_LOG_LOCK = threading.Lock()


def raw_excerpt(text, pos=None, radius=2000):
    if not text:
        return ""
    if pos is None:
        return text[:4000]
    start = max(0, pos - radius)
    end = min(len(text), pos + radius)
    return text[start:end]


def log_error(script, stage, error, *, path=None, detail=None, raw=None, attempt=None, exc=None):
    entry = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "script": script,
        "stage": stage,
        "error": str(error)[:2000],
    }
    run_id = os.environ.get("GITHUB_RUN_ID")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if run_id:
        entry["run_id"] = run_id
    if run_id and repo:
        entry["run_url"] = f"https://github.com/{repo}/actions/runs/{run_id}"
    if exc is not None:
        entry["error_type"] = type(exc).__name__
    if path is not None:
        entry["path"] = str(path)
    if detail is not None:
        entry["detail"] = detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False, default=str)[:3000]
    if raw:
        entry["raw_excerpt"] = raw[:6000]
    if attempt is not None:
        entry["attempt"] = attempt

    try:
        with _LOG_LOCK:
            ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
            with ERROR_LOG.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as write_err:
        print(f"WARNING: could not write error log {ERROR_LOG}: {write_err}")

    loc = f" {entry['path']}" if path else ""
    print(f"ERROR [{script}/{stage}]{loc}: {entry['error']}")
    return entry


def _run_entries():
    if not ERROR_LOG.exists():
        return []
    run_id = os.environ.get("GITHUB_RUN_ID")
    entries = []
    with ERROR_LOG.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not run_id or item.get("run_id") == run_id:
                entries.append(item)
    return entries


def write_summary():
    entries = _run_entries()
    lines = ["## Enrich & Translate – Fehler- und Laufbericht", ""]
    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    if os.path.exists(state_file):
        try:
            state = json.load(open(state_file, encoding="utf-8"))
            lines += [
                f"- Verarbeitete Artikel: **{state.get('articles_done', 0)}**",
                f"- Übersetzte Entities: **{state.get('entities_done', 0)}**",
                f"- Aktualisierte Arcs: **{state.get('arcs_done', 0)}**",
                f"- Tokens gesamt (Artikel + Follow-up): **{state.get('tokens_this_run', 0) + state.get('tokens_followup', 0)}**",
                "",
            ]
        except Exception as err:
            lines.append(f"(State-Datei konnte nicht gelesen werden: {err})")

    if not entries:
        lines += ["Keine Fehler in diesem Lauf geloggt.", ""]
    else:
        counts = Counter(f"{e.get('script')}/{e.get('stage')}" for e in entries)
        lines.append(f"Geloggte Fehlermeldungen gesamt: **{len(entries)}**")
        lines += ["", "| Schritt / Phase | Anzahl |", "|---|---:|"]
        for key, count in counts.most_common():
            lines.append(f"| `{key}` | {count} |")
        lines += ["", "### Details (neueste zuerst)", ""]
        for e in reversed(entries[-150:]):
            lines.append(f"- `{e.get('ts', '')[11:19]}` **{e.get('script')}/{e.get('stage')}** `{e.get('path', '-')}`: {e.get('error', '')}")
            if e.get("detail"):
                detail = str(e["detail"]).replace("\n", " ")[:400]
                lines.append(f"  - Detail: {detail}")
        lines.append("")
        lines.append("Vollständiges Log inkl. Raw-Response-Ausschnitten: `logs/llm_errors.jsonl` im Repository.")

    text = "\n".join(lines)
    print(text)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "summary":
        write_summary()
