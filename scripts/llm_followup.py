#!/usr/bin/env python3
"""Follow-up automation after llm_enrich.py: entity bio_de + arc maintenance.

Reads the run state written by llm_enrich.py (RUN_STATE_FILE), then:
1. Translates bio_de for entities linked to the processed articles (cap 20/run).
2. Updates touched arcs: article_count, new phases, concise regenerated outcome
   (max 80 words, EN+DE) via the Kimi API.

Same throttling rules as llm_enrich.py: serial, max 50% of KIMI_RPM_LIMIT,
early stop below 50% remaining quota. --dry-run needs no API key.
"""

import argparse
import json
import os
import sys
import time

import httpx
import yaml

from llm_enrich import ROOT, call_kimi, frontmatter, write_state

ENTITY_PROMPT = """Translate this Elite Dangerous entity biography into German.
Encyclopaedic, factual tone. German quotation marks „…"; proper names untranslated;
terminology: Supermacht, Sternenhafen, Flottenträger, Megaschiff, unabhängige Piloten,
Allianz/Imperium/Föderation, Pilotenföderation.
Return JSON: {{"bio_de": "..."}}

English biography:
{bio}"""

OUTCOME_PROMPT = """An Elite Dangerous story arc has new developments. Rewrite its outcome
as a concise summary of the CURRENT state (max 80 words, no chronological wall of text),
plus a full German translation. Encyclopaedic tone, German quotation marks „…".
Return JSON: {{"outcome": "...", "outcome_de": "..."}}

Arc: {name}
Current outcome: {outcome}
New developments this run: {new_phases}
"""


def entity_candidates(processed, cap):
    index = {e["name"]: e for e in json.load(open(ROOT / "website/public/data/entities-index.json"))}
    subdirs = {"person": "person", "faction": "faction", "technology": "technology",
               "location": "location", "system": "system", "station": "station",
               "body": "body", "region": "region"}
    todo = []
    for item in processed:
        head, _ = frontmatter(ROOT / item["path"])
        fm = yaml.safe_load(head)
        for key in ("persons", "groups"):
            for name in fm.get(key) or []:
                entity = index.get(name)
                if not entity or entity["type"] not in subdirs:
                    continue
                path = ROOT / "Entities" / subdirs[entity["type"]] / f"{entity['id']}.md"
                if not path.exists():
                    continue
                efm = yaml.safe_load(frontmatter(path)[0])
                if efm.get("bio_de"):
                    continue
                bio = efm.get("bio")
                if not bio:
                    continue
                todo.append((path, bio))
    # dedupe, keep order
    seen, result = set(), []
    for path, bio in todo:
        if path not in seen:
            seen.add(path)
            result.append((path, bio))
    return result[:cap]


def update_arc(arc_id, new_phases, client, dry_run):
    path = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
    head, full = frontmatter(path)
    fm = yaml.safe_load(head)
    # recompute article_count from the archive
    count = 0
    for article in (ROOT / "Archive").rglob("*.md"):
        try:
            afm = yaml.safe_load(frontmatter(article)[0])
        except yaml.YAMLError:
            continue
        if afm and afm.get("arc_id") == arc_id:
            count += 1
    fm["article_count"] = count
    for phase in new_phases:
        if phase not in fm.get("phases", []):
            fm.setdefault("phases", []).append(phase)
    if not dry_run and new_phases:
        prompt = OUTCOME_PROMPT.format(
            name=fm.get("name", arc_id), outcome=fm.get("outcome", ""),
            new_phases="\n".join(new_phases),
        )
        fields, usage = call_kimi(client, prompt)
        fm["outcome"] = fields["outcome"]
        fm["outcome_de"] = fields["outcome_de"]
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
    path.write_text("---\n" + dumped + full[full.index("\n---", 3):], encoding="utf-8")
    yaml.safe_load(path.read_text(encoding="utf-8").split("\n---")[0])
    print(f"ARC {arc_id}: {count} articles, +{len(new_phases)} phase(s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-entities", type=int, default=20)
    args = parser.parse_args()

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    if not os.path.exists(state_file):
        print("No run state - nothing to do")
        return
    processed = json.load(open(state_file)).get("processed", [])
    if not processed:
        print("No processed articles in run state - nothing to do")
        return

    entities = entity_candidates(processed, args.max_entities)
    arcs = {}
    for item in processed:
        if item.get("arc_id"):
            head, _ = frontmatter(ROOT / item["path"])
            fm = yaml.safe_load(head)
            phase = f"{fm['title']} ({fm['date']})"
            arcs.setdefault(item["arc_id"], []).append(phase)

    print(f"Entities to translate: {len(entities)} | arcs to update: {list(arcs)}")
    for path, _ in entities:
        print(f"  {path.relative_to(ROOT)}")
    if args.dry_run:
        return
    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    done_e, done_a = 0, 0
    tokens_run = 0
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        for path, bio in entities:
            try:
                fields, usage = call_kimi(client, ENTITY_PROMPT.format(bio=bio))
                tokens_run += usage
                head, full = frontmatter(path)
                fm = yaml.safe_load(head)
                fm["bio_de"] = fields["bio_de"]
                dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
                path.write_text("---\n" + dumped + full[full.index("\n---", 3):], encoding="utf-8")
                done_e += 1
                print(f"OK {path.relative_to(ROOT)}")
            except StopIteration as stop:
                print(str(stop))
                break
            except Exception as err:
                print(f"SKIP {path.name}: {err}")
            time.sleep(delay)
        for arc_id, phases in arcs.items():
            try:
                done_a += 0
                update_arc(arc_id, phases, client, dry_run=False)
                done_a += 1
            except StopIteration as stop:
                print(str(stop))
                break
            except Exception as err:
                print(f"ARC FAILED {arc_id}: {err}")
            time.sleep(delay)
    print(f"Done: {done_e} entities, {done_a} arcs.")
    write_state({"entities_done": done_e, "arcs_done": done_a, "tokens_followup": tokens_run})


if __name__ == "__main__":
    main()
