# German Translation Review Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Review and correct every existing German translation against its English source, beginning with the two Sol articles, and add a resumable review pipeline for the full corpus.

**Architecture:** Manual reference edits establish the editorial standard. A standalone Python review engine inventories content, hashes source/translation pairs, prioritizes suspicious text, requests structured revisions through the existing Kimi client, validates responses, and writes only approved `*_de` fields. The existing unified Actions workflow runs bounded review batches before audio generation; UI strings are reviewed directly in the TypeScript dictionary and fingerprinted in the same review state.

**Tech Stack:** Python 3.12, PyYAML, httpx, existing Kimi API/QuotaGuard helpers, GitHub Actions, TypeScript/Astro 6.2, pnpm.

**Reference:** `docs/superpowers/specs/2026-12-29-german-translation-review-design.md`

**Testing constraint:** This repository has no Python or website test suite. Do not add test scaffolding. Use the inline assertion commands, dry runs, YAML read-backs, graph build, Astro build, and full-text editorial checks specified below.

---

## File map

- Create `scripts/translation_glossary_de.json`: reviewed terminology and known problem phrases used by prompts and prechecks.
- Create `scripts/translation_review.py`: inventory, fingerprints, prechecks, Kimi review, validation, atomic writes, manual review markers, status reporting, and CLI.
- Generate `scripts/translation_review_state.json`: per-item source/translation hashes, review metadata, and source issues; never edit its item records by hand.
- Modify `Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md`: correct all German fields while retaining the English title/body mismatch as a reported source issue.
- Modify `Archive/3301/02/14_underground_racers_spotted_in_and_around_sol.md`: correct the actual racing article's German fields.
- Modify `.github/workflows/enrich-translate.yml`: optional review inputs, review step before TTS, state commit, dry-run support, and status mail outcome.
- Modify `website/src/i18n/dict.ts`: editorial corrections after comparing every German UI value with its English key.
- Modify `AGENTS.md`: operating commands and state semantics for translation review.

### Task 1: Correct the two Sol reference articles

**Files:**
- Modify: `Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md`
- Modify: `Archive/3301/02/14_underground_racers_spotted_in_and_around_sol.md`

- [ ] **Step 1: Replace the German fields in the 8 February article**

Read the complete file first. Keep every English field and the English body unchanged. Replace `title_de` through `body_de` with these values, preserving the existing field order and YAML frontmatter style:

```yaml
title_de: Illegale Rennen in und um Sol gesichtet
summary_de: Der Chelomy-Vision-Kampfclub in Balaikda veranstaltet nicht genehmigte Kämpfe im Luftraum über
  der Station. Gewinner erhalten Credits und Ruhm, während Verlierer häufig im medizinischen Zentrum landen.
  Nach einem brutalen Wettbewerb mit unmodifizierten Sidewindern wird für das wöchentliche Treffen ein noch
  härterer Kampf erwartet.
player_impact_de: Unabhängige Piloten konnten an den wöchentlichen, nicht genehmigten Kämpfen über Chelomy
  Vision in Balaikda teilnehmen, darunter an Wettbewerben mit unmodifizierten Sidewindern, und um Credits
  und Ansehen kämpfen.
modern_impact_de: Der Chelomy-Vision-Kampfclub steht für die gefährliche illegale Kampfkultur der frühen
  3300er-Jahre und bot unabhängigen Piloten eine Alternative zu offiziellen Konfliktzonen.
body_de: 'Nicht genehmigter Kampfclub – Chelomy Vision, Balaikda

  Der Krieg mag vorüber sein, doch mit der Ankunft des Chelomy-Vision-Kampfclubs leben die Kämpfe in Balaikda
  weiter.

  Die Mitglieder liefern sich gefährliche, nicht genehmigte Kämpfe im Luftraum über Chelomy Vision. Der Gewinner
  kehrt mit Credits und Ruhm nach Hause; die Verlierer verbringen das Wochenende im medizinischen Zentrum.

  In der vergangenen Woche veranstaltete der Club einen Wettbewerb mit unmodifizierten Sidewindern, der verheerende
  Schäden hinterließ. Für diese Woche wird ein noch erbitterterer Kampf erwartet. Angesichts der hohen Credit-Preise
  dürften unabhängige Piloten von überallher anreisen, um zu beweisen, dass sie gut genug sind, um ihren
  Lebensunterhalt damit zu verdienen. Die Treffen finden wöchentlich um 05:00 Uhr Universalzeit statt.'
```

