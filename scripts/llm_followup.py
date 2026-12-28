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
from concurrent.futures import ThreadPoolExecutor, as_completed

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
    if cap <= 0:
        return []
    index = {e["name"]: e for e in json.load(open(ROOT / "website/public/data/entities-index.json"))}
    subdirs = {"person": "person", "faction": "faction", "technology": "technology",
               "location": "location", "system": "system", "station": "station",
               "body": "body", "region": "region"}
    todo = []
    for item in processed:
        try:
            head, _ = frontmatter(ROOT / item["path"])
            fm = yaml.safe_load(head) or {}
            names = []
            for key in ("persons", "groups"):
                for name in fm.get(key) or []:
                    if isinstance(name, str):
                        names.append(name)
            for ent in fm.get("entities") or []:
                if isinstance(ent, dict) and isinstance(ent.get("name"), str):
                    names.append(ent["name"])
            for name in names:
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
    result = result[:cap]
    # Fill remaining budget from all entities with an English bio and no bio_de
    if len(result) < cap:
        for path in sorted((ROOT / "Entities").glob("*/*.md")):
            if len(result) >= cap:
                break
            if "Arcs" in path.parts or path in seen:
                continue
            try:
                head, _ = frontmatter(path)
                if not head or "bio_de:" in head:
                    continue
                efm = yaml.safe_load(head) or {}
                bio = efm.get("bio")
                if efm.get("bio_de") or not isinstance(bio, str) or not bio.strip():
                    continue
                seen.add(path)
                result.append((path, bio.strip()))
            except Exception as err:
                log_error("llm_followup", "entity_fallback_scan", str(err), path=str(path), exc=err)
    return result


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


def _translate_entity(client, path, bio):
    rel = str(path.relative_to(ROOT))
    head, full = frontmatter(path)
    try:
        fields, usage = call_kimi(client, ENTITY_PROMPT.format(bio=bio))
        bio_de = fields.get("bio_de")
        if not isinstance(bio_de, str) or not bio_de.strip():
            raise ValueError("missing bio_de in LLM response")
        fm = yaml.safe_load(head)
        fm["bio_de"] = bio_de.strip()
        dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
        content = "---\n" + dumped + full[full.index("\n---", 3):]
        atomic_write(path, content)
        yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
        return {"ok": True, "usage": usage, "rel": rel}
    except StopIteration:
        raise
    except Exception as err:
        try:
            atomic_write(path, full)
        except Exception:
            pass
        log_error("llm_followup", "entity_failed", str(err), path=rel, exc=err)
        return {"ok": False, "usage": 0, "rel": rel, "error": str(err)[:300]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-entities", type=int, default=20)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "4")))
    args = parser.parse_args()

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    processed = []
    if os.path.exists(state_file):
        processed = json.load(open(state_file, encoding="utf-8")).get("processed", [])
    if not processed:
        print("No processed articles in run state - running entity backlog fallback")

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

    print(f"Entities to translate: {len(entities)} (cap {args.max_entities}) | arcs to update: {list(arcs)}")
    for path, _ in entities[:20]:
        print(f"  {path.relative_to(ROOT)}")
    if args.dry_run:
        return
    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    done_e, done_a = 0, 0
    failed_e = 0
    tokens_run = 0

    def save_progress():
        write_state({"entities_done": done_e, "entities_failed": failed_e,
                     "arcs_done": done_a, "tokens_followup": tokens_run})

    def record_ent(res):
        nonlocal done_e, failed_e, tokens_run
        tokens_run += res.get("usage", 0)
        if res["ok"]:
            done_e += 1
            print(f"OK {res['rel']}")
        else:
            failed_e += 1
        save_progress()

    workers = max(1, args.workers)
    quota_stop = False
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        if entities:
            print(f"Translating entities with {workers} parallel workers")
            executor = ThreadPoolExecutor(max_workers=workers)
            futures = [executor.submit(_translate_entity, client, path, bio) for path, bio in entities]
            handled = set()
            try:
                for fut in as_completed(futures):
                    try:
                        record_ent(fut.result())
                    except StopIteration as stop:
                        print(str(stop))
                        quota_stop = True
                        for pending in futures:
                            pending.cancel()
                        break
                    finally:
                        handled.add(fut)
            finally:
                executor.shutdown(wait=True, cancel_futures=True)
                for fut in futures:
                    if fut in handled or not fut.done() or fut.cancelled():
                        continue
                    try:
                        res = fut.result()
                    except Exception:
                        continue
                    record_ent(res)
                save_progress()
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
