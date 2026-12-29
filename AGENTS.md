# AGENTS.md — ed-lore / The GalNet Chronicle

> This file describes the project structure, conventions, and operational details for AI coding agents working on this repository.

---

## 0. Security & Secrets (CRITICAL)

**API keys, tokens, passwords, and any secrets must NEVER be committed to this repository or shown in code/output.**
- This is a **public GitHub repo** — all commits, issues, and workflow logs are visible
- No hardcoded credentials in Python scripts, Astro components, or workflow YAML files
- No `.env` files committed (`.gitignore` blocks `.env*`, `*.key`, `secrets/`)
- Secrets are passed via **GitHub Actions Secrets** (`CLOUDFLARE_R2_TOKEN`) or environment variables at runtime only
- Never echo secrets in CI logs or local output
- If a key is accidentally committed: rotate it immediately, scrub from git history

---

## 1. Project Overview

This project is **"The GalNet Chronicle"** — an archive and knowledge system for *Elite: Dangerous* GalNet articles.

**Current state:**
- **2,590** GalNet Markdown articles in `Archive/YYYY/MM/DD_slug.md` (in-game year/month/day; 2,621 total entries incl. Community chronicles)
- **~3,400** entity profiles in `Entities/` (persons, factions, arcs, technologies, locations)
- **39** story arcs in `Entities/Arcs/`
- **Multilingual:** EN (canonical) + DE via `/de/` routes; content translations in optional `*_de` frontmatter fields (`summary_de`, `body_de`, `bio_de`, …); translation coverage: **840 articles / 708 entities / 22 arcs** (see `version.json` → `translated`). DE audio (`de-DE-KatjaNeural`) for translated articles only. See `PLAN_MULTILINGUAL.md`.
- Static website built with **Astro 6.2 + React 19**, deployed to **GitHub Pages**
- Data pipeline: `scripts/build_graph.py` → `lore_graph.json` + split async JSON → website
- Audio pipeline: **GitHub Actions** generates TTS → uploads to **Cloudflare R2** → site loads from R2
- Deploy artifact: ~50 MB (HTML/CSS/JS only — audio is served from R2)

**Output:** ~3,477 static pages deployed to `https://kernicde.github.io/ed-lore/`

---

## 2. Technology Stack

| Layer | Technology |
|-------|------------|
| Fetcher | Python 3, `asyncio` |
| HTTP client | `httpx` (async) |
| Frontmatter | `pyyaml` |
| Data format | Markdown + YAML frontmatter |
| Build pipeline | `scripts/build_graph.py` → `lore_graph.json` + client JSONs |
| SSG | Astro 6.2 + React 19 |
| Package manager | `pnpm` |
| Deployment | GitHub Actions → GitHub Pages |
| Audio hosting | Cloudflare R2 (public bucket) |
| TTS | Gradium Phonon (`ptts`, local CPU): EN `phonon-31m-en` voice `Teddy` (changed from Maeve 2026-12-28; voice is part of manifest hash so all EN audio re-synthesized with Teddy) (Apache-2.0), DE `phonon-40m-de` voice `Mika` (CC BY-NC 4.0, gated → `HF_TOKEN` secret) |

Python dependencies: `pyyaml`, `httpx`, `tqdm`, `ptts`, `requests` (plus `ffmpeg` for WAV→MP3 encoding)

---

## 3. Project Structure