The title deliberately translates the English title even though the body concerns a fight club. Do not disguise that source mismatch.

- [ ] **Step 2: Replace the German fields in the 14 February article**

Read the complete file first. Keep every English field and the English body unchanged. Replace `title_de` through `body_de` with:

```yaml
title_de: Illegale Rennen in und um Sol gesichtet
summary_de: CMDRs wurden mit Eagle-Jägern von Core Dynamics bei Hochgeschwindigkeitsrennen nahe Sol gesichtet.
  Sie flogen gefährliche Manöver durch Andocköffnungen und um Stationen wie Ashby City in Luyten's Star und
  Solo Orbiter in Altair. Scans zeigten, dass die Schiffe nicht für den Kampf ausgerüstet waren. Da die Federal
  Security Forces nicht eingriffen, duldete die Föderation die inoffizielle Rennserie offenbar, die ihren
  Ursprung Berichten zufolge bei Erde und Mond hatte.
player_impact_de: Unabhängige Piloten konnten Sol, Luyten's Star oder Altair aufsuchen, um die inoffiziellen
  Rennen zu beobachten oder selbst daran teilzunehmen. Enge Flugmanöver und gefährliche Anflüge auf Stationen
  waren dabei besonders riskant.
modern_impact_de: Der Bericht dokumentiert ein frühes Beispiel für die Rennsportkultur der Piloten und für
  informelle Wettbewerbe jenseits offizieller Veranstaltungen. Er zeigt, wie unabhängige Piloten eigene
  Freizeitaktivitäten entwickelten und wie Behörden diese mitunter duldeten.
body_de: 'Es spricht sich herum, dass eine Gruppe von CMDRs mit Eagle-Jägern von Core Dynamics nahe dem Sol-System
  Hochgeschwindigkeitsrennen geflogen ist. Händler, die Ashby City in Luyten''s Star besuchten, berichteten,
  die Piloten bei gefährlichen Manövern durch die Andocköffnung und um die Station gesehen zu haben. Ähnliche
  Meldungen kamen aus dem Altair-System: Bei ihrer Ankunft an der Station Solo Orbiter trafen Besucher dort
  auf mehrere farbenfroh lackierte Eagles.

  „Die Piloten machten deutlich, dass sie niemandem schaden wollten. Ihre Waffenaufhängungen waren eingefahren,
  und Subsystemscans ergaben, dass die Raumschiffe nicht für den Kampf ausgerüstet waren.“

  Gerüchten zufolge begann diese inoffizielle Rennserie im Erde-Mond-System im nahe gelegenen Sol-System.
  Die Föderation scheint die Veranstaltungen vorerst zu dulden, denn die Federal Security Forces haben nicht
  versucht einzugreifen.

  – CMDR FatHaggard'
```

- [ ] **Step 3: Verify YAML and editorial fidelity**

Run:

```bash
python - <<'PY'
from pathlib import Path
import yaml

paths = [
    Path('Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md'),
    Path('Archive/3301/02/14_underground_racers_spotted_in_and_around_sol.md'),
]
for path in paths:
    text = path.read_text(encoding='utf-8')
    fm = yaml.safe_load(text.split('---', 2)[1])
    for key in ('title_de', 'summary_de', 'player_impact_de', 'modern_impact_de', 'body_de'):
        assert isinstance(fm[key], str) and fm[key].strip(), (path, key)
    assert 'Untergrundrenner' not in text
    assert 'Untergrundrennzirkus' not in text
    assert 'werksmäßigen Sidewindern' not in text
    print(path, 'OK')
PY
```

Expected: both paths print `OK`. Read both complete German texts against the English source and confirm that no statement, number, quote, or byline was dropped. Confirm that the 8 February English title/body mismatch is still visible rather than silently repaired.

- [ ] **Step 4: Commit the reference corrections**

```bash
git add Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md Archive/3301/02/14_underground_racers_spotted_in_and_around_sol.md
git commit -m "fix: revise German Sol article translations"
```

