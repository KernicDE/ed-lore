#!/usr/bin/env python3
"""Review existing German content against English sources in resumable batches."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import httpx
import yaml

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from llm_enrich import ROOT, atomic_write, call_kimi, frontmatter
from llm_errors import log_error

STATE_FILE = ROOT / "scripts" / "translation_review_state.json"
GLOSSARY_FILE = ROOT / "scripts" / "translation_glossary_de.json"
UI_FILE = ROOT / "website" / "src" / "i18n" / "dict.ts"
ARTICLE_FIELDS = {
    "title_de": "title",
    "summary_de": "summary",
    "player_impact_de": "player_impact",
    "modern_impact_de": "modern_impact",
}
ARC_FIELDS = {
    "description_de": "description",
    "summary_de": "summary",
    "outcome_de": "outcome",
}
APPLY_LOCK = threading.Lock()
NUMBER_RE = re.compile(r"\d+")
WRAPPER_RE = re.compile(r"\x60{3}|\"(?:bio_de|body_de|fields)\"\s*:")

PROMPT = """You are the German editor for an Elite Dangerous lore archive.
Compare every current German value with its English source. Preserve good text, but revise literal,
unidiomatic, incomplete, misleading, or typographically incorrect translations. Return complete values
for every requested key, including unchanged values. Never add facts or omit details. Preserve all numbers,
names, quotations, and paragraph breaks. Use natural encyclopaedic German and German quotation marks „…“
and ‚…‘. Keep proper names unchanged. Apply the supplied terminology only where it fits the context.
If the English source itself is contradictory or mismatched, describe that briefly in source_issue; do not
repair it by inventing German content.

Item kind: {kind}
Reviewed terminology: {terms}
Input JSON (English sources and current German translations):
{payload}

Return ONE valid JSON object exactly in this shape:
{{"fields": {{"<translation_key>": "complete German value"}},
  "reasons": {{"<changed_translation_key>": "brief editorial reason"}},
  "source_issue": ""}}