```
ed-lore/
├── AGENTS.md                  # This file
├── prompt.md                  # High-level product vision
├── scripts/
│   ├── build_graph.py         # Builds lore_graph.json + split client JSONs + version.json
│   ├── fetch.py               # Async article fetcher from Frontier API
│   ├── enrich.py              # Bulk enrichment (initial import only)
│   ├── generate_audio.py      # TTS audio generation (Phonon / ptts)
│   ├── sync_audio_to_r2.py    # Upload MP3s to Cloudflare R2 with MD5/etag dedup
│   ├── validate_enrichment.py # Validates article frontmatter
│   ├── audit_api_vs_archive.py # Compares API with local archive
│   └── audit_arcs_and_uuids.py # Checks arc consistency
├── Archive/                   # Canonical article archive (YYYY/MM/DD_slug.md)
│   ├── 3301/02/08_....md
│   ├── 3307/08/02_....md
│   └── ... 3301–3312
├── Entities/                  # Entity profiles
│   ├── Arcs/
│   ├── faction/
│   ├── person/
│   ├── technology/
│   └── location/
└── website/                   # Astro 6.2 static site
    ├── src/
    │   ├── components/        # React components (AppShell, Timeline, AudioPlayer, etc.)
    │   └── pages/             # Astro pages
    ├── public/
    │   └── data/              # Generated JSONs (galnet-meta.json, galnet-bodies.json, search-index.json, version.json)
    ├── astro.config.mjs
    └── package.json
```

**Article path convention:** `Archive/<YYYY>/<MM>/<DD>_<slug>.md`
- `YYYY` = in-game year (e.g. `3307`)
- `MM` = month (zero-padded)
- `DD` = day (zero-padded)
- `slug` = lowercased, underscores, no special chars

---

## 4. Article Data Format

Every article has YAML frontmatter followed by a blank line and the article body.

### Core fields (always present)

| Field | Description |
|-------|-------------|
| `uuid` | Deterministic UUIDv5 from `date + lowercase title` |
| `title` | Original headline |
| `slug` | URL-safe slug |
| `date` | In-game date `YYYY-MM-DD` (quoted string) |
| `source_url` | Link to original GalNet article |

### Enrichment fields (added manually)

| Field | Description |
|-------|-------------|
| `summary` | 1–3 sentence summary of the article's content |
| `player_impact` | What pilots could do / did in this event |
| `modern_impact` | Why this still matters today |
| `topics` | Tags like `terrorism`, `diplomacy`, `corporate expansion` |
| `entities` | List of `{name, type, role}` objects |
| `locations` | List of star systems or significant places |
| `arc_id` | Single story-arc identifier (or omitted) |

### Banned topics (remove unless explicitly legitimate)

`ship`, `sport`, `trade`, `construction`, `medicine`, `safety`, `treasure hunt`

Legitimate exceptions exist (e.g. `medicine` for Titan quarantine articles).

### Body characteristics

- Plain text / minimal Markdown
- No images, no inline links, no headings, no blockquotes
- API-sourced bodies have HTML stripped

---

## 5. The Fetch Script (`scripts/fetch.py`)

**WARNING:** `fetch.py` is a **destructive-sync** script. It re-downloads and overwrites articles every run.

1. **API Phase** — Paginates Frontier's JSON API (`cms.zaonce.net`)
2. **Write Phase** — Writes to `Archive/YYYY/MM/DD_slug.md`

**DO NOT RUN** while enriching or editing articles, as it will overwrite your work.

---

## 6. Build Pipeline

### Step 1: Build the graph

```bash
python scripts/build_graph.py
```

Reads all articles in `Archive/` and entity files in `Entities/`, then writes:
- `lore_graph.json` — full graph (used by entity/arc static pages)
- `website/public/data/galnet-meta.json` — articles without `body_full` + entities + arcs (~6 MB, loaded async)
- `website/public/data/galnet-bodies.json` — `{uuid: body_full}` map (~3 MB, loaded lazily on first article expand)
- `website/public/data/galnet-bodies-de.json` — `{uuid: body_de}` map for translated articles (loaded lazily on first article expand in DE mode, falls back to `galnet-bodies.json` per article)
- `website/public/data/search-index.json` — search-optimized articles (~1.5 MB)
- `website/public/data/translations-de.json` — German content translations (`*_de` frontmatter fields; only translated items, lazy-loaded in DE mode)
- `website/public/data/version.json` — build timestamp + counts incl. translation coverage (used for cache busting)

Multilingual: the site serves EN (canonical) and DE UI via `/de/` routes. Content translations are optional `*_de` fields in article/entity/arc frontmatter (`summary_de`, `player_impact_de`, `modern_impact_de`, `bio_de`, `description_de`, `outcome_de`); the frontend falls back to English per field when absent. See `PLAN_MULTILINGUAL.md`. Note: `translations-de.json` is new and must be force-added (`git add -f`) until the data-dir ignore is adjusted.