### Task 2: Add the glossary and resumable review engine

**Files:**
- Create: `scripts/translation_glossary_de.json`
- Create: `scripts/translation_review.py`
- Reference: `scripts/llm_enrich.py:298-400`
- Reference: `scripts/llm_followup.py:177-206`

- [ ] **Step 1: Create the glossary**

Write `scripts/translation_glossary_de.json`:

```json
{
  "terms": {
    "frame shift drive": "Frameshiftantrieb",
    "fleet carrier": "Flottenträger",
    "starport": "Sternenhafen",
    "megaship": "Megaschiff",
    "independent pilots": "unabhängige Piloten",
    "community goal": "Community-Goal",
    "cargo rack": "Frachtgestell",
    "stock Sidewinder": "unmodifizierter Sidewinder",
    "underground racing circuit": "inoffizielle Rennserie"
  },
  "flag_terms": [
    "Untergrundrenner",
    "Untergrundrennzirkus",
    "Frachtregal",
    "Vertriebssilo",
    "werksmäßige Sidewinder",
    "werksmäßigen Sidewindern"
  ]
}
```

- [ ] **Step 2: Implement the complete review engine**

Write `scripts/translation_review.py` with the following content:

```python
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
```

- [ ] **Step 3: Run inline behavioral assertions before using the engine**

Run from the repository root:

```bash
python - <<'PY'
from scripts.translation_review import prechecks, validate_response

unit = {
    'sources': {'body_de': 'Two pilots delivered 1,000 units at 05:00.'},
    'translations': {'body_de': 'Untergrundrenner mit "Zitat" und 2 Piloten.'},
}
glossary = {'flag_terms': ['Untergrundrenner']}
flags = prechecks(unit, glossary)
assert any('flagged-term' in flag for flag in flags), flags
assert any('ascii-double-quote' in flag for flag in flags), flags

valid = {
    'sources': {'body_de': 'Two pilots delivered 1,000 units at 05:00.'},
    'translations': {'body_de': 'Zwei Piloten lieferten 1.000 Einheiten um 05:00 Uhr.'},
}
response = {
    'fields': {'body_de': 'Zwei Piloten lieferten 1.000 Einheiten um 05:00 Uhr.'},
    'reasons': {}, 'source_issue': '',
}
fields, _, _ = validate_response(valid, response)
assert fields == valid['translations']
try:
    validate_response(valid, {'fields': {'body_de': 'Zwei Piloten lieferten viele Einheiten pünktlich am Zielort.'}, 'reasons': {}})
except ValueError as err:
    assert 'numeric content differs' in str(err), err
else:
    raise AssertionError('missing numeric-content rejection')
print('review engine assertions OK')
PY
```

Expected: `review engine assertions OK`. If import parsing or an assertion fails, correct the implementation before reviewing real content.

### Task 3: Validate inventory, record manual reference reviews, and test dry-run safety

**Files:**
- Generate: `scripts/translation_review_state.json`
- Verify: `scripts/translation_review.py`

- [ ] **Step 1: Validate UI parsing and content inventory**

Run:

```bash
python - <<'PY'
from scripts.translation_review import load_content_units, load_ui_units

content = load_content_units('all')
ui = load_ui_units()
assert len(content) > 5000, len(content)
assert len(ui) >= 100, len(ui)
assert len({unit['id'] for unit in content + ui}) == len(content) + len(ui)
print(f'inventory OK: {len(content)} content units, {len(ui)} UI keys')
PY
```

Expected: `inventory OK` with more than 5,000 content units and at least 100 UI keys. A lower content count means translated fields or source extraction are being skipped; inspect and fix that before continuing.

- [ ] **Step 2: Mark the two manually reviewed reference articles and the source issue**

Run:

```bash
python scripts/translation_review.py \
  --mark-path Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md \
  --source-issue "The English title concerns underground racing, but the English body concerns the Chelomy Vision fight club."
python scripts/translation_review.py \
  --mark-path Archive/3301/02/14_underground_racers_spotted_in_and_around_sol.md
python scripts/translation_review.py --status
```