"""


def hash_json(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def clean(value):
    return value.strip() if isinstance(value, str) else ""


def entity_source(fm, body):
    short = clean(fm.get("bio"))
    match = re.search(r"(?ms)^## Biography\s*\n(.*?)(?=^## |\Z)", body)
    full = clean(match.group(1)) if match else ""
    return full if full and len(full) > 1.5 * len(short) else short


def read_unit(kind, path):
    head, full = frontmatter(path)
    if head is None:
        return None
    fm = yaml.safe_load(head) or {}
    body = full.split("\n---", 1)[1].strip() if "\n---" in full else ""
    if kind == "article":
        sources = {de: clean(fm.get(en)) for de, en in ARTICLE_FIELDS.items()}
        if clean(fm.get("body_de")):
            sources["body_de"] = clean(body) or clean(fm.get("summary"))
        item_id = f"article:{fm.get('uuid', path.stem)}"
    elif kind == "arc":
        sources = {de: clean(fm.get(en)) for de, en in ARC_FIELDS.items()}
        item_id = f"arc:{fm.get('id', path.stem)}"
    elif kind == "entity":
        sources = {"bio_de": entity_source(fm, body)}
        item_id = f"entity:{fm.get('id', path.stem)}"
    else:
        raise ValueError(f"unsupported unit kind: {kind}")
    translations = {
        key: clean(fm.get(key))
        for key in sources
        if clean(fm.get(key)) and clean(sources[key])
    }
    sources = {key: sources[key] for key in translations}
    if not translations:
        return None
    return {
        "id": item_id,
        "kind": kind,
        "path": str(path.relative_to(ROOT)),
        "sources": sources,
        "translations": translations,
        "source_hash": hash_json(sources),
        "de_hash": hash_json(translations),
    }


def load_content_units(scope="all"):
    units = []
    groups = []
    if scope in ("all", "articles"):
        groups.append(("article", sorted((ROOT / "Archive").rglob("*.md"))))
    if scope in ("all", "entities"):
        paths = sorted(p for p in (ROOT / "Entities").glob("*/*.md") if p.parent.name != "Arcs")
        groups.append(("entity", paths))
    if scope in ("all", "arcs"):
        groups.append(("arc", sorted((ROOT / "Entities" / "Arcs").glob("*.md"))))
    for kind, paths in groups:
        for path in paths:
            unit = read_unit(kind, path)
            if unit:
                units.append(unit)
    return units


def parse_ui_table(text, declaration):
    start = text.index(declaration)
    end = text.index("\n};", start)
    section = "\n".join(
        line for line in text[start:end].splitlines()
        if not line.lstrip().startswith("//")
    )
    pattern = re.compile(r"(?ms)^  (\w+):\s*'((?:\\.|[^'])*)',(?=\s*^  \w+:|\s*\Z)")
    return {m.group(1): m.group(2).replace("\\'", "'") for m in pattern.finditer(section)}


def load_ui_units():
    text = UI_FILE.read_text(encoding="utf-8")
    en = parse_ui_table(text, "const en = {")
    de = parse_ui_table(text, "const de: Record<keyof typeof en, string> = {")
    if not en or set(en) != set(de):
        raise ValueError(f"UI dictionary keys differ: en={len(en)} de={len(de)}")
    units = []
    for key in sorted(en):
        sources = {"text": en[key]}
        translations = {"text": de[key]}
        units.append({
            "id": f"ui:{key}", "kind": "ui", "path": str(UI_FILE.relative_to(ROOT)),
            "sources": sources, "translations": translations,
            "source_hash": hash_json(sources), "de_hash": hash_json(translations),
        })
    month_block = re.search(
        r"(?ms)const months.*?en:\s*\[(.*?)\],\s*de:\s*\[(.*?)\],\s*\};", text
    )
    if not month_block:
        raise ValueError("localized month arrays were not found")
    en_months = re.findall(r"'([^']*)'", month_block.group(1))
    de_months = re.findall(r"'([^']*)'", month_block.group(2))
    if len(en_months) != 12 or len(de_months) != 12:
        raise ValueError("both localized month arrays must contain 12 values")
    for index, (en_month, de_month) in enumerate(zip(en_months, de_months)):
        sources = {"text": en_month}
        translations = {"text": de_month}
        units.append({
            "id": f"ui:months.{index}", "kind": "ui", "path": str(UI_FILE.relative_to(ROOT)),
            "sources": sources, "translations": translations,
            "source_hash": hash_json(sources), "de_hash": hash_json(translations),
        })
    return units


def load_state():
    if STATE_FILE.exists():
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    else:
        state = {}
    state.setdefault("version", 1)
    state.setdefault("items", {})
    state.setdefault("source_issues", {})
    return state


def save_state(state):
    atomic_write(STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def is_reviewed(unit, state):
    item = state["items"].get(unit["id"], {})
    return (
        item.get("status") == "reviewed"
        and item.get("source_hash") == unit["source_hash"]
        and item.get("de_hash") == unit["de_hash"]
    )


def prechecks(unit, glossary):
    reasons = []
    flags = [term.casefold() for term in glossary.get("flag_terms", [])]
    for key, translated in unit["translations"].items():
        source = unit["sources"][key]
        ratio = len(translated) / max(1, len(source))
        if ratio < 0.45 or ratio > 2.5:
            reasons.append(f"{key}:length-ratio:{ratio:.2f}")
        if len(source) > 60 and translated == source:
            reasons.append(f"{key}:unchanged-long-text")
        if WRAPPER_RE.search(translated) or re.search(r"\n[a-z_]{2,20}:\s*\S", translated):
            reasons.append(f"{key}:structured-text-wrapper")
        if translated.count("„") != translated.count("“") or translated.count("‚") != translated.count("‘"):
            reasons.append(f"{key}:unbalanced-german-quotes")
        if '"' in translated:
            reasons.append(f"{key}:ascii-double-quote")
        folded = translated.casefold()
        for term in flags:
            if term in folded:
                reasons.append(f"{key}:flagged-term:{term}")
    return sorted(set(reasons))


def build_prompt(unit, glossary):
    payload = {"sources": unit["sources"], "current": unit["translations"]}
    return PROMPT.format(
        kind=unit["kind"],
        terms=json.dumps(glossary.get("terms", {}), ensure_ascii=False),
        payload=json.dumps(payload, ensure_ascii=False),
    )


def validate_response(unit, response):
    if not isinstance(response, dict) or not isinstance(response.get("fields"), dict):
        raise ValueError("response.fields must be an object")
    fields = response["fields"]
    if set(fields) != set(unit["translations"]):
        raise ValueError("response fields do not exactly match requested translation keys")
    cleaned = {}
    for key, value in fields.items():
        text = clean(value)
        if not text:
            raise ValueError(f"{key}: empty translation")
        if WRAPPER_RE.search(text) or re.search(r"\n[a-z_]{2,20}:\s*\S", text):
            raise ValueError(f"{key}: JSON, Markdown fence, or YAML wrapper")
        source = unit["sources"][key]
        ratio = len(text) / max(1, len(source))
        if ratio < 0.45 or ratio > 2.5:
            raise ValueError(f"{key}: implausible length ratio {ratio:.2f}")
        if text.count("„") != text.count("“") or text.count("‚") != text.count("‘"):
            raise ValueError(f"{key}: unbalanced German quotes")
        if '"' in text:
            raise ValueError(f"{key}: ASCII double quote remains")
        if Counter(NUMBER_RE.findall(source)) != Counter(NUMBER_RE.findall(text)):
            raise ValueError(f"{key}: numeric content differs from source")
        cleaned[key] = text
    reasons = response.get("reasons", {})
    if not isinstance(reasons, dict):
        raise ValueError("response.reasons must be an object")
    reasons = {key: clean(value) for key, value in reasons.items() if key in cleaned and clean(value)}
    source_issue = clean(response.get("source_issue"))
    return cleaned, reasons, source_issue


def apply_review(unit, fields):
    path = ROOT / unit["path"]
    current = read_unit(unit["kind"], path)
    if not current or current["source_hash"] != unit["source_hash"] or current["de_hash"] != unit["de_hash"]:
        raise RuntimeError("source or translation changed while review was running")
    head, full = frontmatter(path)
    fm = yaml.safe_load(head)
    fm.update(fields)
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100).rstrip("\n")
    content = "---\n" + dumped + full[full.index("\n---", 3):]
    parsed = yaml.safe_load(content.split("---", 2)[1])
    if not isinstance(parsed, dict):
        raise ValueError("serialized frontmatter is not a mapping")
    try:
        atomic_write(path, content)
        updated = read_unit(unit["kind"], path)
        if not updated or updated["translations"] != fields:
            raise ValueError("written translations failed read-back verification")
    except Exception:
        atomic_write(path, full)
        raise
    changed = sorted(key for key in fields if fields[key] != unit["translations"][key])
    return updated, changed


def review_one(client, unit, glossary):
    try:
        response, usage = call_kimi(client, build_prompt(unit, glossary))
        fields, reasons, source_issue = validate_response(unit, response)
        with APPLY_LOCK:
            updated, changed = apply_review(unit, fields)
        return {
            "ok": True, "original": unit, "updated": updated, "changed": changed,
            "reasons": reasons, "source_issue": source_issue, "usage": usage,
        }
    except StopIteration:
        raise
    except Exception as err:
        log_error("translation_review", "item_failed", str(err), path=unit["path"], exc=err)
        return {"ok": False, "original": unit, "error": str(err)[:500], "usage": 0}


def record_review(state, result, method="kimi"):
    original = result["original"]
    updated = result.get("updated", original)
    record = {
        "status": "reviewed",
        "kind": updated["kind"],
        "path": updated["path"],
        "source_hash": updated["source_hash"],
        "de_hash": updated["de_hash"],
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "method": method,
        "changed_fields": result.get("changed", []),
        "reasons": result.get("reasons", {}),
    }
    state["items"][updated["id"]] = record
    if result.get("source_issue"):
        state["source_issues"][updated["id"]] = {
            "path": updated["path"], "source_hash": updated["source_hash"],
            "issue": result["source_issue"],
        }


def mark_path(state, relative_path, source_issue=""):
    path = ROOT / relative_path
    if relative_path.startswith("Archive/"):
        kind = "article"
    elif relative_path.startswith("Entities/Arcs/"):
        kind = "arc"
    elif relative_path.startswith("Entities/"):
        kind = "entity"
    else:
        raise ValueError(f"cannot infer content kind for {relative_path}")
    unit = read_unit(kind, path)
    if not unit:
        raise ValueError(f"no translatable fields found in {relative_path}")
    record_review(state, {"original": unit, "source_issue": source_issue}, method="manual")
    return unit


def print_status(state):
    content = load_content_units("all")
    ui = load_ui_units()

    def counts(units):
        due = [unit for unit in units if not is_reviewed(unit, state)]
        return {"total": len(units), "reviewed": len(units) - len(due), "due": len(due)}

    report = {
        "content": counts(content), "ui": counts(ui),
        "source_issues": state["source_issues"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-items", type=int, default=20, help="0 selects every due content item")
    parser.add_argument("--scope", choices=("all", "articles", "entities", "arcs"), default="all")
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "4")))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--mark-path", action="append", default=[], help="mark a manually reviewed content path")
    parser.add_argument("--mark-ui", action="store_true", help="mark every current UI key as manually reviewed")
    parser.add_argument("--source-issue", default="", help="source issue for one --mark-path item")
    args = parser.parse_args()
    if args.max_items < 0 or args.workers < 1:
        parser.error("--max-items must be >= 0 and --workers must be >= 1")
    if args.source_issue and len(args.mark_path) != 1:
        parser.error("--source-issue requires exactly one --mark-path")

    state = load_state()
    if args.status:
        print_status(state)
        return
    if args.mark_path or args.mark_ui:
        for relative_path in args.mark_path:
            unit = mark_path(state, relative_path, args.source_issue)
            print(f"MANUAL {unit['id']}")
        if args.mark_ui:
            for unit in load_ui_units():
                record_review(state, {"original": unit}, method="manual")
            print("MANUAL all UI keys")
        save_state(state)
        return

    glossary = json.loads(GLOSSARY_FILE.read_text(encoding="utf-8"))
    due = [unit for unit in load_content_units(args.scope) if not is_reviewed(unit, state)]
    due.sort(key=lambda unit: (not prechecks(unit, glossary), unit["path"]))
    selected = due if args.max_items == 0 else due[:args.max_items]
    print(f"{len(selected)} item(s) selected; {len(due)} due in scope {args.scope}")
    for unit in selected:
        flags = prechecks(unit, glossary)
        print(f"  {unit['path']}  flags={len(flags)}")
        if args.dry_run and flags:
            print("    " + "; ".join(flags))
    if args.dry_run or not selected:
        return
    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    done = 0
    failed = []
    tokens_run = 0
    handled = set()

    def record_result(result):
        nonlocal done, tokens_run
        relative_path = result["original"]["path"]
        if relative_path in handled:
            return
        handled.add(relative_path)
        tokens_run += result.get("usage", 0)
        if result["ok"]:
            record_review(state, result)
            done += 1
            print(f"OK {result['original']['path']} changed={result['changed']}")
        else:
            failed.append({"path": result["original"]["path"], "error": result["error"]})
            print(f"FAIL {result['original']['path']}: {result['error']}")
        save_state(state)

    quota_stopped = False
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        executor = ThreadPoolExecutor(max_workers=args.workers)
        futures = {executor.submit(review_one, client, unit, glossary) for unit in selected}
        try:
            for future in as_completed(futures):
                try:
                    record_result(future.result())
                except StopIteration as stop:
                    print(str(stop))
                    quota_stopped = True
                    for pending in futures:
                        pending.cancel()
                    break
        finally:
            executor.shutdown(wait=True, cancel_futures=True)
            for future in futures:
                if future.done() and not future.cancelled():
                    try:
                        result = future.result()
                    except Exception:
                        continue
                    if isinstance(result, dict):
                        if result["original"]["path"] not in handled:
                            record_result(result)
    print(f"Done: {done}/{len(selected)} reviewed ({len(failed)} failed, {tokens_run} tokens).")
    if quota_stopped:
        print("Stopped early at quota guard; reviewed items and state were saved.")


if __name__ == "__main__":
    main()
