#!/usr/bin/env python3
"""Translate rich markdown ## Biography sections into full German bio_de fields.

Targets entities whose ## Biography markdown body is substantially longer than
the short YAML bio field (so German pages showing bio_de get the full text rather
than a short summary). Idempotent/resumable: skips files whose existing bio_de
already reaches --done-ratio (default 0.75) of the English body length.

Uses bundled LLM calls (default 3 biographies per call) with a strict quality
gate per item (length ratio, no leaked self-corrections / YAML fragments / JSON
wrappers, proper sentence endings). Failed batch items are retried individually
with up to 3 quality-checked attempts. Writes each item atomically and verifies
frontmatter YAML immediately.

Usage (needs KIMI_API_KEY):
    KIMI_RPM_LIMIT=120 python3 scripts/translate_full_bios.py --batch-size 3 --workers 8
"""

import argparse
import json
import os
import pathlib
import re
import sys

import yaml

from llm_enrich import ROOT, atomic_write, call_kimi
from llm_followup import check_bio_quality, run_parallel
from llm_errors import log_error

BIO_SECTION_RE = re.compile(r"^## Biography\s*\n+(.+)", re.DOTALL | re.MULTILINE)

FULL_BATCH_PROMPT = """Translate these {n} complete Elite Dangerous entity biographies into German.
Encyclopaedic, factual tone. German quotation marks „…“; proper names untranslated;
terminology: Supermacht, Sternenhafen, Flottenträger, Megaschiff, unabhängige Piloten,
Allianz/Imperium/Föderation, Pilotenföderation.
Preserve paragraph breaks (blank lines) and any Markdown link syntax such as [[Entity Name]] unchanged.
Translate EVERY sentence in full — do not summarize, omit or shorten.
Return ONE JSON object mapping each numbered key to its full German translation string.
Required keys: {keys} (all of them, non-empty strings). Example format: {{"1": "deutscher Text ...", "2": "..."}}

Input JSON (key -> complete English biography):
{payload}"""

FULL_SINGLE_PROMPT = """Translate this complete Elite Dangerous entity biography into German.
Encyclopaedic, factual tone. German quotation marks „…“; proper names untranslated;
terminology: Supermacht, Sternenhafen, Flottenträger, Megaschiff, unabhängige Piloten,
Allianz/Imperium/Föderation, Pilotenföderation.
Preserve paragraph breaks and [[Entity Name]] links unchanged. Translate EVERY sentence in full — do not summarize or shorten.
Return JSON: {{"bio_de": "..."}}

English biography:
{bio}"""


def extract_bio_body(full_text: str) -> str:
    if not full_text.startswith("---"):
        return ""
    parts = full_text.split("---", 2)
    if len(parts) < 3:
        return ""
    m = BIO_SECTION_RE.search(parts[2])
    if not m:
        return ""
    txt = m.group(1).strip()
    if not txt or txt.startswith("*[To be enriched]*"):
        return ""
    return txt


def write_full_bio_de(path: pathlib.Path, text: str):
    raw = path.read_text(encoding="utf-8")
    head_end = raw.index("\n---", 3)
    head = raw[3:head_end]
    rest = raw[head_end:]
    fm = yaml.safe_load(head) or {}
    fm["bio_de"] = text.strip()
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100).rstrip("\n")
    new_content = "---\n" + dumped + rest
    parsed = yaml.safe_load(new_content.split("---", 2)[1])
    if not isinstance(parsed, dict) or not parsed.get("bio_de"):
        raise ValueError(f"{path}: frontmatter serialization invalid")
    try:
        atomic_write(path, new_content)
        back = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
        if not isinstance(back, dict) or back.get("bio_de") != text.strip():
            raise ValueError("verify read-back mismatch")
    except Exception:
        atomic_write(path, raw)
        raise


def find_full_candidates(done_ratio=0.75, min_over_bio=1.5):
    result = []
    for path in sorted((ROOT / "Entities").glob("*/*.md")):
        if "Arcs" in path.parts:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            body_en = extract_bio_body(raw)
            if not body_en:
                continue
            fm = yaml.safe_load(raw.split("---", 2)[1]) or {}
            bio_en = fm.get("bio") or ""
            if len(body_en) <= min_over_bio * max(1, len(bio_en)):
                continue
            existing_de = fm.get("bio_de") or ""
            if existing_de and len(existing_de) >= done_ratio * len(body_en):
                continue
            result.append((path, body_en))
        except Exception as err:
            log_error("llm_followup", "full_bio_scan", str(err), path=str(path), exc=err)
    return result


