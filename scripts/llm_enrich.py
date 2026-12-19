#!/usr/bin/env python3
"""Enrich and translate GalNet articles via the Kimi API (OpenAI-compatible).

Throttled by design: serial requests at at most 50% of the configured rate limit,
a small per-run article cap, and an early stop when response headers report that
less than 50% of the request/token quota remains.

Usage:
    python scripts/llm_enrich.py --dry-run
    KIMI_API_KEY=... python scripts/llm_enrich.py --max-articles 10

Environment:
    KIMI_API_KEY     required (never commit it)
    KIMI_BASE_URL    default https://api.moonshot.ai/v1
    KIMI_MODEL       default kimi-latest
    KIMI_RPM_LIMIT   account requests-per-minute limit (default 60); the script
                     uses at most half of it.
"""

import argparse
import json
import os
import pathlib
import sys
import time

import httpx
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "Archive"
REQUIRED_DE = ("title_de", "summary_de", "player_impact_de", "modern_impact_de", "body_de")
REQUIRED_EN = ("summary", "player_impact", "modern_impact", "topics")

PROMPT = """You enrich and translate an Elite Dangerous GalNet news article for a lore archive.

Article title: {title}
Article date (in-game): {date}
Existing English fields (may be empty): {existing}
English article body:
{body}

Existing story arc ids (use one ONLY if the article clearly belongs to it, else null):
{arcs}

Return a single JSON object with these keys:
- summary: 1-3 sentence English content summary
- player_impact: what independent pilots could concretely do (or "Not specifically mentioned")
- modern_impact: why this matters for lore/players today
- entities: list of {{"name", "type", "role"}} for people/factions/technologies/systems/stations mentioned (type: person|faction|technology|system|station)
- locations: list of star systems or significant places (real places only, no sentence fragments)
- topics: 2-4 lowercase tags
- arc_id: an existing arc id from the list above, or null, or a NEW slug if the article
  clearly starts a new storyline. When using a new slug, also provide arc_new with keys
  name, description, description_de, summary, summary_de, outcome, outcome_de
  (concise, max 80 words each).
- title_de: German title
- summary_de, player_impact_de, modern_impact_de: full German translations
- body_de: complete German translation of the article body, no shortening

Rules: German quotation marks „…" and ‚…'; proper names untranslated (Thargoid, Aegis, NMLA, person/system names); terminology: Frameshiftantrieb, Flottenträger, Sternenhafen, Megaschiff, unabhängige Piloten, Supermacht, Allianz/Imperium/Föderation, Pilotenföderation, Community-Goal. Encyclopaedic, factual tone. Respond with JSON only."""


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None, text
    end = text.index("\n---", 3)
    return text[3:end], text


def find_candidates(limit):
    unenriched, untranslated = [], []
    for p in ARCHIVE.rglob("*.md"):
        head, _ = frontmatter(p)
        if head is None:
            continue
        try:
            fm = yaml.safe_load(head)
        except yaml.YAMLError:
            continue
        if not fm or "uuid" not in fm or "date" not in fm:
            continue
        entry = (str(fm["date"]), p)
        if not fm.get("summary"):
            unenriched.append(entry)
        elif any(fm.get(k) in (None, "") for k in REQUIRED_DE):
            untranslated.append(entry)
    # newest first, unenriched take priority
    unenriched.sort(reverse=True)
    untranslated.sort(reverse=True)
    return (unenriched + untranslated)[:limit]


def remaining_below_half(headers):
    """True when any x-ratelimit-remaining/limit header pair reports <50% left."""
    limits = {k.replace("-remaining-", "-limit-"): v for k, v in headers.items() if "-limit-" in k}
    for key, value in headers.items():
        if "-remaining-" not in key:
            continue
        limit = limits.get(key.replace("-remaining-", "-limit-"))
        try:
            if limit and float(value) < 0.5 * float(limit):
                return True
        except ValueError:
            continue
    return False


def call_kimi(client, prompt):
    response = client.post(
        "/chat/completions",
        json={
            "model": os.environ.get("KIMI_MODEL", "kimi-latest"),
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        },
    )
    if response.status_code == 429:
        raise RuntimeError("rate limited (429)")
    response.raise_for_status()
    if remaining_below_half(response.headers):
        raise StopIteration("less than 50% of the API quota remains - stopping")
    data = response.json()
    return json.loads(data["choices"][0]["message"]["content"]), response.headers