### Step 2: Local Build Test (optional, usually not needed)

A local Astro build is generally unnecessary because GitHub Actions rebuilds and deploys the site automatically on every push to `main`. Only run this if you specifically want to inspect the generated HTML locally:

```bash
cd website
pnpm install
pnpm build
```

Output goes to `website/dist/`.

### Step 3: Deploy

**CRITICAL:** Deployment is handled by GitHub Actions.

**Correct deployment flow:**
1. Make your changes
2. Build locally: `python scripts/build_graph.py`
3. Commit everything
4. Push to `main`: `git push origin main`
5. The GitHub Actions workflow will rebuild and deploy to GitHub Pages automatically

Monitor deployment status at: https://github.com/KernicDE/ed-lore/actions

---

## 6b. Automated Enrichment & Translation (Kimi API)

Workflow: `.github/workflows/enrich-translate.yml` (`name: Enrich & Translate (Kimi)`, hourly backup cron `'11 * * * *'` + `workflow_dispatch` — external `:07` `workflow_dispatch` trigger is the reliable hourly primary trigger because GitHub `schedule` crons fire very sparsely on this repo). This is the **single unified steady-state workflow** for all content and audio:
1. Job `detect`: `python3 scripts/fetch.py --api-only --no-overwrite` (non-destructive, never overwrites existing `Archive/` files), commits/pushes only new `Archive/` files, checks pending unenriched/untranslated articles (plus `inputs.arc_backfill_now`); if nothing to do (`has_work=false`, the normal hourly case), jobs `process` and Pages build/deploy are skipped and the run finishes in ~30–45s. `dry_run: true` skips fetch/push and runs `llm_enrich.py --dry-run` only.
2. Job `process` (if `has_work`): `llm_enrich.py` (cap `max_articles` input, default 50) → `scripts/llm_arc_backfill.py` (arc backfill for new arcs) → `llm_followup.py` (entity `bio_de` + arc maintenance, `entity_cap` input default 40) → `validate_enrichment.py` (informational) → `generate_audio.py --trust-manifest` for EN + DE (`audio_minutes` input default 10 min per language, only new/unmatched hashes) → `sync_audio_to_r2.py` for EN + DE → `llm_errors.py summary` (Step Summary) → resilient push: (9a) content (`Archive/`, `Entities/`, `llm_usage_state.json`, `logs/llm_errors.jsonl`) via `git pull --rebase --autostash -X theirs` + push (5 retries), then (9b) `audio_manifest*.json` via backup + `reset --hard origin/main` + key-union merge `{**remote, **local}` + push (5 retries; never `|| true` on final failure). All run via `GITHUB_TOKEN` commits (`[skip ci]` on internal commits).
3. Pages build + deploy (`build_pages` / `deploy_pages` jobs) run **directly inside this workflow** on `built_sha` exported by `process` (exact pushed commit) using `build_graph.py` + Astro `pnpm install`/`pnpm build` + `upload-pages-artifact` / `deploy-pages` (`pages` concurrency group, `cancel-in-progress: false`). Crucial: pushes by Actions `GITHUB_TOKEN` **never trigger `on: push` workflows** (`deploy.yml`), regardless of `[skip ci]`. `deploy.yml` remains for user code pushes and manual deploys; `.github/workflows/full-bio-de.yml` remains a manual maintenance workflow.

Script: `scripts/llm_enrich.py` — finds unenriched (no `summary`) and untranslated (no `*_de` fields) articles, newest first, and enriches/translates them via the Kimi API (OpenAI-compatible). Writes `new_arcs` (slugs of arcs created in this run) into `RUN_STATE_FILE`.