Expected: two `MANUAL` lines followed by a JSON report. The report contains `source_issues["article:85c897b3-a050-5ace-946f-15310132c7dd"]`; content `reviewed` is at least 2 and UI `due` equals UI `total`.

- [ ] **Step 3: Verify that dry-run is read-only**

Run:

```bash
before=$(sha256sum scripts/translation_review_state.json)
python scripts/translation_review.py --dry-run --max-items 10 --scope articles
after=$(sha256sum scripts/translation_review_state.json)
test "$before" = "$after"
```

Expected: ten or fewer candidates are listed with precheck reasons, and the final `test` exits 0. No API key is required and no content file changes.

- [ ] **Step 4: Commit the review engine and initial state**

```bash
git add scripts/translation_review.py scripts/translation_glossary_de.json scripts/translation_review_state.json
git commit -m "feat: add resumable German translation review"
```

### Task 4: Add optional review batches to the unified workflow

**Files:**
- Modify: `.github/workflows/enrich-translate.yml:13-34`
- Modify: `.github/workflows/enrich-translate.yml:92-137`
- Modify: `.github/workflows/enrich-translate.yml:185-237`
- Modify: `.github/workflows/enrich-translate.yml:301-311`

- [ ] **Step 1: Add dispatch inputs**

Insert these inputs immediately after `arc_backfill_now` and before `dry_run`:

```yaml
      review_now:
        description: Review existing German translations even when no enrichment work is pending
        type: boolean
        default: false
      review_cap:
        description: Maximum existing translated items to review in this run (0 = all due)
        default: '25'
        required: false
      review_scope:
        description: Content scope for translation review
        type: choice
        options:
          - all
          - articles
          - entities
          - arcs
        default: all
```

- [ ] **Step 2: Make review-only runs eligible for processing and dry-run preview**

In `Check pending work`, add `REVIEW_NOW: ${{ inputs.review_now }}` to the step's `env`. Change the Python assignment to:

```python
          has_work = (
              pending_articles > 0
              or os.environ.get("ARC_BACKFILL_NOW") == "true"
              or os.environ.get("REVIEW_NOW") == "true"
          )
```

Replace the `Dry-run preview` step's `run` block with:

```yaml
        run: |
          python3 scripts/llm_enrich.py --dry-run --max-articles "${{ inputs.max_articles || 50 }}"
          if [ "${{ inputs.review_now }}" = "true" ]; then
            python3 scripts/translation_review.py --dry-run \
              --max-items "${{ inputs.review_cap || 25 }}" \
              --scope "${{ inputs.review_scope || 'all' }}"
          fi
```

- [ ] **Step 3: Run review after follow-up and before audio generation**

Insert this step immediately before `Validate enrichment (informational)`:

```yaml
      - name: Review existing German translations
        id: review
        if: ${{ inputs.review_now }}
        continue-on-error: true
        env:
          KIMI_API_KEY: ${{ secrets.KIMI_API_KEY }}
          KIMI_MODEL: ${{ vars.KIMI_MODEL || 'k3.2-flash' }}
          KIMI_WORKERS: '4'
          KIMI_RPM_LIMIT: '120'
          KIMI_REASONING_EFFORT: 'low'
          RUN_STATE_FILE: /tmp/llm_run_state.json
        run: |
          python3 scripts/translation_review.py \
            --max-items "${{ inputs.review_cap || 25 }}" \
            --scope "${{ inputs.review_scope || 'all' }}"
```

This placement ensures that modified `body_de` hashes reach the existing DE audio queue in the same run.

- [ ] **Step 4: Persist review state and report the review outcome**

In `Commit and push content changes (9a)`, replace the `git add` lines with:

```yaml
          git add Archive/ Entities/ scripts/llm_usage_state.json
          if [ -f scripts/translation_review_state.json ]; then git add scripts/translation_review_state.json; fi
          if [ -f logs/llm_errors.jsonl ]; then git add logs/llm_errors.jsonl; fi
```

In the status mail command, include the review step between follow-up and TTS:

```yaml
        run: python3 scripts/send_status_mail.py "enrich=${{ steps.enrich.outcome }} backfill=${{ steps.backfill.outcome }} followup=${{ steps.followup.outcome }} review=${{ steps.review.outcome }} tts=${{ steps.audio_tts.outcome }} sync=${{ steps.audio_sync.outcome }}" "${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}"
```

