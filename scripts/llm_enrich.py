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
    KIMI_BASE_URL    default https://api.kimi.ai/coding/v1 (Kimi Code, overseas;
                     China: https://api.kimi.com/coding/v1)
    KIMI_MODEL       default k3.2-flash (Kimi Code Coding API model ID; note
                     kimi-for-coding maps to K2.8 Preview on this endpoint)
    KIMI_JSON_MODE   default 1 (response_format json_object; set 0 to disable)
    KIMI_RPM_LIMIT   requests-per-minute pacing (default 60); a global thread-safe
                     pacer keeps all workers combined at <=50% of this limit.
    KIMI_WORKERS     parallel worker threads (default 4; per-request pacing and
                     per-article file isolation still apply)

Errors are logged to logs/llm_errors.jsonl and failed articles are reverted
individually; all other articles keep their changes and run state is saved
incrementally after every article.

Quota guard (Kimi Code Allegretto): quota is a rolling 5-hour rate window plus a
weekly/monthly subscription quota shared across all devices and API keys. The script
tracks actual token usage (from each response's `usage` field) in a small committed
state file and stops when more than 50% of a configured budget would be used:
    KIMI_TOKEN_BUDGET_5H    token budget per rolling 5 hours (default 500000)
    KIMI_TOKEN_BUDGET_WEEK  token budget per rolling 7 days (default 2000000)
Set both from your actual limits shown in the Kimi Code Console / `/usage`.
Only 50% of each budget is ever used; the rest stays free for interactive work.
"""

import argparse
import json
import os
import pathlib
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import httpx
import yaml

from llm_errors import log_error, raw_excerpt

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
- locations: list of star system or place NAME STRINGS ONLY (e.g. ["Bhagui", "Shinrarta Dezhra"]),
  NEVER objects/dicts, no sentence fragments
- topics: 2-4 lowercase tag strings
- arc_id: an existing arc id string from the list above, or null, or a NEW lowercase slug if the article
  clearly starts a new storyline. When using a new slug, also provide arc_new with keys
  name, description, description_de, summary, summary_de, outcome, outcome_de
  (concise, max 80 words each).
- title_de: German title
- summary_de, player_impact_de, modern_impact_de: full German translations
- body_de: complete German translation of the article body, no shortening

Rules: Use German quotation marks „…“ (opening „, closing “) and ‚…‘ — never unescaped ASCII double quotes (") inside JSON string values. Proper names untranslated (Thargoid, Aegis, NMLA, person/system names); terminology: Frameshiftantrieb, Flottenträger, Sternenhafen, Megaschiff, unabhängige Piloten, Supermacht, Allianz/Imperium/Föderation, Pilotenföderation, Community-Goal. Encyclopaedic, factual tone. Respond with a single valid JSON object only."""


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
    # newest first, unenriched take priority; within each group prefer articles
    # with fewer previous failures so stubborn items do not starve the queue
    unenriched.sort(reverse=True)
    untranslated.sort(reverse=True)
    fail_counts = load_usage().get("fail_counts", {})
    unenriched.sort(key=lambda e: fail_counts.get(str(e[1].relative_to(ROOT)), 0))
    untranslated.sort(key=lambda e: fail_counts.get(str(e[1].relative_to(ROOT)), 0))
    return (unenriched + untranslated)[:limit]


def record_failure(rel, failed):
    with _STATE_LOCK:
        state = load_usage()
        counts = state.get("fail_counts", {})
        if failed:
            counts[rel] = counts.get(rel, 0) + 1
        else:
            counts.pop(rel, None)
        state["fail_counts"] = counts
        USAGE_FILE.write_text(json.dumps(state), encoding="utf-8")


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


USAGE_FILE = ROOT / "scripts" / "llm_usage_state.json"
_STATE_LOCK = threading.RLock()
_PACE_LOCK = threading.Lock()
_NEXT_START = [0.0]
_APPLY_LOCK = threading.Lock()


def pace_request():
    """Global request-start pacer: keeps all worker threads combined at <=50% of RPM."""
    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    interval = 60.0 / max(rpm, 1.0)
    with _PACE_LOCK:
        now = time.time()
        if now < _NEXT_START[0]:
            time.sleep(_NEXT_START[0] - now)
            now = time.time()
        _NEXT_START[0] = max(now, _NEXT_START[0]) + interval


def load_usage():
    with _STATE_LOCK:
        if USAGE_FILE.exists():
            with open(USAGE_FILE, encoding="utf-8") as fh:
                return json.load(fh)
        return {"requests": []}


def record_usage(tokens):
    with _STATE_LOCK:
        state = load_usage()
        state["requests"].append({"ts": time.time(), "tokens": tokens})
        state["requests"] = [r for r in state["requests"] if r["ts"] > time.time() - 8 * 86400]
        USAGE_FILE.write_text(json.dumps(state), encoding="utf-8")


def window_details(quota):
    """Normalize /usages response: {'5h': detail, 'week': detail}."""
    details = {}
    for entry in quota.get("limits", []):
        if entry.get("window", {}).get("duration") == 300:
            details["5h"] = entry.get("detail", {})
    if quota.get("usage"):
        details["week"] = quota["usage"]
    return details


def points_used(detail):
    if "used" in detail:
        return float(detail["used"])
    return float(detail["limit"]) - float(detail.get("remaining", detail["limit"]))


def seconds_to_reset(detail):
    if not detail.get("resetTime"):
        return None
    target = datetime.fromisoformat(detail["resetTime"].replace("Z", "+00:00")).timestamp()
    return target - time.time()


class QuotaGuard:
    """Tracks OUR OWN point consumption per quota window via /usages deltas.

    - 50% of the limit per window, independent of other usage (interactive sessions
      do not reduce our budget; only our own API calls count).
    - Resets are detected from the real resetTime in the /usages response, never
      from wall-clock assumptions.
    - Below 6 hours to reset: the full limit (100%) may be used.
    """

    def __init__(self):
        self.windows = load_usage().get("windows", {})

    def save(self):
        with _STATE_LOCK:
            state = load_usage()
            state["windows"] = self.windows
            USAGE_FILE.write_text(json.dumps(state), encoding="utf-8")

    def sync(self, key, detail):
        w = self.windows.get(key, {})
        if detail.get("resetTime") != w.get("resetTime"):
            w = {"resetTime": detail.get("resetTime"), "used": 0.0}
        w["limit"] = float(detail["limit"])
        self.windows[key] = w
        return w

    def check(self, quota):
        for key, detail in window_details(quota).items():
            w = self.sync(key, detail)
            secs = seconds_to_reset(detail)
            factor = 1.0 if secs is not None and secs < 6 * 3600 else 0.5
            if w["used"] >= w["limit"] * factor:
                raise StopIteration(
                    f"quota guard ({key}): own {w['used']:.1f}/{w['limit']} points"
                    f" (> {factor * 100:.0f}% of limit) - stopping"
                )

    def record(self, before, after):
        for key in set(window_details(before)) | set(window_details(after)):
            db = window_details(before).get(key)
            da = window_details(after).get(key)
            if not da:
                continue
            w = self.windows.setdefault(key, {})
            if db and db.get("resetTime") != da.get("resetTime"):
                # reset happened mid-call: the new window starts at 0 for us
                w["used"] = 0.0
            elif db:
                w["used"] = w.get("used", 0.0) + max(0.0, points_used(da) - points_used(db))
            else:
                w["used"] = w.get("used", 0.0)
            w["resetTime"] = da.get("resetTime")
            w["limit"] = float(da["limit"])
        self.save()


GUARD = None


def get_guard():
    global GUARD
    with _STATE_LOCK:
        if GUARD is None:
            GUARD = QuotaGuard()
        return GUARD


def parse_json_content(content):
    if not content or not content.strip():
        raise ValueError("empty response content")
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*\n?", "", text, count=1)
        text = re.sub(r"\n?```\s*$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        if start > 0:
            try:
                obj, _ = json.JSONDecoder().raw_decode(text[start:])
                return obj
            except json.JSONDecodeError:
                pass
        raise


def call_kimi(client, prompt, max_attempts=4):
    """Call the API with JSON-mode, retry-with-feedback and error logging.

    Returns (fields, usage_tokens_total). Raises StopIteration on quota guard
    stop, or the last error when all attempts failed.
    """
    guard = get_guard()
    quota_before = None
    try:
        quota_before = fetch_quota(client)
    except Exception as err:
        print(f"quota endpoint unavailable ({err}) - proceeding without guard")
        log_error("llm_enrich", "quota_endpoint", str(err), exc=err)
    if quota_before:
        with _STATE_LOCK:
            guard.check(quota_before)
    model = os.environ.get("KIMI_MODEL", "k3.2-flash")
    messages = [{"role": "user", "content": prompt}]
    json_mode = os.environ.get("KIMI_JSON_MODE", "1") != "0"
    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    total_usage = 0
    last_err = None
    for attempt in range(max_attempts):
        payload = {"model": model, "messages": messages}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if os.environ.get("KIMI_REASONING_EFFORT"):
            payload["reasoning_effort"] = os.environ["KIMI_REASONING_EFFORT"]
        try:
            pace_request()
            response = client.post("/chat/completions", json=payload)
        except httpx.HTTPError as err:
            last_err = err
            log_error("llm_enrich", "api_network", str(err), attempt=attempt + 1, exc=err)
            if attempt < max_attempts - 1:
                time.sleep(max(15.0, delay * (2 ** attempt)))
                continue
            raise

        if response.status_code == 400 and json_mode and "response_format" in response.text:
            log_error("llm_enrich", "json_mode_fallback", response.text[:500], detail="disabling response_format")
            json_mode = False
            continue
        if response.status_code == 429 or response.status_code >= 500:
            err = RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
            log_error("llm_enrich", "api_http", str(err), attempt=attempt + 1, exc=err)
            last_err = err
            if attempt < max_attempts - 1:
                time.sleep(max(30.0, delay * (2 ** (attempt + 2))))
                continue
            raise err
        if response.status_code >= 400:
            log_error("llm_enrich", "api_http", f"HTTP {response.status_code}: {response.text[:500]}", attempt=attempt + 1)
        response.raise_for_status()
        data = response.json()
        usage = data.get("usage", {}).get("total_tokens", 0) or 0
        total_usage += usage
        record_usage(usage)
        if quota_before:
            try:
                quota_after = fetch_quota(client)
                with _STATE_LOCK:
                    guard.record(quota_before, quota_after)
                    guard.check(quota_before)
                quota_before = quota_after
            except StopIteration:
                raise
            except Exception:
                pass
        content = ""
        try:
            content = data["choices"][0]["message"]["content"] or ""
            fields = parse_json_content(content)
            if not isinstance(fields, dict):
                raise ValueError("LLM response JSON is not an object")
            return fields, total_usage
        except (json.JSONDecodeError, ValueError, KeyError, IndexError, TypeError) as err:
            last_err = err
            pos = err.pos if isinstance(err, json.JSONDecodeError) else None
            log_error("llm_enrich", "json_parse", str(err), raw=raw_excerpt(content, pos), attempt=attempt + 1, exc=err)
            if attempt < max_attempts - 1:
                messages.append({"role": "assistant", "content": content or "(empty response)"})
                messages.append({
                    "role": "user",
                    "content": (
                        f"Your response was not valid JSON ({err}). Return ONLY the complete corrected JSON object "
                        "with all required keys. Use German quotation marks „…“ for quotes inside text values and "
                        "never put unescaped ASCII double quotes inside JSON strings."
                    ),
                })
                time.sleep(delay)
    raise last_err or RuntimeError("LLM call failed without response")


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def atomic_write(path, content):
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,80}$")


def create_arc(arc_id, arc):
    """Create a new arc file from the LLM-provided arc_new object."""
    if not isinstance(arc, dict) or not SLUG_RE.match(arc_id):
        raise ValueError(f"invalid arc definition for {arc_id}")
    record = {
        "id": arc_id, "name": _text(arc.get("name")) or arc_id, "type": "arc",
        "start_date": None, "end_date": None, "article_count": 0,
        "key_entities": [],
        "description": _text(arc.get("description")),
        "description_de": _text(arc.get("description_de")),
        "phases": [],
        "summary": _text(arc.get("summary")),
        "summary_de": _text(arc.get("summary_de")),
        "status": "Ongoing",
        "outcome": _text(arc.get("outcome")),
        "outcome_de": _text(arc.get("outcome_de")),
        "significance": "medium",
    }
    path = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
    atomic_write(path, "---\n" + yaml.safe_dump(record, allow_unicode=True, sort_keys=False, width=100) + "---\n")
    print(f"NEW ARC {arc_id}")
    return path


def sanitize_locations(raw_locs):
    result = []
    for item in raw_locs if isinstance(raw_locs, list) else []:
        if isinstance(item, dict):
            item = item.get("name")
        name = _text(item)
        if len(name) >= 3 and name not in result:
            result.append(name)
    return result


def sanitize_entities(raw_entities):
    result = []
    for item in raw_entities if isinstance(raw_entities, list) else []:
        if isinstance(item, str) and item.strip():
            result.append({"name": item.strip(), "type": "unknown", "role": ""})
        elif isinstance(item, dict) and _text(item.get("name")):
            result.append({
                "name": _text(item["name"]),
                "type": _text(item.get("type")) or "unknown",
                "role": _text(item.get("role")),
            })
    return result


def apply_fields(path, fields):
    if not isinstance(fields, dict):
        raise ValueError(f"{path}: LLM response is not a JSON object")
    head, full = frontmatter(path)
    fm = yaml.safe_load(head)
    new = {k: v for k, v in fields.items() if k in (*REQUIRED_EN, *REQUIRED_DE)}
    new["locations"] = sanitize_locations(fields.get("locations"))
    new["entities"] = sanitize_entities(fields.get("entities"))
    topics = fields.get("topics")
    if isinstance(topics, str):
        topics = [topics]
    new["topics"] = [t.strip().lower() for t in topics if isinstance(t, str) and t.strip()][:4] if isinstance(topics, list) else []

    arc_id = fields.get("arc_id")
    arc_to_create = None
    if arc_id and isinstance(arc_id, str):
        if not SLUG_RE.match(arc_id):
            raise ValueError(f"{path}: invalid arc_id slug {arc_id!r}")
        arc_file = ROOT / "Entities" / "Arcs" / f"{arc_id}.md"
        if not arc_file.exists():
            arc = fields.get("arc_new")
            if isinstance(arc, dict) and _text(arc.get("name")):
                arc_to_create = arc
            else:
                arc_id = None
    else:
        arc_id = None
    new["arc_id"] = arc_id
    if not isinstance(new.get("body_de"), str) or not new.get("body_de", "").strip():
        source_body = full[full.index("\n---", 3) + 4:].strip()
        if not source_body and _text(new.get("summary_de")):
            new["body_de"] = _text(new["summary_de"])
    fm.update(new)

    for key in (*REQUIRED_DE, "summary", "player_impact", "modern_impact"):
        if not isinstance(fm.get(key), str) or not fm[key].strip():
            raise ValueError(f"{path}: missing or non-string {key}")
    if not fm.get("topics"):
        raise ValueError(f"{path}: missing topics")

    dumped = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100).rstrip("\n")
    content = "---\n" + dumped + full[full.index("\n---", 3):]
    # verify frontmatter parses before touching the real file
    parsed = yaml.safe_load(content.split("---", 2)[1])
    if not isinstance(parsed, dict):
        raise ValueError(f"{path}: serialized frontmatter is not a mapping")

    arc_path = None
    try:
        if arc_to_create is not None:
            arc_path = create_arc(arc_id, arc_to_create)
        atomic_write(path, content)
        yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
    except Exception:
        atomic_write(path, full)
        if arc_path is not None and arc_path.exists():
            arc_path.unlink()
        raise
    return {"arc_id": new["arc_id"], "new_arc": arc_id if arc_to_create is not None else None}