**Throttling (50% headroom rule, still enforced with parallel workers):**
- Priority order: articles first (`llm_enrich.py`), then arc backfill, then entity/arc follow-up, then new audio synthesis (`--trust-manifest`); default caps are sized for steady-state small batches (50 articles, 40 entities, 10 min audio per language)
- Parallel workers: default **4** (`KIMI_WORKERS` / `--workers` / Actions variable `KIMI_WORKERS`). Local file/arc writes are serialized via a lock, shared counters/state only updated from the main thread, and usage/quota file writes are mutex-protected.
- Global request-start pacer across all threads at max **50% of `KIMI_RPM_LIMIT`** (default limit 60 → 30 req/min combined, NOT per thread)
- Early stop on dynamic quota guard limit: pending futures are cancelled, already-finished results are kept and committed, run exits 0 cleanly
- 429/5xx/network/JSON parse errors: retries with backoff (4 attempts) inside `call_kimi`; article skipped (and logged) only after final failure

**Config (env / GitHub Secrets):**
- `KIMI_API_KEY` — required, **GitHub Actions Secret only, never in the repo**
- `KIMI_BASE_URL` (default `https://api.kimi.ai/coding/v1`, Kimi Code overseas; China: `https://api.kimi.com/coding/v1`), `KIMI_MODEL` (default `k3.2-flash`, lowest quota usage and several times more token budget than K2.8/K3.1 Pro; overridable via GitHub Actions variable `KIMI_MODEL`; `kimi-for-coding` = K2.8 Preview, `k3.1-pro` = flagship with higher quota cost, highspeed variants use 2x/3x quota), `KIMI_RPM_LIMIT`

**Quota guard (dynamic, via `GET /usages` on the Kimi Code API):** The plan uses point-based windows (5h and weekly), shared across all devices/API keys. Before every API call the scripts fetch the live quota; after each call they record the point delta as our own consumption. Rules:
- **50% of each window's limit**, counting only our own API usage — interactive/other usage never reduces our budget.
- **Resets are detected from the real `resetTime`** in the response; when it changes, our counter restarts at 0 automatically (no wall-clock assumptions).
- **Below 6 hours to reset: the full limit (100%) may be used.**
If the `/usages` endpoint is unavailable, the run proceeds with a logged warning instead of blocking. Token consumption is still tracked for reporting (`scripts/llm_usage_state.json`) and included in the status mail.

**Safety & error isolation:** JSON mode (`response_format: json_object`) is on by default (`KIMI_JSON_MODE=0` disables); `call_kimi` retries JSON parse failures with correction feedback and logs raw-response excerpts. Files are written atomically and validated before commit; failed articles/entities/arcs are reverted individually without discarding other items' work. `build_graph.py` also normalizes dict locations/entities and isolates per-article build errors. Run state is saved incrementally after every item. Failed articles are tracked via `fail_counts` in `scripts/llm_usage_state.json` and deprioritized in later runs so they don't starve the queue.

**Error log & resilient commit:** All errors (API, JSON parse, validation, follow-up, graph build) are appended to `logs/llm_errors.jsonl` (tracked in git, includes run URL and raw-response excerpts) and summarized on the Actions Step Summary page via `scripts/llm_errors.py summary`. Workflow steps use `continue-on-error` and Commit & push runs `if: always()` (except dry-run / quota-debug), so all successful work is committed even if individual items or steps fail.

**Follow-up automation (`scripts/llm_followup.py`):** After each run it translates `bio_de` for entities linked to the processed articles first, filling `--max-entities` from all entities that have an English `bio` but no `bio_de` (works even with 0 processed articles / missing run-state file). Entities are **batched into bundles** (`KIMI_ENTITY_BATCH` / `--batch-size`, default **8 bios per LLM JSON call**) and run in parallel (`KIMI_ENTITY_WORKERS` env default **8**, workflow `KIMI_RPM_LIMIT` default `120` → 60 RPM global pacer, still ≤50% of limit and guarded by `/usages` QuotaGuard). Items missing/invalid inside a batch are retried individually once; only final failures log `entity_failed` in `logs/llm_errors.jsonl`. It updates touched arcs — `article_count` recomputed, `phases` rebuilt **chronologically** from all articles linked via `arc_id`, outcome/outcome_de regenerated concisely (max 80 words; `force_outcome=True` also on backfilled arcs with full phase context). New arcs are created when the article LLM response proposes a new slug plus an `arc_new` object; `apply_fields` returns `{"arc_id": <actual saved arc_id>, "new_arc": <created slug or None>}`.