- [ ] **Step 5: Validate workflow syntax and review gating**

Run:

```bash
python - <<'PY'
from pathlib import Path
import yaml

path = Path('.github/workflows/enrich-translate.yml')
data = yaml.safe_load(path.read_text(encoding='utf-8'))
assert isinstance(data, dict)
text = path.read_text(encoding='utf-8')
assert 'review_now:' in text
assert 'python3 scripts/translation_review.py' in text
assert text.index('Review existing German translations') < text.index('Generate audio for new hashes only')
assert 'scripts/translation_review_state.json' in text
print('workflow YAML and review ordering OK')
PY
```

Expected: `workflow YAML and review ordering OK`. Confirm the existing `process` condition still skips ordinary dry runs and that `review_now=true` sets `has_work=true` even with no pending enrichment.

- [ ] **Step 6: Commit workflow integration**

```bash
git add .github/workflows/enrich-translate.yml
git commit -m "ci: add optional German translation review batches"
```

### Task 5: Review every UI string and fingerprint the dictionary

**Files:**
- Modify: `website/src/i18n/dict.ts:206-384`
- Update: `scripts/translation_review_state.json` via CLI only

- [ ] **Step 1: Compare every UI key and apply the identified corrections**

Read the complete `en` and `de` tables and compare every key, including interpolation placeholders. Apply at least these exact replacements in `de`; retain all keys and `{placeholder}` tokens:

```typescript
  metaTitleDefault: 'ED Lore — Elite-Dangerous-Archiv',
  futureImpact: 'Bedeutung heute',
  relatedArcs: 'Zugehörige Story-Arcs',
  searchPlaceholderAi: 'Artikel, Entitäten und Story-Arcs suchen … (official: / chronicle: / cmdr:)',
  searchPlaceholderRaw: 'Rohtext der Artikel durchsuchen … (official: / chronicle: / cmdr:)',
  rawModeHint: 'Rohtextmodus – durchsucht Artikeltitel und Volltext',
  initialisingGraph: 'Netzwerk wird initialisiert…',
  firstSeen: 'Erste Erwähnung: {date}',
  bodyData: 'Himmelskörperdaten',
  distanceToArrival: 'Entfernung zum Ankunftspunkt:',
  approxLocation: 'Ungefährer Standort:',
  outcomeTitle: 'Ausgang',
  keyFigures: 'Zentrale Akteure',
  mapTitle: 'Beziehungsnetzwerk der Entitäten',
  mapDescription:
    'Interaktive Netzwerkkarte aller Elite-Dangerous-Lore-Entitäten und ihrer Beziehungen im Zeitraum 3301–3312.',
  mapExplainer:
    'Netzwerk von Lore-Entitäten, die durch gemeinsame Erwähnungen in GalNet-Artikeln verbunden sind. Verwende den Schieberegler, um die Dichte einzustellen. Wähle einen Knoten aus, um sein Profil zu öffnen. Bewege den Zeiger über einen Knoten, um direkte Verbindungen hervorzuheben. Zum Zoomen verwendest du das Mausrad oder eine Pinch-Geste.',
  mapUnavailableBody:
    'Die Beziehungskarte basiert auf KI-extrahierten Entitäten und ihren Mustern gemeinsamer Erwähnungen. Wechsle in den KI-erweiterten Modus, um das interaktive Netzwerk zu erkunden.',
```

For every key not listed above, retain the existing value only after confirming that it is idiomatic, accurate for its UI context, and consistent in du-form and terminology. Correct any additional failure directly in the same table; do not change English values to make German review state match.

- [ ] **Step 2: Assert dictionary parity and placeholders**

Run:

```bash
python - <<'PY'
import re
from scripts.translation_review import load_ui_units

units = load_ui_units()
for unit in units:
    key = unit['id'].split(':', 1)[1]
    en = unit['sources']['text']
    de = unit['translations']['text']
    assert set(re.findall(r'\{\w+\}', en)) == set(re.findall(r'\{\w+\}', de)), key
    assert de.strip(), key
print(f'UI parity OK: {len(units)} keys')
PY
cd website && pnpm build
```

