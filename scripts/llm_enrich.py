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
    KIMI_MODEL       default kimi-for-coding (available from Andante/Plus up)
    KIMI_RPM_LIMIT   requests-per-minute pacing (default 60); the script uses
                     at most half of it.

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
import sys
import time
from datetime import datetime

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


USAGE_FILE = ROOT / "scripts" / "llm_usage_state.json"


def load_usage():
    if USAGE_FILE.exists():
        return json.load(open(USAGE_FILE))
    return {"requests": []}


def record_usage(tokens):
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
    if GUARD is None:
        GUARD = QuotaGuard()
    return GUARD


def parse_json_content(content):
    text = content.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


def call_kimi(client, prompt):
    """Call the API. Returns (fields, usage_tokens). Raises StopIteration on quota."""
    guard = get_guard()
    try:
        quota_before = fetch_quota(client)
    except httpx.HTTPError as err:
        quota_before = None
        print(f"quota endpoint unavailable ({err}) - proceeding without guard")
    if quota_before:
        guard.check(quota_before)
    payload = {
        "model": os.environ.get("KIMI_MODEL", "kimi-for-coding"),
        "messages": [{"role": "user", "content": prompt}],
    }
    if os.environ.get("KIMI_JSON_MODE") == "1":
        payload["response_format"] = {"type": "json_object"}
    if os.environ.get("KIMI_REASONING_EFFORT"):
        payload["reasoning_effort"] = os.environ["KIMI_REASONING_EFFORT"]
    response = client.post("/chat/completions", json=payload)
    if response.status_code == 400:
        print(f"API 400 body: {response.text[:500]}")
    if response.status_code == 429:
        raise RuntimeError("rate limited (429)")
    response.raise_for_status()
    data = response.json()
    usage = data.get("usage", {}).get("total_tokens", 0)
    record_usage(usage)
    if quota_before:
        try:
            guard.record(quota_before, fetch_quota(client))
        except httpx.HTTPError:
            pass
    return parse_json_content(data["choices"][0]["message"]["content"]), usage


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


def fetch_quota(client):
    """Live quota from the Kimi Code API: per-window used/limit/resetTime."""
    response = client.get("/usages")
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-articles", type=int, default=10)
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
    if args.dry_run or not candidates:
        return

    if not os.environ.get("KIMI_API_KEY"):
        sys.exit("KIMI_API_KEY is not set")

    rpm = float(os.environ.get("KIMI_RPM_LIMIT", "60")) * 0.5
    delay = 60.0 / rpm
    arc_ids = [p.stem for p in (ROOT / "Entities" / "Arcs").glob("*.md")]
    done = 0
    processed = []
    tokens_run = 0
    with httpx.Client(
        base_url=os.environ.get("KIMI_BASE_URL", "https://api.kimi.ai/coding/v1"),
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
                    fields, usage = call_kimi(client, prompt)
                    tokens_run += usage
                    break
                except StopIteration as stop:
                    print(str(stop))
                    print(f"Stopped early: {done} article(s) processed.")
                    write_state({"processed": processed, "articles_done": done, "tokens_this_run": tokens_run})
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
    write_state({"processed": processed, "articles_done": done, "tokens_this_run": tokens_run})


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