**Arc retrospective backfill (`scripts/llm_arc_backfill.py`):** Runs right after `llm_enrich.py` when `state["new_arcs"]` is non-empty (or `--target-arc <slug>` / `ARC_BACKFILL_FORCE=1`, exposed via `arc_backfill_now` input) for articles with **empty `arc_id` and a non-empty `summary`** (newest first, cap `--max-candidates` default 120, batches of 20). Prompt asks for `{"match": [...]}` of keys belonging unambiguously to that one target arc (including prequels/build-up). Only server-side key→path mapped candidates whose `arc_id` is still empty at write time are updated atomically with YAML read-back verification; never overwrites existing `arc_id`s. Writes `backfill_arcs` counts to `RUN_STATE_FILE` so `llm_followup.py` updates those arcs' phases/outcomes too. Supports `--dry-run`.

**Entity `bio_de` quality gate:** `llm_followup.check_bio_quality` rejects empty/non-string, length ratio <0.65 or >2.2 vs source, leaked self-corrections (`? Nein:`), JSON/markdown wrappers, embedded YAML field lines (`\nkey: val`), unexpected question marks, and missing final sentence punctuation (unless source itself is truncated with `...`). Rejected batch items go to single-item retry (up to 3 quality-checked attempts with error feedback) before logging `entity_failed`. `check_bio_quality` also accepts an explicit English source string so it can validate full-body translations.

**Full `## Biography` body translation (`scripts/translate_full_bios.py`, workflow `Full Biography DE Translation` / `.github/workflows/full-bio-de.yml`):** Manual `workflow_dispatch` (`max_items` default `0` = all, `batch_size` default `3`). Selects entities whose markdown `## Biography` body is >1.5× longer than YAML `bio` and whose current `bio_de` is shorter than `--done-ratio` (default **0.75**) of the English body (separates summary-level `bio_de` from full translations; idempotent and resumable). Bundles (default 3 per call) are translated into full German text written to frontmatter `bio_de` (keeping English `bio` intact for EN fallback); the site displays `entity.bio_de` in DE mode and `build_graph.py` exports it into `translations-de.json`. Uses `check_bio_quality` + per-item single retries. Pushes changed `Entities/`, `scripts/llm_usage_state.json` and `logs/` using `--autostash -X theirs` rebase retries, then explicitly runs `gh workflow run deploy.yml --ref main` (`actions: write` permission). Important: **Pushes made by Actions `GITHUB_TOKEN` never trigger `on: push` workflows (`deploy.yml`) regardless of `[skip ci]`** — they must dispatch `workflow_dispatch` explicitly.

**Status mail:** `scripts/send_status_mail.py` runs after every workflow run (also on failure). Configure via secrets: `SMTP_HOST`, `SMTP_PORT` (default 587), `SMTP_USER`, `SMTP_PASS`, `STATUS_MAIL_TO`, `STATUS_MAIL_FROM` (defaults to `SMTP_USER`). Skips silently when unconfigured.

Test without API key: `python scripts/llm_enrich.py --dry-run` and `python scripts/llm_followup.py --dry-run`

---

## 7. Audio Pipeline (Fully Automated)

**DO NOT generate audio locally.** All audio is handled by GitHub Actions.

### How it works (integrated in the Unified Workflow)

