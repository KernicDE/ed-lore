#!/usr/bin/env python3
"""Follow-up automation after llm_enrich.py: entity bio_de + arc maintenance.

Reads the run state written by llm_enrich.py (RUN_STATE_FILE), then:
1. Translates bio_de for entities linked to the processed articles (cap 20/run).
2. Updates touched arcs: article_count, new phases, concise regenerated outcome
   (max 80 words, EN+DE) via the Kimi API.

Same throttling rules as llm_enrich.py: serial, max 50% of KIMI_RPM_LIMIT,
early stop on quota guard limit. Errors are logged per item to logs/llm_errors.jsonl,
failed writes are reverted individually, and run state is saved after every item.
--dry-run needs no API key.
"""

import argparse
import json
import os
import sys
import time

import httpx
import yaml

from llm_enrich import ROOT, atomic_write, call_kimi, frontmatter, write_state
from llm_errors import log_error

ENTITY_PROMPT = """Translate this Elite Dangerous entity biography into German.
Encyclopaedic, factual tone. German quotation marks „…“; proper names untranslated;
terminology: Supermacht, Sternenhafen, Flottenträger, Megaschiff, unabhängige Piloten,
Allianz/Imperium/Föderation, Pilotenföderation.
Return JSON: {{"bio_de": "..."}}

English biography:
{bio}"""

OUTCOME_PROMPT = """An Elite Dangerous story arc has new developments. Rewrite its outcome
as a concise summary of the CURRENT state (max 80 words, no chronological wall of text),
plus a full German translation. Encyclopaedic tone, German quotation marks „…“.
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
        try:
            head, _ = frontmatter(ROOT / item["path"])
            fm = yaml.safe_load(head) or {}
            for key in ("persons", "groups"):
                for name in fm.get(key) or []:
                    if not isinstance(name, str):
                        continue
                    entity = index.get(name)
                    if not entity or entity["type"] not in subdirs:
                        continue
                    path = ROOT / "Entities" / subdirs[entity["type"]] / f"{entity['id']}.md"
                    if not path.exists():
                        continue
                    efm = yaml.safe_load(frontmatter(path)[0]) or {}
                    if efm.get("bio_de"):
                        continue
                    bio = efm.get("bio")
                    if not bio or not isinstance(bio, str):
                        continue
                    todo.append((path, bio))
        except Exception as err:
            log_error("llm_followup", "entity_scan", str(err), path=item.get("path"), exc=err)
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
            ahead, _ = frontmatter(article)
            afm = yaml.safe_load(ahead) if ahead else None
        except Exception:
            continue
        if afm and afm.get("arc_id") == arc_id:
            count += 1
    fm["article_count"] = count
    clean_phases = [p for p in new_phases if isinstance(p, str)]
    for phase in clean_phases:
        if phase not in (fm.get("phases") or []):
            fm.setdefault("phases", []).append(phase)
    if not dry_run and clean_phases:
        prompt = OUTCOME_PROMPT.format(
            name=fm.get("name", arc_id), outcome=fm.get("outcome", ""),
            new_phases="\n".join(clean_phases),
        )
        fields, _ = call_kimi(client, prompt)
        outcome = fields.get("outcome")
        outcome_de = fields.get("outcome_de")
        if not isinstance(outcome, str) or not outcome.strip() or not isinstance(outcome_de, str) or not outcome_de.strip():
            raise ValueError(f"{arc_id}: missing outcome/outcome_de in LLM response")
        fm["outcome"] = outcome.strip()
        fm["outcome_de"] = outcome_de.strip()
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
    content = "---\n" + dumped + full[full.index("\n---", 3):]
    yaml.safe_load(content.split("---", 2)[1])
    try:
        atomic_write(path, content)
        yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
    except Exception:
        atomic_write(path, full)
        raise
    print(f"ARC {arc_id}: {count} articles, +{len(clean_phases)} phase(s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-entities", type=int, default=20)
    args = parser.parse_args()

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    if not os.path.exists(state_file):
        print("No run state - nothing to do")
        return
    processed = json.load(open(state_file, encoding="utf-8")).get("processed", [])
    if not processed:
        print("No processed articles in run state - nothing to do")
        return

    entities = entity_candidates(processed, args.max_entities)
    arcs = {}
    for item in processed:
        if item.get("arc_id"):
            try:
                head, _ = frontmatter(ROOT / item["path"])
                fm = yaml.safe_load(head)
                phase = f"{fm['title']} ({fm['date']})"
                arcs.setdefault(item["arc_id"], []).append(phase)
            except Exception as err:
                log_error("llm_followup", "arc_scan", str(err), path=item.get("path"), exc=err)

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

    def save_progress():
        write_state({"entities_done": done_e, "arcs_done": done_a, "tokens_followup": tokens_run})

    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        quota_stop = False
        for path, bio in entities:
            head, full = frontmatter(path)
            try:
                fields, usage = call_kimi(client, ENTITY_PROMPT.format(bio=bio))
                tokens_run += usage
                bio_de = fields.get("bio_de")
                if not isinstance(bio_de, str) or not bio_de.strip():
                    raise ValueError("missing bio_de in LLM response")
                fm = yaml.safe_load(head)
                fm["bio_de"] = bio_de.strip()
                dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
                atomic_write(path, "---\n" + dumped + full[full.index("\n---", 3):])
                yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
                done_e += 1
                print(f"OK {path.relative_to(ROOT)}")
            except StopIteration as stop:
                print(str(stop))
                save_progress()
                quota_stop = True
                break
            except Exception as err:
                try:
                    atomic_write(path, full)
                except Exception:
                    pass
                log_error("llm_followup", "entity_failed", str(err), path=str(path.relative_to(ROOT)), exc=err)
            finally:
                save_progress()
            time.sleep(delay)
        if not quota_stop:
            for arc_id, phases in arcs.items():
                try:
                    update_arc(arc_id, phases, client, dry_run=False)
                    done_a += 1
                except StopIteration as stop:
                    print(str(stop))
                    save_progress()
                    break
                except Exception as err:
                    log_error("llm_followup", "arc_failed", str(err), path=f"Entities/Arcs/{arc_id}.md", exc=err)
                finally:
                    save_progress()
                time.sleep(delay)
    print(f"Done: {done_e} entities, {done_a} arcs.")
    save_progress()


if __name__ == "__main__":
    main()
