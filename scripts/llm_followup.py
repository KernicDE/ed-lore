#!/usr/bin/env python3
"""Follow-up automation after llm_enrich.py: entity bio_de + arc maintenance.

Reads the run state written by llm_enrich.py (RUN_STATE_FILE), then:
1. Translates bio_de for entities linked to the processed articles first, then
   fills the remaining budget from all entities with bio but without bio_de.
   Entities are bundled (KIMI_ENTITY_BATCH, default 8 per LLM call) and processed
   in parallel (KIMI_WORKERS, default 8 here when set via env). Items missing or
   invalid inside a batch are retried individually once; only final failures are
   logged as entity_failed. Run state is saved after each phase.
2. Updates touched arcs: article_count, new phases, concise regenerated outcome
   (max 80 words, EN+DE) via the Kimi API.

Global request pacing (max 50% of KIMI_RPM_LIMIT across all workers) and the
dynamic QuotaGuard in call_kimi apply unchanged. --dry-run needs no API key.
"""

import argparse
import json
import os
import pathlib
import re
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

ENTITY_BATCH_PROMPT = """Translate these {n} Elite Dangerous entity biographies into German.
Encyclopaedic, factual tone. German quotation marks „…“; proper names untranslated;
terminology: Supermacht, Sternenhafen, Flottenträger, Megaschiff, unabhängige Piloten,
Allianz/Imperium/Föderation, Pilotenföderation.
Return ONE JSON object mapping each input key to its complete German translation string.
Required keys: {keys} (all of them, non-empty strings). Example format: {{"1": "deutsche Biografie ...", "2": "..."}}

Input JSON (key -> English biography):
{payload}"""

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
    seen, result = set(), []
    for path, bio in todo:
        if path not in seen:
            seen.add(path)
            result.append((path, bio))
    result = result[:cap]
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