1. Runs inside the Unified `Enrich & Translate (Kimi)` workflow (`process` job) only when pending work exists (hourly via external `:07` trigger / cron fallback).
2. Does **not** restore multi-GB MP3 caches: `generate_audio.py` is called with **`--trust-manifest`**, where a matching `compute_hash(model|voice|text)` in `scripts/audio_manifest*.json` means the MP3 is already on R2 (independent of local `output_path.exists()`). Only the small `phonon-models-v1` Hugging Face model cache is restored. `ptts` is imported inside `main()` **after** the empty-queue early return, so an empty audio check needs no TTS library or model load and finishes in seconds.
3. Generates missing/new-hash audio via `scripts/generate_audio.py` (Phonon via `ptts` on CPU). Voices: EN `phonon-31m-en` **`Teddy`**, DE `phonon-40m-de` **`Mika`**. Queue order in `build_queue`: items without a manifest entry (brand-new audio) first, then hash-changed entries (`build_queue`), so future model/voice migrations still prioritize new articles. Steady-state cap is `audio_minutes` (default 10 min per language; normally finishes in seconds because only a few new articles lack audio). DE requires GitHub Secret `HF_TOKEN`; both languages need `CLOUDFLARE_R2_TOKEN` for upload. Public repo → GitHub-hosted runner minutes are free.
4. Uploads only new/changed local MP3s to **Cloudflare R2** via `scripts/sync_audio_to_r2.py` (MD5/etag comparison; files absent locally on runner are **not** deleted from R2). DE public URLs live under `https://pub-4404b20907c141e1b68f3dc578038230.r2.dev/audio/de/{uuid}.mp3`, EN under `.../audio/{uuid}.mp3`.
5. Union-merges and pushes `scripts/audio_manifest.json` and `scripts/audio_manifest_de.json` (`{**remote, **local}` with backups and `git reset --hard origin/main` only **after** content commits in step 9a were already pushed).
6. Pages deploy runs in subsequent jobs of the same workflow (`build_pages` → `deploy_pages` via `build_graph.py` + Astro build + `deploy-pages`) so `has_audio` / `has_audio_de` and audio hashes on the site match the newly pushed manifests.

**Completed one-off tools (removed):** The temporary `audio-de-sprint.yml` (self-chained Phonon backlog sprints) and `audio-generation.yml` (combined backlog fetch/audio/deploy workflow) were removed at the post-backlog cutover once `scripts/audio_remaining.py` reported `{"de": 0, "en": 0}`. The external `:05` `workflow_dispatch` cron for the old `Audio Generation` workflow should be disabled on the external host (calls against deleted workflow files only return API 404 without running jobs). `scripts/audio_remaining.py` remains available to verify DE/EN manifest hash parity (note: it imports `generate_audio`, which no longer imports `ptts` at module top).

### R2 Configuration

- **Bucket:** `ed-lore-audio`
- **Public URL:** EN `https://pub-4404b20907c141e1b68f3dc578038230.r2.dev/audio/{uuid}.mp3` · DE `https://pub-4404b20907c141e1b68f3dc578038230.r2.dev/audio/de/{uuid}.mp3`
- **Cost:** $0 (within 10 GB free tier)

### Manual audio catch-up / forced regeneration

For targeted backlogs or regeneration:
- Temporarily raise `audio_minutes` on manual `workflow_dispatch` of `Enrich & Translate (Kimi)`.
- For model/voice changes: edit `LANG_CONFIG` in `scripts/generate_audio.py` (changes manifest hashes and therefore re-queues every affected audio via hash mismatch); run manually with a high `audio_minutes` or temporarily use a bounded script run from a clean environment — never run audio TTS on a local user machine for production.

---

## 8. Validation

```bash
python scripts/validate_enrichment.py
```

Checks:
- Required fields present (`summary`, `player_impact`)
- No duplicate persons/groups
- No banned topics
- No bad locations (sentence fragments)
- YAML parseable
- Arc consistency

---

## 9. Article Enrichment Workflow

New articles require **manual enrichment**. See `.kimi/prompts/fetch-enrich-deploy.md` for the full process.

### Rules
- **Read every file fully** before editing. No Python scripts, no batch processing, no guessing, no hallucination.
- **Skip already-enriched files** (those with `summary` and `player_impact` fields).
- Add fields: `summary`, `player_impact`, `modern_impact`, `entities`, `locations`, `topics`, `arc_id` where appropriate.
- **Clean garbage auto-extraction:**
  - Remove sentence-fragment locations like `"With the"`, `"Our endeavour in"`.
  - Never put `"Thargoid"` as a location.
  - Deduplicate groups.