def _translate_body_batch(client, batch):
    payload = {str(i): txt for i, (_, txt) in enumerate(batch, 1)}
    try:
        fields, usage = call_kimi(
            client,
            FULL_BATCH_PROMPT.format(
                n=len(batch), keys=", ".join(payload.keys()),
                payload=json.dumps(payload, ensure_ascii=False),
            ),
        )
    except StopIteration:
        raise
    except Exception:
        return [{"ok": False, "retry": True, "path": str(p), "src": t, "usage": 0} for p, t in batch]

    results = []
    for i, (path, src) in enumerate(batch, 1):
        val = fields.get(str(i))
        q_err = check_bio_quality(src, val)
        if q_err is None:
            try:
                write_full_bio_de(pathlib.Path(path), val)
                results.append({"ok": True, "usage": usage if i == 1 else 0, "path": str(path)})
                continue
            except Exception as write_err:
                q_err = f"write failed: {write_err}"
        results.append({
            "ok": False, "retry": True, "path": str(path), "src": src,
            "reason": q_err or "batch body item failed", "usage": usage if i == 1 else 0,
        })
    return results


def _translate_body_single(client, path_str, src):
    path = pathlib.Path(path_str)
    total_usage = 0
    last_err = None
    for _ in range(3):
        try:
            extra = ""
            if last_err is not None:
                extra = (f"\n\nIMPORTANT: Previous attempt failed quality check ({last_err}). "
                         "Translate the ENTIRE biography completely into German and return only {\"bio_de\": \"...\"}.")
            fields, usage = call_kimi(client, FULL_SINGLE_PROMPT.format(bio=src) + extra)
            total_usage += usage
            val = fields.get("bio_de")
            q_err = check_bio_quality(src, val)
            if q_err:
                last_err = ValueError(q_err)
                continue
            write_full_bio_de(path, val)
            return [{"ok": True, "usage": total_usage, "path": path_str}]
        except StopIteration:
            raise
        except Exception as err:
            last_err = err
    log_error("llm_followup", "full_bio_failed", str(last_err), path=path_str)
    return [{"ok": False, "usage": total_usage, "path": path_str, "error": str(last_err)[:300]}]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-items", type=int, default=0, help="Max candidates this run (0 = all)")
    parser.add_argument("--done-ratio", type=float, default=0.75)
    parser.add_argument("--batch-size", type=int, default=3)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "8")))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    candidates = find_full_candidates(done_ratio=args.done_ratio)
    total_open = len(candidates)
    if args.max_items > 0:
        candidates = candidates[:args.max_items]
    bs = max(1, args.batch_size)
    batches = [candidates[i:i + bs] for i in range(0, len(candidates), bs)]
    print(f"Full-body bio candidates open: {total_open}; selected this run: {len(candidates)} "
          f"in {len(batches)} batches of <= {bs} (workers={args.workers})")
    if args.dry_run or not candidates:
        return
    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    import httpx
    workers = max(1, args.workers)
    done_paths = set()
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        batch_results, stopped = run_parallel(
            [(client, b) for b in batches], _translate_body_batch, workers,
        )
        retry_map = {}
        for r in batch_results:
            if r.get("ok"):
                done_paths.add(r["path"])
            elif r.get("retry"):
                retry_map[r["path"]] = r["src"]
        retry_items = [(client, p, s) for p, s in retry_map.items()]
        print(f"Batch phase complete: {len(done_paths)} full bios done, {len(retry_items)} items for single retry")

        failed = []
        if retry_items and not stopped:
            single_results, _ = run_parallel(retry_items, _translate_body_single, workers)
            for r in single_results:
                if r.get("ok"):
                    done_paths.add(r["path"])
                else:
                    failed.append(r)
        if not stopped:
            candidates_now = find_full_candidates(done_ratio=args.done_ratio)
            remaining = len(candidates_now)
        else:
            remaining = -1
    print(f"Full-body translation summary: done_this_run={len(done_paths)}, failed_after_retries={len(failed)}, "
          f"remaining_open_total={remaining}")


if __name__ == "__main__":
    main()