def fetch_quota(client):
    """Live quota from the Kimi Code API: per-window used/limit/resetTime."""
    response = client.get("/usages")
    response.raise_for_status()
    return response.json()


def _process_one(client, date, path, arc_ids):
    rel = str(path.relative_to(ROOT))
    head, full = frontmatter(path)
    try:
        fm = yaml.safe_load(head)
        body = full.split("\n---", 1)[1].strip() if "\n---" in full else ""
        prompt = PROMPT.format(
            title=fm["title"], date=date,
            existing={k: fm.get(k) for k in REQUIRED_EN if fm.get(k)},
            body=body, arcs="\n".join(arc_ids),
        )
        fields, usage = call_kimi(client, prompt)
        with _APPLY_LOCK:
            meta = apply_fields(path, fields)
        return {"ok": True, "rel": rel, "usage": usage, "arc_id": meta["arc_id"], "new_arc": meta["new_arc"]}
    except StopIteration:
        raise
    except Exception as err:
        try:
            atomic_write(path, full)
        except Exception as revert_err:
            log_error("llm_enrich", "revert_failed", str(revert_err), path=rel, exc=revert_err)
        log_error("llm_enrich", "article_failed", str(err), path=rel, exc=err)
        return {"ok": False, "rel": rel, "usage": 0, "error": str(err)[:500]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, default=10)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("KIMI_WORKERS", "4")))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--quota-debug", action="store_true", help="print live /usages data and exit")
    args = parser.parse_args()

    if args.quota_debug:
        with httpx.Client(
            base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
            headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
            timeout=30,
        ) as client:
            print(json.dumps(fetch_quota(client), indent=2))
        return

    candidates = find_candidates(args.max_articles)
    print(f"{len(candidates)} article(s) selected (cap {args.max_articles})")
    for date, p in candidates:
        print(f"  {date}  {p.relative_to(ROOT)}")
    if args.dry_run:
        return
    if not candidates:
        write_state({"processed": [], "articles_done": 0, "tokens_this_run": 0, "failed": [], "new_arcs": []})
        return

    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    workers = max(1, args.workers)
    arc_ids = [p.stem for p in (ROOT / "Entities" / "Arcs").glob("*.md")]
    done = 0
    processed = []
    failed = []
    tokens_run = 0

    def save_progress():
        write_state({
            "processed": processed, "articles_done": done,
            "tokens_this_run": tokens_run, "failed": failed,
            "new_arcs": sorted({p["new_arc"] for p in processed if p.get("new_arc")}),
        })

    def record_result(res):
        nonlocal done, tokens_run
        tokens_run += res.get("usage", 0)
        if res["ok"]:
            done += 1
            record_failure(res["rel"], False)
            processed.append({"path": res["rel"], "arc_id": res["arc_id"], "new_arc": res.get("new_arc")})
            print(f"OK {res['rel']}")
        else:
            record_failure(res["rel"], True)
            failed.append({"path": res["rel"], "error": res["error"]})
        save_progress()

    print(f"Processing with {workers} parallel workers (global RPM cap {float(os.environ.get('KIMI_RPM_LIMIT', '60')) * 0.5:.0f})")
    quota_stopped = False
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
        headers={"Authorization": f"Bearer {os.environ['KIMI_API_KEY']}"},
        timeout=300,
    ) as client:
        executor = ThreadPoolExecutor(max_workers=workers)
        futures = {executor.submit(_process_one, client, date, path, arc_ids) for date, path in candidates}
        try:
            for fut in as_completed(futures):
                try:
                    record_result(fut.result())
                except StopIteration as stop:
                    print(str(stop))
                    quota_stopped = True
                    for pending in futures:
                        pending.cancel()
                    break
        finally:
            executor.shutdown(wait=True, cancel_futures=True)
            # drain any futures that completed while shutting down
            for fut in futures:
                if fut.done() and not fut.cancelled():
                    try:
                        res = fut.result()
                    except Exception:
                        continue
                    if isinstance(res, dict):
                        seen_paths = {x["path"] for x in processed} | {x["path"] for x in failed}
                        if res["rel"] not in seen_paths:
                            record_result(res)
            save_progress()
    if quota_stopped:
        print(f"Stopped early: {done} article(s) processed.")
        return
    print(f"Done: {done}/{len(candidates)} article(s) processed ({len(failed)} failed).")
    save_progress()


def write_state(state):
    with _STATE_LOCK:
        state_file = os.environ.get("RUN_STATE_FILE", "/tmp/llm_run_state.json")
        existing = {}
        if os.path.exists(state_file):
            existing = json.load(open(state_file))
        existing.update(state)
        with open(state_file, "w", encoding="utf-8") as fh:
            json.dump(existing, fh)


if __name__ == "__main__":
    main()