- Fix `modern_impact` when it is clearly wrong.
- Use `ReadFile` to inspect each file, then `StrReplaceFile` with exact old text.
- Validate YAML after edits with `python scripts/validate_enrichment.py`.

---

## 10. Entity Files

Entity profiles live in `Entities/` and are auto-generated stubs plus hand-curated enrichment.

### Enriched Description Style Guide
All manually enriched entity and arc profiles must follow a **compact, Wikipedia-style length**:

- **Reference:** `Entities/faction/alliance.md` is the canonical example (~45 lines, 2 concise paragraphs)
- **Rule:** No enriched profile may exceed the Alliance length by more than **5%**
- **Method:** Manual trimming only — analyze and edit each file individually; **never** use scripts or batch processing for trimming
- **Rendering priority:** The site displays `bio_full` extracted from the `## Biography` markdown body. The YAML `bio` field is only a fallback. Always trim the markdown body content.
- **Content:** Cover founding/origin, governance/role, and key historical significance in 1–2 tight paragraphs. Remove redundant detail, lists, and verbose exposition.

### Auto-generated stubs
Stubs have this format:
```yaml
---
id: person-name
name: Person Name
type: person
first_seen_date: '3307-08-16'
last_seen_date: '3307-08-26'
mention_count: 3
---

<!-- AUTO-GENERATED -->
```

When new persons or groups are introduced in articles, the build script may create stubs. These can be enriched later with biographical details following the style guide above.

---

## 11. Git & GitHub

- Repository: `https://github.com/KernicDE/ed-lore.git`
- Branch: `main`
- GitHub Actions auto-deploys the website on every push to `main`
- **Do not use** `git subtree push` to `gh-pages` — it is legacy and does not trigger deployments
- The CI pipeline rebuilds the site from scratch
- Always verify deployment succeeded at https://github.com/KernicDE/ed-lore/actions

### GitHub Account Handling (multi-account devices)

Some devices have multiple GitHub accounts logged in via `gh` (e.g. `KernicDE` + `NicolasKerscher`). The active account can silently switch between sessions — a push with the wrong account fails with `403 Permission denied`. **Always:**

1. **BEFORE** any `git fetch` / `git pull` / `git push` to `origin`:
   ```bash
   gh auth switch --user KernicDE && gh auth setup-git
   ```
2. Perform the git operation(s).
3. **AFTER** the operation, switch back to the device's default account:
   ```bash
   gh auth switch --user NicolasKerscher
   ```
4. If unsure which account is active: `gh auth status`

---

## 12. Quick Reference

| Task | Command |
|------|---------|
| Install Python deps | `pip install pyyaml httpx tqdm ptts imageio-ffmpeg requests` (or system `ffmpeg`) |
| Fetch / refresh archive | `python scripts/fetch.py` *(destructive)* |
| Validate enrichment | `python scripts/validate_enrichment.py` |
| Build graph + client JSONs | `python scripts/build_graph.py` |
| Build website locally (optional) | `cd website && pnpm build` |
| Count articles | `find Archive -type f \| wc -l` |
| Push to GitHub (triggers deploy) | `git push origin main` |
| Check deployment status | https://github.com/KernicDE/ed-lore/actions |
| Trigger manual content/audio/audio-backfill run | GitHub Actions → `Enrich & Translate (Kimi)` → Run workflow (inputs `max_articles`, `entity_cap`, `audio_minutes`, `arc_backfill_now`, `dry_run`) |
| New article workflow | See `.kimi/prompts/fetch-enrich-deploy.md` |

---

## 13. Related Files

| File | Purpose |
|------|---------|
| `.kimi/prompts/fetch-enrich-deploy.md` | Step-by-step guide for importing & enriching new articles |
| `prompt.md` | High-level project vision |
| `AGENTS.md` | This file — technical conventions and operational details |

---

*Last updated: 2026-06-19*