Expected: `UI parity OK` followed by a successful Astro production build with no missing-i18n-key warnings.

- [ ] **Step 3: Inspect generated German pages**

Run `cd website && pnpm preview --host 127.0.0.1` as a background task. Open the generated `/ed-lore/de/`, one `/ed-lore/de/entity/.../` page, and one `/ed-lore/de/arc/.../` page. Verify header controls, search placeholder, loading/error labels, entity data labels, arc headings, and map text where available. Stop the preview task afterward.

- [ ] **Step 4: Mark all manually reviewed UI keys**

Only after the full-table comparison and page inspection, run:

```bash
python scripts/translation_review.py --mark-ui
python scripts/translation_review.py --status
```

Expected: `MANUAL all UI keys`; the status report shows `"ui": {"total": N, "reviewed": N, "due": 0}` with the same N throughout.

- [ ] **Step 5: Commit UI corrections and review state**

```bash
git add website/src/i18n/dict.ts scripts/translation_review_state.json
git commit -m "fix: polish German interface translations"
```

### Task 6: Document the review operation and run local acceptance checks

**Files:**
- Modify: `AGENTS.md` after Section 6b
- Verify: `Archive/`, `Entities/`, `website/public/data/`

- [ ] **Step 1: Add operating documentation**

Insert this subsection after Section 6b and before Section 7:

```markdown
### 6c. German Translation Review

Existing German content is reviewed against its English source with `scripts/translation_review.py`. Reviewed terminology lives in `scripts/translation_glossary_de.json`; `scripts/translation_review_state.json` stores source/translation SHA-256 hashes, review metadata, and English source issues. A source or German edit invalidates that item's review automatically.

- Preview: `python scripts/translation_review.py --dry-run --max-items 20 --scope all`
- Progress/source issues: `python scripts/translation_review.py --status`
- Manual content review marker: `python scripts/translation_review.py --mark-path <repo-relative-path> [--source-issue "..."]`
- Manual UI marker after reviewing the full dictionary: `python scripts/translation_review.py --mark-ui`
- Actions: manually dispatch `Enrich & Translate (Kimi)` with `review_now=true`, `review_cap` (default 25), and `review_scope` (`all`, `articles`, `entities`, or `arcs`). Review runs after follow-up and before audio; changed `body_de` hashes therefore enter DE TTS automatically.

The review engine preserves English canonical fields, writes only existing `*_de` keys, verifies numeric content and German quote balance, rereads every write, and skips items whose source or translation changed during the API call. UI keys require manual editorial review and are not sent by the content batch runner. Full completion requires content and UI `due` counts of zero and no remaining DE audio hash backlog.
```

Update the Section 6b process overview to name the optional review step between follow-up and validation/audio, and add the two review state/glossary files to the relevant structure or script table if present.

- [ ] **Step 2: Run enrichment validation and graph build**

Run:

```bash
python scripts/validate_enrichment.py
python scripts/build_graph.py
```

Expected: the graph build completes and writes updated client JSONs. The validation script may report pre-existing archive issues; record those separately and fix only failures introduced by the edited files.

- [ ] **Step 3: Verify reference text in generated data**

Run:

```bash
python - <<'PY'
import json

bodies = json.load(open('website/public/data/galnet-bodies-de.json', encoding='utf-8'))
translations = json.load(open('website/public/data/translations-de.json', encoding='utf-8'))
first = '85c897b3-a050-5ace-946f-15310132c7dd'
second = '1f71dbb5-7fd6-56c2-9803-6a7483b392f2'
for uuid in (first, second):
    assert translations['articles'][uuid]['title_de'] == 'Illegale Rennen in und um Sol gesichtet'
    assert 'Untergrundrennzirkus' not in bodies[uuid]
    assert 'werksmäßigen Sidewindern' not in bodies[uuid]
assert 'Chelomy-Vision-Kampfclubs' in bodies[first]
assert 'inoffizielle Rennserie' in bodies[second]
print('generated reference translations OK')
PY
```

Expected: `generated reference translations OK`.

- [ ] **Step 4: Review the final diff and commit documentation/data**

