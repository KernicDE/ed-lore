#!/usr/bin/env python3
"""Retrospectively link older unassigned articles to newly created story arcs.

Reads run state (RUN_STATE_FILE) and finds arc slugs in state["new_arcs"] (created
by llm_enrich.py in this run) or explicit --target-arc / ARC_BACKFILL_FORCE=1.
Candidates are older/newest Archive articles with NO arc_id and an existing summary
(capped by --max-candidates, newest first). The LLM is asked per batch which keys
unambiguously belong to the target storyline (including prequels/build-up).

Only server-side mapped candidate paths are touched, only files whose arc_id is
still empty at write time are updated, and every write is atomic and verified.
With --dry-run only suggestions are printed; no files or state are modified.

Usage:
    KIMI_API_KEY=... python3 scripts/llm_arc_backfill.py
    python3 scripts/llm_arc_backfill.py --target-arc my-arc --dry-run
"""

import argparse
import json
import os
import pathlib

import httpx
import yaml

from llm_enrich import ROOT, SLUG_RE, atomic_write, call_kimi, frontmatter, write_state
from llm_errors import log_error
from llm_followup import run_parallel

BACKFILL_PROMPT = """You are matching GalNet news articles to ONE specific story arc in an Elite Dangerous lore archive.

Target story arc:
- Name: {name}
- Description: {description}
- Summary: {summary}
- Current outcome: {outcome}

Below is a JSON object mapping keys to candidate articles (date, title, summary). Each candidate currently has no story arc assigned.
Return JSON: {{"match": ["1", "5"]}} containing ONLY keys of articles that unambiguously belong to this exact storyline, including direct prequels, background or origin events about the same people/factions and conflict.
Rules:
- Be conservative: when in doubt or if an article merely shares a broad faction/setting, do NOT include it.
- Do NOT include articles that belong to unrelated political disputes or separate conflicts.
- Return {{"match": []}} if none fit. Return JSON only.

Candidate articles:
{payload}"""


def _extract_target_arcs(args):
    if args.target_arc:
        if not SLUG_RE.match(args.target_arc) or not (ROOT / "Entities" / "Arcs" / f"{args.target_arc}.md").exists():
            raise ValueError(f"--target-arc {args.target_arc} is not a valid existing arc slug")
        return [args.target_arc]

    state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
    state = {}
    if os.path.exists(state_file):
        state = json.load(open(state_file, encoding="utf-8"))
    arcs_dir = ROOT / "Entities" / "Arcs"
    new_arcs = sorted({a for a in (state.get("new_arcs") or [])
                       if isinstance(a, str) and SLUG_RE.match(a) and (arcs_dir / f"{a}.md").exists()})
    if new_arcs:
        return new_arcs
    if os.environ.get("ARC_BACKFILL_FORCE") == "1":
        files = sorted(arcs_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]
        return [p.stem for p in files]
    return []


def _collect_unassigned_candidates(max_candidates):
    candidates = []
    for path in (ROOT / "Archive").rglob("*.md"):
        try:
            head, _ = frontmatter(path)
            if not head:
                continue
            fm = yaml.safe_load(head)
            if not isinstance(fm, dict) or not fm.get("uuid") or fm.get("arc_id"):
                continue
            summary = fm.get("summary")
            if not isinstance(summary, str) or not summary.strip():
                continue
            title = str(fm.get("title") or path.stem)
            candidates.append((str(fm.get("date", "")), path, title, summary.strip()))
        except Exception as err:
            log_error("llm_enrich", "arc_backfill_scan", str(err), path=str(path), exc=err)
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[:max(0, max_candidates)]


def match_batch_worker(client, arc_id, arc_info, items):
    """items: list of (date_str, path, title, summary). Returns list of {"path": str, "arc_id": str}."""
    payload = {}
    key_paths = {}
    for i, (d, path, title, summary) in enumerate(items, 1):
        key = str(i)
        payload[key] = {"date": d, "title": title, "summary": summary}
        key_paths[key] = path
    prompt = BACKFILL_PROMPT.format(
        name=arc_info.get("name", arc_id),
        description=str(arc_info.get("description") or arc_info.get("summary") or "")[:1500],
        summary=str(arc_info.get("summary") or "")[:1200],
        outcome=str(arc_info.get("outcome") or "")[:1200],
        payload=json.dumps(payload, ensure_ascii=False),
    )
    try:
        fields, _ = call_kimi(client, prompt)
    except StopIteration:
        raise
    except Exception as err:
        log_error("llm_enrich", "arc_backfill_api", str(err), detail=f"arc={arc_id}", exc=err)
        return []
    matches = fields.get("match") if isinstance(fields, dict) else []
    if not isinstance(matches, list):
        return []
    seen = set()
    out = []
    for key in matches:
        if isinstance(key, str) and key in key_paths:
            p_str = str(key_paths[key])
            if p_str not in seen:
                seen.add(p_str)
                out.append({"path": p_str, "arc_id": arc_id})
    return out