def create_arc(arc_id, arc):
    """Create a new arc file from the LLM-provided arc_new object."""
    record = {
        "id": arc_id, "name": arc["name"], "type": "arc",
        "start_date": None, "end_date": None, "article_count": 0,
        "key_entities": [],
        "description": arc.get("description", ""),
        "description_de": arc.get("description_de", ""),
        "phases": [],
        "summary": arc.get("summary", ""),
        "summary_de": arc.get("summary_de", ""),
        "status": "Ongoing",
        "outcome": arc.get("outcome", ""),
        "outcome_de": arc.get("outcome_de", ""),
        "significance": "medium",
    }
    path = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
    path.write_text("---\n" + yaml.safe_dump(record, allow_unicode=True, sort_keys=False, width=100) + "---\n", encoding="utf-8")
    print(f"NEW ARC {arc_id}")


def apply_fields(path, fields):
    head, full = frontmatter(path)
    fm = yaml.safe_load(head)
    new = {k: v for k, v in fields.items() if k in (*REQUIRED_EN, *REQUIRED_DE, "entities", "locations", "arc_id")}
    if "arc_id" in new and not new["arc_id"]:
        new["arc_id"] = None
    if new.get("arc_id") and not (ROOT / "Entities" / "Arcs" / f"{new['arc_id']}.md").exists():
        arc = fields.get("arc_new")
        if arc and arc.get("name"):
            create_arc(new["arc_id"], arc)
        else:
            new["arc_id"] = None
    fm.update(new)
    for key in (*REQUIRED_EN, *REQUIRED_DE):
        if fm.get(key) in (None, ""):
            raise ValueError(f"{path}: missing {key}")
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100).rstrip("\n")
    path.write_text("---\n" + dumped + full[full.index("\n---", 3):], encoding="utf-8")
    # verify the written file parses
    yaml.safe_load(path.read_text(encoding="utf-8").split("\n---")[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    candidates = find_candidates(args.max_articles)
    print(f"{len(candidates)} article(s) selected (cap {args.max_articles})")
    for date, p in candidates:
        print(f"  {date}  {p.relative_to(ROOT)}")
    if args.dry_run or not candidates:
        return

    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    arc_ids = [p.stem for p in (ROOT / "Entities" / "Arcs").glob("*.md")]
    done = 0
    processed = []
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.moonshot.ai/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        for date, path in candidates:
            head, full = frontmatter(path)
            fm = yaml.safe_load(head)
            body = full.split("\n---", 1)[1].strip() if "\n---" in full else ""
            prompt = PROMPT.format(
                title=fm["title"], date=date,
                existing={k: fm.get(k) for k in REQUIRED_EN if fm.get(k)},
                body=body, arcs="\n".join(arc_ids),
            )
            for attempt in range(4):
                try:
                    fields, _ = call_kimi(client, prompt)
                    break
                except StopIteration as stop:
                    print(str(stop))
                    print(f"Stopped early: {done} article(s) processed.")
                    write_state({"processed": processed, "articles_done": done})
                    return
                except (RuntimeError, httpx.HTTPError, json.JSONDecodeError) as err:
                    if attempt == 3:
                        print(f"SKIP {path.name}: {err}")
                        fields = None
                    else:
                        time.sleep(delay * (2 ** (attempt + 1)))
            if fields is None:
                continue
            try:
                apply_fields(path, fields)
                done += 1
                processed.append({"path": str(path.relative_to(ROOT)), "arc_id": fields.get("arc_id")})
                print(f"OK {path.relative_to(ROOT)}")
            except (ValueError, yaml.YAMLError) as err:
                print(f"VALIDATION FAILED {path.name}: {err} - reverting")
                path.write_text(full, encoding="utf-8")
            time.sleep(delay)
    print(f"Done: {done}/{len(candidates)} article(s) processed.")
    write_state({"processed": processed, "articles_done": done})


def write_state(state):
    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    existing = {}
    if os.path.exists(state_file):
        existing = json.load(open(state_file))
    existing.update(state)
    with open(state_file, "w") as fh:
        json.dump(existing, fh)


if __name__ == "__main__":
    main()