Run `git status --short` and `git diff --check`. Inspect generated JSON changes to ensure they follow from content edits. Remove only temporary files created by these verification commands. Then run:

```bash
git add AGENTS.md website/public/data/ lore_graph.json
git add -f website/public/data/translations-de.json
git commit -m "docs: document German translation review process"
```

If the tracked graph/data outputs contain unrelated changes from pre-existing source content, include only the outputs required by this work and report the unrelated baseline instead of editing source files to silence it.

### Task 7: Complete all content review batches without starving audio

**Files:**
- Update via review engine: `Archive/**/*.md`, `Entities/**/*.md`
- Update via review engine: `scripts/translation_review_state.json`
- Update via existing audio pipeline: `scripts/audio_manifest_de.json`
- Verify: `logs/llm_errors.jsonl`

- [ ] **Step 1: Push the reviewed pipeline using the required GitHub account**

Because this step publishes the pipeline and starts automated content changes, obtain the user's explicit approval for push/workflow dispatch. Then run:

```bash
gh auth switch --user KernicDE && gh auth setup-git
git push origin main
```

After Git operations, restore the device account with `gh auth switch --user NicolasKerscher` as required by `AGENTS.md`.

- [ ] **Step 2: Run bounded review batches**

For each batch, use the GitHub account handling above and dispatch:

```bash
gh workflow run enrich-translate.yml --ref main \
  -f review_now=true -f review_cap=25 -f review_scope=all -f audio_minutes=90
sleep 10
run_id=$(gh run list --workflow enrich-translate.yml --event workflow_dispatch --limit 1 --json databaseId --jq '.[0].databaseId')
gh run watch "$run_id" --exit-status
git pull --rebase --autostash -X theirs origin main
python scripts/translation_review.py --status
python scripts/audio_remaining.py
```

Expected: reviewed content increases; completed items stay reviewed after the pull; failures appear in `logs/llm_errors.jsonl`; changed DE audio is synthesized/uploaded subject to the time cap. Review at least three changed items from every batch in full against their English sources, including one flagged item and one body translation. If a batch reveals a systematic error, stop dispatching, correct the prompt/glossary/validator or affected texts, and mark changed hashes due again before resuming.

Continue with bounded batches while content `due` is greater than zero. A quota-guard stop is a valid partial run: keep its committed successes and resume in the next available quota window. Do not raise quota limits or disable the guard to finish faster.

- [ ] **Step 3: Verify full source and translation coverage**

Run:

```bash
python - <<'PY'
import json
from scripts.translation_review import load_content_units, load_state

state = load_state()
units = load_content_units('all')
due = [unit['id'] for unit in units if not (
    state['items'].get(unit['id'], {}).get('source_hash') == unit['source_hash']
    and state['items'].get(unit['id'], {}).get('de_hash') == unit['de_hash']
    and state['items'].get(unit['id'], {}).get('status') == 'reviewed'
)]
assert not due, f'{len(due)} content items remain due: {due[:10]}'
print(f'all {len(units)} current content units reviewed with matching hashes')
print(f"source issues recorded: {len(state['source_issues'])}")
PY
python scripts/translation_review.py --status
```

Expected: all current content units have matching reviewed hashes; both content and UI `due` counts are zero. Read the complete source-issue list and report each item separately. The known 8 February mismatch must remain recorded.

- [ ] **Step 4: Finish any DE audio hash backlog through Actions**

If `python scripts/audio_remaining.py` reports a nonzero `de` count, dispatch additional unified workflow runs with normal enrichment settings and a bounded `audio_minutes` value, using the same account handling and run-watch commands from Step 2. Continue until:

```bash
python scripts/audio_remaining.py
```

prints `{"de": 0, "en": 0}` (key order may differ). Do not generate production audio locally.

- [ ] **Step 5: Run final verification and report completion**

Run:

```bash
python scripts/validate_enrichment.py
python scripts/build_graph.py
cd website && pnpm build
```

Confirm the most recent Pages deployment succeeded at `https://github.com/KernicDE/ed-lore/actions`. Inspect the live German versions of both Sol articles and a sample of reviewed entity/arc pages. Final status must include total reviewed content units, UI keys, source issues, failed items still pending (which must be zero for completion), and DE/EN audio backlog counts.