def link_articles_to_arc(path_str, arc_id):
    path = pathlib.Path(path_str)
    head, full = frontmatter(path)
    if not head:
        raise ValueError(f"{path}: missing frontmatter")
    fm = yaml.safe_load(head) or {}
    if fm.get("arc_id"):
        return False
    fm["arc_id"] = arc_id
    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100).rstrip("\n")
    content = "---\n" + dumped + full[full.index("\n---", 3):]
    parsed = yaml.safe_load(content.split("---", 2)[1])
    if not isinstance(parsed, dict) or parsed.get("arc_id") != arc_id:
        raise ValueError(f"{path}: serialized frontmatter invalid")
    try:
        atomic_write(path, content)
        back = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        if back.get("arc_id") != arc_id:
            raise ValueError("read-back arc_id mismatch")
    except Exception:
        atomic_write(path, full)
        raise
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-candidates", type=int, default=120)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "4")))
    parser.add_argument("--target-arc", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    target_arcs = _extract_target_arcs(args)
    if not target_arcs:
        print("No new arcs in run state - skipping arc backfill.")
        return
    candidates = _collect_unassigned_candidates(args.max_candidates)
    print(f"Arc backfill targets: {target_arcs} | unassigned candidates with summary: {len(candidates)} "
          f"(cap {args.max_candidates}, batch {args.batch_size}, workers {args.workers})")
    if not candidates:
        print("No unassigned older articles with summary - nothing to backfill.")
        if not args.dry_run:
            write_state({"backfill_arcs": {}})
        return
    if args.dry_run:
        # Offline dry-run without API: just report candidate pool size per arc; with KIMI_API_KEY run LLM dry-run below.
        if not os.environ.get("KIMI_API_KEY"):
            for arc_id in target_arcs:
                print(f"DRY RUN (no API key) arc={arc_id}: would score {len(candidates)} candidates.")
            return

    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    bs = max(1, args.batch_size)
    batch_size_workers = max(1, args.workers)
    proposed = {arc_id: [] for arc_id in target_arcs}
    quota_stopped = False

    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        for arc_id in target_arcs:
            arc_path = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
            head, _ = frontmatter(arc_path)
            arc_info = yaml.safe_load(head) or {}
            arc_candidates = candidates
            batches = [arc_candidates[i:i + bs] for i in range(0, len(arc_candidates), bs)]
            results, stopped = run_parallel(
                [(client, arc_id, arc_info, b) for b in batches], match_batch_worker, batch_size_workers,
            )
            quota_stopped = quota_stopped or stopped
            seen = set()
            for r in results:
                p_str = r["path"]
                if p_str not in seen:
                    seen.add(p_str)
                    proposed[arc_id].append(p_str)

    if args.dry_run:
        for arc_id, paths in proposed.items():
            print(f"DRY RUN arc={arc_id}: {len(paths)} suggested article(s):")
            for p in paths:
                print(f"  {pathlib.Path(p).relative_to(ROOT)}")
        return

    summary_counts = {}
    for arc_id, paths in proposed.items():
        linked = 0
        for p_str in paths:
            try:
                if link_articles_to_arc(p_str, arc_id):
                    linked += 1
            except Exception as err:
                log_error("llm_enrich", "arc_backfill_failed", str(err), path=p_str, exc=err)
        summary_counts[arc_id] = linked
        print(f"ARC BACKFILL {arc_id}: {linked} older article(s) linked (suggested {len(paths)}).")

    if summary_counts:
        write_state({"backfill_arcs": summary_counts})
    if quota_stopped:
        print("Arc backfill stopped early by quota guard; completed links are saved.")


if __name__ == "__main__":
    main()