def update_arc(arc_id, new_phases, client, dry_run, force_outcome=False):
    path = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
    head, full = frontmatter(path)
    fm = yaml.safe_load(head)
    all_items = []
    for article in (ROOT / "Archive").rglob("*.md"):
        try:
            ahead, _ = frontmatter(article)
            afm = yaml.safe_load(ahead) if ahead else None
        except Exception:
            continue
        if afm and afm.get("arc_id") == arc_id:
            all_items.append((str(afm.get("date", "")), str(afm.get("title", ""))))
    all_items.sort(key=lambda x: (x[0], x[1]))
    ordered_phases = []
    for d, t in all_items:
        phase = f"{t} ({d})"
        if phase not in ordered_phases:
            ordered_phases.append(phase)
    fm["article_count"] = len(all_items)
    fm["phases"] = ordered_phases
    clean_phases = [p for p in new_phases if isinstance(p, str)]
    if not dry_run and (clean_phases or force_outcome):
        if force_outcome:
            phases_text = ("Complete chronological development of this storyline (including retrospectively "
                           "linked background/prequel articles):\n" + "\n".join(ordered_phases))
        else:
            phases_text = "\n".join(clean_phases)
        prompt = OUTCOME_PROMPT.format(
            name=fm.get("name", arc_id), outcome=fm.get("outcome", ""),
            new_phases=phases_text,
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
    print(f"ARC {arc_id}: {len(all_items)} articles, {len(ordered_phases)} phase(s)")


SELF_TALK_RE = re.compile(r"\?\s*(Nein|No)\s*[:.]", re.I)
WRAPPER_RE = re.compile(r"```|\"bio_de\"\s*:")


def check_bio_quality(src_en: str, de_text) -> str | None:
    """Return None if plausible complete German text, else a reason string."""
    if not isinstance(de_text, str) or not de_text.strip():
        return "empty or non-string bio_de"
    txt = de_text.strip()
    if len(txt) < 40:
        return f"too short ({len(txt)} chars)"
    src = (src_en or "").strip()
    if src:
        ratio = len(txt) / max(1, len(src))
        if ratio < 0.65:
            return f"length ratio suspiciously low ({ratio:.2f})"
        if ratio > 2.2:
            return f"length ratio suspiciously high ({ratio:.2f})"
    if SELF_TALK_RE.search(txt):
        return "contains leaked self-correction text"
    if WRAPPER_RE.search(txt):
        return "contains JSON or markdown fence wrapper"
    if re.search(r"\n[a-z_]{2,20}:\s*\S", txt):
        return "contains embedded YAML field line"
    if "?" in txt and "?" not in src:
        return "unexpected question mark not present in source"
    src_trunc = src.endswith("...") or src.endswith("…")
    if src and not src_trunc and not txt.endswith((".", "!", "”", "»", "…", '"', "“", ")")):
        return "missing sentence-final punctuation (possible truncation)"
    return None


def _write_entity_bio_de(path, bio_de):
    head, full = frontmatter(path)
    try:
        fm = yaml.safe_load(head)
        fm["bio_de"] = bio_de.strip()
        dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
        content = "---\n" + dumped + full[full.index("\n---", 3):]
        yaml.safe_load(content.split("---", 2)[1])
        atomic_write(path, content)
        yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
    except Exception:
        atomic_write(path, full)
        raise


def _translate_entity_batch(client, batch):
    """Translate a batch of (path, bio); returns list of per-item result dicts."""
    payload = {str(i): bio for i, (_, bio) in enumerate(batch, 1)}
    try:
        fields, usage = call_kimi(
            client,
            ENTITY_BATCH_PROMPT.format(
                n=len(batch), keys=", ".join(payload.keys()),
                payload=json.dumps(payload, ensure_ascii=False),
            ),
        )
    except StopIteration:
        raise
    except Exception as err:
        return [{
            "ok": False, "retry": True, "path": str(path), "bio": bio, "usage": 0,
        } for path, bio in batch]
    results = []
    for i, (path, bio) in enumerate(batch, 1):
        val = fields.get(str(i))
        q_err = check_bio_quality(bio, val)
        if q_err is None:
            try:
                _write_entity_bio_de(path, val)
                results.append({"ok": True, "usage": usage if i == 1 else 0, "path": str(path)})
                continue
            except Exception as write_err:
                q_err = f"write failed: {write_err}"
        results.append({
            "ok": False, "retry": True, "path": str(path), "bio": bio,
            "reason": q_err or "batch item failed",
            "usage": usage if i == 1 else 0,
        })
    return results


def _translate_entity_single(client, path, bio):
    rel = str(path.relative_to(ROOT))
    total_usage = 0
    last_err = None
    for _ in range(3):
        try:
            extra = ""
            if last_err is not None:
                extra = (f"\n\nIMPORTANT: Previous attempt failed quality check ({last_err}). "
                         "Translate the ENTIRE source text completely into German and return only {\"bio_de\": \"...\"}.")
            fields, usage = call_kimi(client, ENTITY_PROMPT.format(bio=bio) + extra)
            total_usage += usage
            bio_de = fields.get("bio_de")
            q_err = check_bio_quality(bio, bio_de)
            if q_err:
                last_err = ValueError(q_err)
                continue
            _write_entity_bio_de(path, bio_de)
            return [{"ok": True, "usage": total_usage, "path": str(path)}]
        except StopIteration:
            raise
        except Exception as err:
            last_err = err
    log_error("llm_followup", "entity_failed", str(last_err), path=rel)
    return [{"ok": False, "usage": total_usage, "path": str(path), "error": str(last_err)[:300]}]


def run_parallel(items, worker_fn, workers):
    """Run worker_fn(*args) for args in items in parallel; returns (results_list, stopped)."""
    results = []
    stopped = False
    executor = ThreadPoolExecutor(max_workers=workers)
    futures = [executor.submit(worker_fn, *args) for args in items]
    seen = set()
    try:
        for fut in as_completed(futures):
            seen.add(fut)
            try:
                results.extend(fut.result())
            except StopIteration:
                stopped = True
                for pending in futures:
                    pending.cancel()
                break
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
        for fut in futures:
            if fut in seen or not fut.done() or fut.cancelled():
                continue
            try:
                results.extend(fut.result())
            except Exception:
                continue
    return results, stopped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-entities", type=int, default=20)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "8")))
    parser.add_argument("--batch-size", type=int, default=int(os.environ.get("KIMI_ENTITY_BATCH", "8")))
    args = parser.parse_args()

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    state = json.load(open(state_file, encoding="utf-8")) if os.path.exists(state_file) else {}
    processed = state.get("processed", [])
    backfill_arcs = state.get("backfill_arcs") or {}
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
    for bf_arc, bf_count in backfill_arcs.items():
        if bf_count and bf_arc not in arcs:
            arcs[bf_arc] = []

    batch_size = max(1, args.batch_size)
    batches = [entities[i:i + batch_size] for i in range(0, len(entities), batch_size)]
    print(f"Entities to translate: {len(entities)} in {len(batches)} batches of <= {batch_size} "
          f"| workers={args.workers} | arcs to update: {list(arcs)}")
    if args.dry_run:
        return
    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    done_paths = set()
    failed_items = []
    done_a = 0
    tokens_run = 0

    def save_progress():
        write_state({"entities_done": len(done_paths), "entities_failed": len(failed_items),
                     "failed_entities": failed_items, "arcs_done": done_a, "tokens_followup": tokens_run})

    quota_stop = False
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        if batches:
            print(f"Translating entity batches ({batch_size}/call) with {args.workers} parallel workers")
            batch_results, stopped = run_parallel(
                [(client, b) for b in batches], _translate_entity_batch, max(1, args.workers),
            )
            quota_stop = quota_stop or stopped
            retry_map = {}
            for r in batch_results:
                tokens_run += r.get("usage", 0)
                if r.get("ok"):
                    done_paths.add(r["path"])
                elif r.get("retry"):
                    if r["path"] not in retry_map:
                        retry_map[r["path"]] = (r["path"], r["bio"])
            retry_items = list(retry_map.values())
            save_progress()
            print(f"Batch phase: {len(done_paths)} entities done, {len(retry_items)} items need single retry")
            for r in [x for x in batch_results if x.get("retry")][:50]:
                log_error("llm_followup", "entity_batch_item_retry", r.get("reason", "batch retry"),
                          path=r.get("path"))

            if retry_items and not quota_stop:
                single_args = [(client, pathlib.Path(p), bio) for p, bio in retry_items]
                single_results, stopped2 = run_parallel(single_args, _translate_entity_single, max(1, args.workers))
                quota_stop = quota_stop or stopped2
                for r in single_results:
                    tokens_run += r.get("usage", 0)
                    if r.get("ok"):
                        done_paths.add(r["path"])
                    else:
                        failed_items.append({"path": r["path"], "error": r.get("error", "")[:300]})
                save_progress()

        if not quota_stop:
            for arc_id, phases in arcs.items():
                try:
                    force = bool(backfill_arcs.get(arc_id))
                    update_arc(arc_id, phases, client, dry_run=False, force_outcome=force)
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
    print(f"Done: {len(done_paths)} entities ({len(failed_items)} failed after retry), {done_a} arcs.")
    save_progress()


if __name__ == "__main__":
    main()
