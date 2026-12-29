# Plan: Übergang vom Backlog- zum Normalbetrieb (Pipeline-Cleanup & Unified Workflow)

**Status:** Ausgeführt (Cutover durchgeführt nach Erfüllung des Gates `de: 0, en: 0` – Dokument dient als Archiv/Referenz der Umsetzung).  
**Erstellt:** 2026-12-29.  
**Referenz-Snapshot bei Erstellung:** Artikel 2.603/2.603 (100 %) mit `summary` und allen DE-Feldern (`summary_de`…`body_de`); Arcs 68/68 übersetzt; Entities ohne offene kurze `bio` (`bio_de` auf allen übersetzbaren `bio`s), 431 lange `## Biography`-Volltexte vollständig in `bio_de` übersetzt und live. Audio-Stand laut `python3 scripts/audio_remaining.py`: `{"de": 0, "en": 414}` – DE ist komplett auf Phonon **Mika**, EN läuft abschließend auf Phonon **Teddy** (Hash-Rest wird laufend kleiner; Soll beim Start dieses Plans: `{"de": 0, "en": 0}`).

---

## 0. Wichtige Sicherheitsregeln für den Ausführer (zuerst lesen)

1. **Fremde lokale Änderungen nicht anfassen:** Auf diesem Rechner können in `website/src/` uncommittete Änderungen anderer Sessions liegen (bei Planerstellung u. a. `AppShell.tsx`, `ContextPanel.tsx`, weitere `.tsx`/`.astro`-Dateien und untracked Komponentenordner).
   - **Niemals** lokal `git reset --hard`, `git checkout -- .`, `git clean -fd` oder `git add -A` ausführen.
   - Lokale Commits nur mit explizitem `git add <exakte Dateiliste>` und Push über `git pull --rebase --autostash origin main` **oder** sauber aus einem temporären Worktree (`git worktree add /tmp/ed-lore-cutover origin/main`, dort committen/pushen, danach `git worktree remove`).
2. **Stimmen und TTS-Text nicht ändern:** `scripts/generate_audio.py` bleibt bei `LANG_CONFIG["en"]["voice"] == "Teddy"`, `LANG_CONFIG["de"]["voice"] == "Mika"` und den bestehenden `build_tts_text`/`spoken_date`-Formaten. Jede Änderung von Modell, Stimme oder `tts_text`-Format ändert `compute_hash` (`sha256(model|voice|text)`) und würde alle bereits fertigen Phonon-Audios zurück in die Synthese-Queue werfen. Nach dem Cutover MUSS `python3 scripts/audio_remaining.py` weiterhin exakt `{"de": 0, "en": 0}` liefern.
3. **`GITHUB_TOKEN`-Push-Regel kennen:** Commits, die eine GitHub Action mit ihrem `GITHUB_TOKEN` pusht, lösen **keine** `on: push`-Workflows (`deploy.yml`) aus – unabhängig davon, ob `[skip ci]` im Commit-Text steht oder nicht. Der Unified-Workflow muss deshalb seinen Pages-Deploy **selbst im selben Workflow** ausführen (wie bereits `audio-generation.yml` es tut) oder per `gh workflow run deploy.yml` (`workflow_dispatch` geht mit `GITHUB_TOKEN` bei `actions: write`) anstoßen.
4. **Rebase-Blocker vermeiden:** `call_kimi` schreibt in `scripts/llm_usage_state.json` (tracked). Deshalb niemals nur Teildateien stagen und dann `git pull --rebase` ohne `--autostash` fahren – genau das schlug bisher mit `unstaged changes` fehl. Audio-Manifeste über `reset --hard origin/main` + Backup + Union-Merge (`{**remote, **local}`) pushen (bewährter Code aus `audio-de-sprint.yml`), Artikel-/Entity-/State-Dateien über `git pull --rebase --autostash -X theirs origin main` mit 5 Versuchen. Push-Fehler am Ende mit `exit 1` sichtbar scheitern lassen, nie mit `|| true` verschlucken.
5. **Lokale Temp-/Testdateien** gehören nach `/tmp` (keine Testdateien oder Dumps im Repo zurücklassen; vor Abschluss `git status -sb` prüfen und nur die selbst erzeugten untracked Dateien entfernen).

---

## 1. Auslösekriterium (Cutover-Gate – erst ausführen wenn alles erfüllt)

Vor Beginn prüfen (`date`, `git fetch origin`):

```bash
python3 scripts/audio_remaining.py
gh run list --workflow="Audio DE Sprint" --limit 5 --json databaseId,status,conclusion
gh run list --workflow="Audio Generation" --limit 5 --json databaseId,status,conclusion
```

Startfreigabe nur wenn **alle** Punkte gelten:
- `python3 scripts/audio_remaining.py` gibt exakt `{"de": 0, "en": 0}` aus.
- Die letzte DE-Manifest- und letzte EN-Manifest-Push-Commits der Kette sind auf `origin/main` (letzte Commits mit Message `Update DE audio manifest (sprint)` und `Update EN audio manifest (sprint)`).
- Es gibt **keine** Runs des Workflows `Audio DE Sprint` im Status `in_progress` oder `queued`/`pending` und der letzte fertige Run steht auf `completed/success`. Dessen letzter Schritt (`Chain next sprint or trigger final deploy`) hat **nicht** `Queued next audio sprint` ausgegeben, sondern den Zweig `DE and EN fully on current Phonon hashes - triggering Pages deploy.` genommen (im Log prüfbar via `gh run view <id> --log`).
- Der von der Kette ausgelöste finale `Deploy to GitHub Pages`-Run ist `completed/success` (oder wird im selben Zuge vorab abgewartet).
- Hinweis: Der externe `:05`-Trigger für `Audio Generation` und `:07`-Trigger für `Enrich & Translate (Kimi)` laufen weiter. Sie stören diesen Plan nicht, solange wir sie im Cutover sauber behandeln (siehe Schritt 7).

---

## 2. Bestand und bewiesenes Verhalten (auf diesen Code aufbauen)

Verifizierte Funktionen/Dateien im Repository (nicht neu erfinden, sondern nutzen):

- **`scripts/fetch.py`**: Async Fetcher (`httpx`, `tqdm.asyncio`, `yaml`). CLI-Flags `--api-only` (nur Frontier-API statt zusätzlich GitHub-Mirror) und `--no-overwrite` (`save_article(..., no_overwrite=True)` überspringt per `os.path.exists(full_path)` jede existierende Datei unter `Archive/YYYY/MM/DD_slug.md`). Für den Import/Dry-Lauf werden `pyyaml`, `httpx`, `tqdm` gebraucht (`pip install pyyaml httpx tqdm`).
- **`scripts/llm_enrich.py`**:
  - `find_candidates(limit)` wählt zuerst Artikel ohne `summary`, danach Artikel mit mindestens einem leeren Feld aus `REQUIRED_DE = ("title_de", "summary_de", "player_impact_de", "modern_impact_de", "body_de")` (neueste zuerst, innerhalb gleicher Gruppe `fail_counts` aus `scripts/llm_usage_state.json` aufsteigend).
  - Prompt liefert `arc_id` (existierender Slug, `null` oder neuer Slug plus `arc_new` mit `name`, `description`, `description_de`, `summary`, `summary_de`, `outcome`, `outcome_de`).
  - `apply_fields` validiert alles vor dem Schreiben (Slug-Regex `SLUG_RE`, `create_arc` nur bei gültigem `arc_new`, sonst `arc_id=None`, Rückbau der neu erstellten Arc-Datei falls Artikel-Schreiben fehlschlägt, Fallback von `body_de` auf `summary_de` nur für Quellartikel mit leerem Body).
  - `write_state` schreibt in `RUN_STATE_FILE` (Workflow nutzt `/tmp/llm_run_state.json`) inkrementell u. a. `processed` (Liste mit `{"path", "arc_id"}`), `articles_done`, `tokens_this_run`, `failed`. Bei leeren Kandidaten kehrt `main()` nach `--dry-run`-Prüfung früh zurück **ohne** `RUN_STATE_FILE` anzulegen (darauf achten beim Lesen).
  - Parallelisierung über `ThreadPoolExecutor` (`KIMI_WORKERS`, Default 4) mit globalem `pace_request()` (50 % von `KIMI_RPM_LIMIT`) und dynamischem `QuotaGuard` (`/usages`). JSON-Mode ist Default an (`KIMI_JSON_MODE != "0"`).
- **`scripts/llm_followup.py`**:
  - `entity_candidates(processed, cap)`: Entities aus `persons`/`groups`/`entities` der `processed`-Artikel zuerst, Rest per Fallback aus allen `Entities/*/*.md` (außer `Arcs`) mit `bio` und ohne `bio_de`; bricht bei `cap` ab; funktioniert auch bei leerem `processed` und fehlendem `RUN_STATE_FILE`.
  - `update_arc(arc_id, new_phases, client, dry_run)` zählt aktuell `article_count` per Scan aller Archive, hängt `new_phases` dedupliziert an `phases` an (noch **nicht chronologisch sortiert** – wird im Plan verbessert) und ruft bei `clean_phases` das LLM mit `OUTCOME_PROMPT` (`outcome`/`outcome_de`, max. 80 Wörter).
  - `check_bio_quality(src, text)`, `run_parallel`, ge-bundelte Übersetzung (`KIMI_ENTITY_BATCH` Default 8).
- **`scripts/generate_audio.py`**:
  - `import ptts` ist lazy innerhalb von `main()` (Skript-Import für `build_queue`/`audio_remaining.py` läuft daher lokal ohne installiertes `ptts`).
  - `build_queue` stellt `uuid not in manifest` (neue Audios) vor `queue_refresh` (Hash-/Datei-Abweichung). Aktuell skippt die Schleife nur bei `manifest.get(uuid) == text_hash and output_path.exists()` – deshalb müssen bisher GB große MP3-Caches geladen werden. Hier kommt der neue `--trust-manifest`-Modus an.
  - `main()` schreibt `manifest_path` alle 10 Items, bei Zeitlimit und am Ende atomar/regular; kehrt bei leerer Queue vor `HF_TOKEN`-/`ptts`-/`ffmpeg`-Prüfung mit `"Nothing to do — all audio up to date."` zurück (Laufzeit ~15 s statt Minuten, auch ohne `HF_TOKEN`).
- **`scripts/sync_audio_to_r2.py`**:
  - `--lang en` (lokaler Ordner `website/public/audio` → R2-Key-Prefix `audio`, also `audio/{uuid}.mp3`) und `--lang de` (`website/public/audio-de` → `audio/de/{uuid}.mp3`).
  - Listet R2-Objekte über Cloudflare-API und lädt nur lokale Dateien hoch, die in R2 fehlen oder deren MD5/ETag abweicht. Lokal fehlende alte MP3s werden **nicht** aus R2 gelöscht – nur fehlende/geänderte lokale Dateien werden hochgeladen. Benötigt `CLOUDFLARE_R2_TOKEN` und `requests` (Account-Auflösung über Token).
- **`scripts/build_graph.py`**:
  - Liest `scripts/audio_manifest.json` und `scripts/audio_manifest_de.json` und setzt `has_audio`, `audio_hash`, `has_audio_de`, `audio_hash_de` in den Artikel-JSONs (`galnet-meta.json` etc.).
  - Baut `graph["arcs"]` aus `arc_mentions` (abgeleitet aus `arc_id` in den Artikel-Frontmatters) mit `official_count`, `mention_count`, `article_uuids` und merged aus `Entities/Arcs/<id>.md` die Felder `description`, `description_de`, `summary`, `summary_de`, `status`, `outcome`, `outcome_de`, `phases`, `significance`, `key_entities`. Sprich: **Sobald ein Artikel `arc_id` im Frontmatter hat und `build_graph.py` läuft, ist er auf der Arc-Webseite korrekt verlinkt und gezählt.**
- **Audio-/Deploy-Referenz:** `.github/workflows/audio-generation.yml` zeigt das bewährte Zusammenspiel `pip install pyyaml ptts imageio-ffmpeg requests httpx tqdm`, `Cache Phonon models` (`~/.cache/huggingface`, fester Key `phonon-models-v1`), `sync_audio_to_r2.py` und Pages-Auslieferung (`actions/upload-pages-artifact@v5` auf `website/dist` und Folgejob `deploy` mit `actions/deploy-pages@v5`, `environment: name: github-pages`). Bei frischem Checkout ohne MP3-Cache enthält `website/public/audio*` keine MP3s (Ordner stehen in `.gitignore`) – das Pages-Artefakt bleibt dadurch schlank (~50 MB).

---

## 3. Zielarchitektur im Alltag: Ein Workflow, drei Jobs

**Workflow-Datei:** `.github/workflows/enrich-translate.yml` wird komplett ersetzt (Name `Enrich & Translate (Kimi)` und Dateiname bleiben **unverändert**, damit der externe stündliche `:07`-`workflow_dispatch`-Trigger ohne Änderung weiter greift). Im Folgenden kurz „Unified-Workflow“ genannt.

**Gemeinsame Einstellungen:**
- Trigger:
  - `schedule`: ein einzelner stündlicher Backup-Cron z. B. `'11 * * * *'` (nur Fallback; Primärtrigger ist der externe `:07`-Trigger per `workflow_dispatch`). Kein `*/15`-Cron mehr.
  - `workflow_dispatch` Inputs:
    - `max_articles` (String, Default `'50'`, Artikel-Obergrenze pro Lauf)
    - `entity_cap` (String, Default `'40'`, `bio_de`-Limit pro Lauf)
    - `audio_minutes` (String, Default `'10'`, max. Synthese-Minuten pro Sprache im Lauf)
    - `arc_backfill_now` (`boolean`, Default `false`, erzwingt Arc-Rückwärtsabgleich auch ohne neuen Arc im Lauf)
    - `dry_run` (`boolean`, Default `false` – zeigt Kandidaten und geplanten Audio-Bedarf ohne API-Kosten und ohne Schreib-/Push-/Deploy-Schritte; nur `detect` läuft, restliche Jobs via `if: ${{ !inputs.dry_run && needs.detect.outputs.has_work == 'true' }}` übersprungen)
- `permissions`: `contents: write`, `actions: write` (nur falls man später wieder externe Dispatches braucht), `pages: write`, `id-token: write`.
- `concurrency`: `group: enrich-translate`, `cancel-in-progress: false`. Zusätzlich für den `deploy`-Job: `concurrency: { group: pages, cancel-in-progress: false }` (verhindert gleichzeitige Pages-Deploys mit `deploy.yml` bzw. laufenden Restjobs).
- Secrets, die im Job als Env gebraucht werden: `KIMI_API_KEY` (Schritte 2+3), `HF_TOKEN` (DE-Synthese, Schritt 4 DE), `CLOUDFLARE_R2_TOKEN` (R2-Sync, Schritt 4). Keine Secrets in Dateien oder Logs schreiben.

### Job 1: `detect` (leicht, schnell – läuft immer)

Schritte:
1. `actions/checkout@v5` mit `ref: main`; `actions/setup-python@v6` mit `'3.12'`; `pip install pyyaml httpx tqdm`.
2. **Neue Artikel holen (nicht-destruktiv):**
   `python3 scripts/fetch.py --api-only --no-overwrite`
   Anschließend neu eingegangene Dateien unter `Archive/` committen und pushen:
   - `git config user.name "github-actions[bot]"` / `git config user.email "github-actions[bot]@users.noreply.github.com"`
   - `git add Archive/`
   - Wenn `! git diff --cached --quiet`: Commit `"Add new GalNet articles via fetch [skip ci]"` und Push-Loop (5 Versuche, `git pull --rebase --autostash -X theirs origin main && git push origin main`, bei Misserfolg `exit 1`).
   - Wichtig: Direkt danach im selben `detect`-Job kurz `git fetch origin main && git reset --hard origin/main` ausführen (nur im sauberen CI-Runner!), damit nachfolgende Checks exakt dem gepushten Stand entsprechen.
3. **Arbeitsprüfung (Python-Skriptblock in Bash, schreibt nach `$GITHUB_OUTPUT`):**
   Prüfe auf dem aktuellen Stand:
   - `pending_enrich_or_de`: Anzahl Artikel in `Archive/**/*.md`, die kein `summary` haben oder eines der 5 `REQUIRED_DE`-Felder leer haben (schneller Regex-/YAML-Check auf Frontmatter).
   - `pending_entities`: Anzahl Entity-Dateien in `Entities/*/*.md` (ohne `Arcs`), die ein nicht-leeres `bio` haben und kein `bio_de`. **Im reinen Steady-State klein; optional nur zählen für den direkten Follow-up-Lauf, nicht zum `has_work`-Trigger heranziehen**, solange der Backlog historisch schon 0 ist – vermeidet unnötiges Anlaufen für künftig neu entstehende reine Stubs ohne Artikelkontext. Entscheidung für Plan: **Entity-Zähler nur zur Information loggen; `has_work` wird aus `pending_enrich_or_de > 0` ODER neuen/aktualisierten Artikeln im Lauf ODER `arc_backfill_now == true` abgeleitet**, damit der Stundenlauf im Leerlauf garantiert nach Schritt 3 aussteigt.
   - `has_work`: `"true"`, wenn `pending_enrich_or_de > 0` oder `inputs.arc_backfill_now == true`, sonst `"false"`.
   - Ausgabe: `echo "has_work=$HAS_WORK" >> "$GITHUB_OUTPUT"` und Anzahlen per `echo` im Log ausgeben.
4. Bei `has_work == 'false'` endet Job 1 grün nach ~30–45 Sekunden; Jobs 2 und 3 werden übersprungen. Das ist der normale stündliche Leerlauf.

### Job 2: `process` (`needs: detect`, `if: ${{ !inputs.dry_run && needs.detect.outputs.has_work == 'true' }}`)

Schritte in genau dieser Reihenfolge:

1. `actions/checkout@v5` mit **`ref: main`** (holt inklusive aller im `detect`-Job frisch gepushten neuen `Archive/` Artikel den aktuellsten Stand) und `actions/setup-python@v6` (`'3.12'`).
2. `pip install pyyaml httpx requests ptts imageio-ffmpeg tqdm`
3. `Cache Phonon models` (`actions/cache@v5`, `path: ~/.cache/huggingface`, `key: phonon-models-v1`) – einziger `actions/cache`-Schritt im Workflow! **Keine MP3-Caches und keine Manifest-Caches mehr.**
4. **Enrich & Translate Artikel:**
   - Env: `KIMI_API_KEY`, `KIMI_MODEL: ${{ vars.KIMI_MODEL || 'k3.2-flash' }}`, `KIMI_WORKERS: '4'`, `KIMI_REASONING_EFFORT: 'low'`, `RUN_STATE_FILE: /tmp/llm_run_state.json`
   - Run: `python scripts/llm_enrich.py --max-articles "${{ inputs.max_articles || 50 }}"`
5. **Arc-Rückwärtsabgleich (Backfill für neue Arcs; Details in Abschnitt 4):**
   - Env: `KIMI_API_KEY`, `KIMI_MODEL`, `KIMI_RPM_LIMIT: '120'`, `RUN_STATE_FILE: /tmp/llm_run_state.json`
   - Run: `python scripts/llm_arc_backfill.py` (prüft neu erstellte Arcs aus diesem Lauf; wenn keine und `inputs.arc_backfill_now != true`, verlässt es das Skript sofort in <5 Sekunden ohne API-Aufruf).
6. **Entities & Arcs Follow-up:**
   - Env: `KIMI_API_KEY`, `KIMI_MODEL`, `KIMI_WORKERS: '4'`, `KIMI_ENTITY_BATCH: '8'`, `KIMI_RPM_LIMIT: '120'`, `RUN_STATE_FILE: /tmp/llm_run_state.json`
   - Run: `python scripts/llm_followup.py --max-entities "${{ inputs.entity_cap || 40 }}"`
7. **Audio Synthese nur für neue/fehlende Hash-Einträge (`--trust-manifest`):**
   - Env: `HF_TOKEN`, `MINUTES: ${{ inputs.audio_minutes || 10 }}`
   - Run:
     ```bash
     python3 scripts/generate_audio.py --lang en --trust-manifest --batch-size 0 --max-runtime $(( ${MINUTES:-10} * 60 ))
     python3 scripts/generate_audio.py --lang de --trust-manifest --batch-size 0 --max-runtime $(( ${MINUTES:-10} * 60 ))
     ```
     (Hinweis: Beide Skripte kehren bei leerer Queue sofort zurück, bevor Modell geladen oder `HF_TOKEN` geprüft wird. Wenn weder neue EN- noch DE-Audios fehlen, dauert dieser Schritt ~15 Sekunden und lädt kein Modell.)
8. **R2 Sync:**
   - Env: `CLOUDFLARE_R2_TOKEN`
   - Run:
     ```bash
     python3 scripts/sync_audio_to_r2.py --lang en
     python3 scripts/sync_audio_to_r2.py --lang de
     ```
     (`sync_audio_to_r2.py` listet R2 via API; lokale Ordner enthalten nur die in Schritt 7 neu erzeugten MP3s – R2-Bestand bleibt vollständig erhalten, hochgeladen wird nur Fehlendes/Geändertes.)
9. **Manifeste + Daten committen und pushen (robuster Merge ohne Unstaged-Rebase-Falle):**
   - Vor `reset` beide Manifeste und (falls verändert) `scripts/llm_usage_state.json` nicht vergessen: Für **Enrich-/Entity-/Arc-Änderungen** (aus Schritt 4–6) zuerst alle gewollten Dateien stagen und lokal committen:
     - `git add Archive/ Entities/ logs/ scripts/llm_usage_state.json` (fehlende `logs/` Pfade mit `[ -f logs/llm_errors.jsonl ] && git add logs/llm_errors.jsonl || true` bzw. `git add -A -- Archive/ Entities/ scripts/llm_usage_state.json` plus optional `logs/` falls Verzeichnis existiert – sicher per Bash-Bedingung).
     - Commit falls Diff: `"steady-state: enrich/translate + arc updates [skip ci]"` (lokal committet; noch nicht gepusht).
   - Audio-Manifeste separat sichern nach `/tmp/m_en.json` und `/tmp/m_de.json` (nur die frisch aus Schritt 7 geschriebenen Dateien!).
   - Push-Schleife (5 Versuche) nach dem bewährten Muster aus `audio-de-sprint.yml`:
     1. `git fetch origin main`
     2. Bei Merge-Commit-Konflikten: Für die lokalen Content-Commits zuerst `git pull --rebase --autostash -X theirs origin main` ausführen (prüfen, dass Exit 0; sonst `git rebase --abort` und Retry). **Achtung `git reset --hard` im selben Push-Block nicht zusammen mit ungepushten lokalen Content-Commits vermischen**, sonst gehen die lokalen Artikel-Commits vorher verloren!
     - **Deshalb klare, saubere Zwei-Phasen-Struktur für Schritt 9 statt Vermischung:**
       - **Teilschritt 9a (Inhalte pushen):** Zuerst `Archive/`, `Entities/`, `scripts/llm_usage_state.json` (und `logs/llm_errors.jsonl` falls vorhanden) mit normalem `git pull --rebase --autostash -X theirs origin main` + `git push origin main` in einer 5er-Retry-Schleife pushen und Erfolg prüfen (`exit 1` bei Misserfolg). Jetzt sind alle Inhalte sicher auf GitHub.
       - **Teilschritt 9b (Audio-Manifeste sichern, mergen und pushen):** Manifeste nach `/tmp` kopieren, danach in der Retry-Schleife `git fetch origin main` + `git reset --hard origin/main` (schadet jetzt nicht mehr, Inhalte sind schon auf GitHub!), Union-Merge `{**remote, **local}` für **beide** `audio_manifest.json` und `audio_manifest_de.json`, Dateien schreiben, `git add scripts/audio_manifest.json scripts/audio_manifest_de.json`, Commit `"Update audio manifests [skip ci]"` nur wenn `! git diff --cached --quiet`, `git push origin main` → bei Erfolg `pushed=1; break`; nach jedem fehlgeschlagenen Push Versuch die ggf. gemergten Dateien zurück nach `/tmp` kopieren. Am Ende `if [ "$pushed" -ne 1 ]; then exit 1; fi`.

### Job 3: `deploy` (`needs: process`, `if: ${{ needs.process.result == 'success' && !inputs.dry_run }}`)

Exakt das bewährte Build-und-Deploy-Muster aus dem bestehenden `deploy.yml` (Astro baut komplett statisch aus frischem Checkout; R2-Audio lädt der Client zur Laufzeit):

- Aufbau: Zwei Jobs (`build` mit `deploy` via `needs` oder im Unified-Workflow ein `deploy`-Job mit `upload-pages-artifact` + separater `deploy`-Job wie `deploy.yml` – **Referenz ist `.github/workflows/deploy.yml` Schritte 1:1 übernehmen**, mit `actions/checkout@v5` `ref: main`).
- Konkret Schritte im `build` (analog `deploy.yml`):
  1. `actions/checkout@v5` mit `ref: main` (liegt nach Push von 9a+9b auf dem finalen Inhalt inklusive neuer Manifeste).
  2. `actions/setup-node@v5` (`node-version: 22`), `pnpm/action-setup@v5` (`version: 10`), `actions/setup-python@v6` (`'3.12'`), `pip install pyyaml` (falls `build_graph.py` weitere stdlib-neutrale Pakete braucht: nichts Weiteres, `build_graph.py` nutzt nur `yaml`).
  3. `python3 scripts/build_graph.py` (baut `lore_graph.json` und `website/public/data/*` neu – liest die frisch gepushten `audio_manifest*.json` und setzt `has_audio` / `has_audio_de` korrekt).
  4. `cd website && pnpm install --frozen-lockfile && pnpm build` (bei Lockfile-Problemen wie in `deploy.yml` exakt das dort verwendete `pnpm install` übernehmen – vorher in `deploy.yml` nachschauen, welche Variante dort aktuell steht).
  5. `actions/upload-pages-artifact@v5` mit `path: website/dist`.
- `deploy` Job: `needs: build`, `concurrency: { group: pages, cancel-in-progress: false }`, `environment: { name: github-pages, url: ${{ steps.deployment.outputs.page_url }} }`, Step `id: deployment` mit `actions/deploy-pages@v5`.
- Der Unified-Workflow deployt hier direkt selbst und ruft **kein** `gh workflow run deploy.yml` auf. Dadurch kann es nicht vorkommen, dass ein Dispatch vor dem Push oder ein zweites Push-Event einen älteren Stand baut.

---

## 4. Neue und angepasste Python-Funktionen (Detail-Spezifikation)

### A. `scripts/generate_audio.py` – Flag `--trust-manifest`

1. Parser: `parser.add_argument("--trust-manifest", action="store_true", help="Skip items whose manifest hash matches (MP3 assumed on R2, do not require local file)")`.
2. In `build_queue` einen optionalen Parameter `trust_manifest: bool = False` ergänzen. Aktuelle Skip-Logik:
   - `if manifest.get(uuid) == text_hash and output_path.exists(): continue` → mit `trust_manifest=True` skippt die Bedingung schon bei `manifest.get(uuid) == text_hash` (ohne `and output_path.exists()`). Zähler `missing_files` soll in diesem Modus nicht künstlich `queue_refresh` erzeugen: Wenn `manifest.get(uuid) == text_hash` und `trust_manifest`, `continue` vor allen anderen Zweigen.
   - Rückwärtskompatibilität wahren: Ohne Flag (z. B. manuelle Runs anderer Skripte) bleibt das bisherige Verhalten mit `output_path.exists()` exakt erhalten.
3. `main()` ruft `build_queue(articles, manifest, audio_dir, cfg, voice, args.batch_size, trust_manifest=args.trust_manifest)` auf (Parameterliste von `build_queue` um optionalen Schlüssel `trust_manifest=False` am Ende erweitern, bestehende Positional-Argumente unverändert lassen).
4. `build_queue` weiterhin `queue_new + queue_refresh` sortiert zurückgeben; `new_count`-Ausgabe unverändert.

### B. `scripts/llm_enrich.py` – neue Arc-Slugs im State festhalten

Damit der Backfill weiß, welche Arcs **in diesem Lauf neu angelegt** wurden (statt heuristisch Datei-Zeiten zu raten):
- `create_arc` bleibt wie es ist; in `apply_fields` ist bereits `arc_to_create is not None` der exakte Indikator für eine neu angelegte Arc-Datei. Lass `apply_fields` zusätzlich einen Wert zurückgeben (bisher kein Returnwert → Aufruf in `_process_one` prüfen): Rückgabe z. B. `arc_id if arc_to_create is not None else None` (neu angelegter Arc-Slug oder `None`), während der Rückgabewert von `apply_fields` bisher nie ausgewertet wurde (vorher verifizieren via `grep -rn "apply_fields(" scripts/` – nur `llm_enrich.py` nutzt sie).
- In `_process_one`: `created_arc = apply_fields(path, fields)` und Ergebnis-Dict um `"new_arc": created_arc` ergänzen. In `main()` beim `record_result` für erfolgreiche Einträge im `processed`-Item `"new_arc": res.get("new_arc")` mitschreiben (oder zusätzlich Top-Level-Liste `"new_arcs"` in `write_state` pflegen – Top-Level-Liste `"new_arcs"` aus `processed` zusammengesammelt ist am einfachsten und robust: `new_arcs = sorted({p["new_arc"] for p in processed if p.get("new_arc")})` in `save_progress()` mit schreiben).
- Bestehende Tests/Mock-Tests für `apply_fields` ggf. an neuen Returnwert anpassen (bisher kein Repo-Testverzeichnis – Tests erfolgen inline per Python und werden nicht als Testdateien im Repo hinterlassen).

### C. `scripts/llm_followup.py` – `update_arc` chronologisch & Backfill-Arcs

1. **Chronologischer Phasen-Aufbau aus allen Artikeln des Arcs:**
   - In `update_arc` beim Scannen der Artikel nicht nur `count` zählen, sondern eine Liste `all_items = [(str(afm.get("date", "")), str(afm.get("title", "")))]` für jeden Artikel mit `afm.get("arc_id") == arc_id` sammeln.
   - `all_items.sort(key=lambda x: (x[0], x[1]))` (Datum `YYYY-MM-DD` als ISO-String sortierbar; Dubletten über `(date, title)` oder Titel-Dedup? Bestehendes Format war `f"{fm['title']} ({fm['date']})"` – exakt dieses Format behalten: `ordered_phases = []` und pro sortiertem Tupel `phase = f"{t} ({d})"`, falls `phase` noch nicht in `ordered_phases` enthalten anhängen).
   - `fm["phases"] = ordered_phases` (chronologisch sortiert und dedupliziert). `fm["article_count"] = len(all_items)` (bzw. `count` wie bisher).
   - Outcome-Regeneration: `should_gen_outcome = (not dry_run) and (bool(clean_phases) or force_outcome)` – dabei eine neue optionale Funktionsargument-Kennzahl `force_outcome: bool = False` hinzufügen (am Ende der Parameterliste, Default `False` damit bisherige Aufrufe unverändert laufen). Bei Backfill-Arcs mit neu hinzugefügten älteren Artikeln ist `force_outcome=True` wichtig, weil Vorläufer-Phasen den Gesamtkontext der Vorgeschichte ändern, obwohl `new_phases` aus neuen Artikeln leer sein könnte.
2. **Backfill-Arcs aus dem State mitnehmen:**
   - In `main()` State einmal laden (`state = json.load(...) if exists else {}`; `processed = state.get("processed", [])`; `backfill_arcs = state.get("backfill_arcs", {})` wobei `backfill_arcs` ein Dict `{arc_id: anzahl_neu_zugeordneter_altartikel}` ist).
   - Bestehendes `arcs`-Dict wie bisher aus `processed` befüllen. Für jeden `arc_id` in `backfill_arcs` mit `backfill_arcs[arc_id] > 0`: wenn `arc_id` schon in `arcs` vorhanden ist, diesen Schlüssel merken und beim `update_arc`-Aufruf `force_outcome=True` übergeben; wenn er noch nicht in `arcs` ist, auch in `arcs` aufnehmen (mit leerer Liste `arcs[arc_id] = []` – die Phasen werden ja neu aus dem Archiv berechnet, `update_arc` braucht `new_phases` nur für den Prompt-Kontext und die Outcome-Entscheidung!). Für `force_outcome=True` ist der Prompt in `update_arc` gut, wenn bei `new_phases` leer aber `force_outcome=True` als `new_phases`-Text zusätzlich `"Vollständige, chronologisch geordnete Arc-Artikelliste (inkl. rückwirkend ergänzter Vorläufer-Artikel):\n" + "\n".join(ordered_phases)` übergeben wird, damit das LLM das Gesamtbild für `outcome`/`outcome_de` bekommt (sonst würde das Modell mit leerer Änderungsliste nur alten Text wiederholen).
   - Rest der Funktion (`update_arc` Schreiben atomar, Validierung, Revert bei Fehler) unverändert lassen.

### D. Neues Skript `scripts/llm_arc_backfill.py` (Arc-Rückwärtsabgleich)

Verhalten und Schnittstellen:

- CLI-Args:
  - `--max-candidates` (int, Default `120` – maximale Anzahl geprüfter älterer Artikel pro Lauf)
  - `--batch-size` (int, Default `20` – Anzahl Artikel-Zusammenfassungen pro LLM-Call)
  - `--workers` (int, Default `4`)
  - `--target-arc` (str, optional – nur diesen neuen Arc prüfen)
  - `--dry-run` (Flag – berechnet Vorschläge, schreibt nichts auf Disk und schreibt kein `RUN_STATE_FILE`)
- Ablauf:
  1. State aus `RUN_STATE_FILE` (`/tmp/llm_run_state.json` im Workflow) lesen (falls Datei nicht existiert und `--target-arc` nicht gesetzt: sofort ohne Output-Mutation beenden). Neue Ziel-Arcs = alle `item.get("new_arc")` aus `state.get("processed", [])` wo `item.get("new_arc")` ein String ist (oder `state.get("new_arcs", [])` falls in `llm_enrich` so gespeichert – konsistent zu 4B implementieren und im Code auf EIN Format festlegen: **`state["new_arcs"]` Liste von Strings**). Wenn `inputs.arc_backfill_now` genutzt werden soll, optional `--include-existing-ongoing` oder Umgebungsvariable `ARC_BACKFILL_FORCE=1` anbieten, die stattdessen die neuesten 3 `Entities/Arcs/*.md` nach Datei-Mtime nimmt. Workflow-Step ruft `ARC_BACKFILL_FORCE="${{ inputs.arc_backfill_now && '1' || '0' }}"` übergeben.
  2. Für jeden Ziel-Arc `arc_id`:
     - `Entities/Arcs/<arc_id>.md` laden (`name`, `description`, `summary`, `outcome`, `start_date`).
     - Startdatum bestimmen: Das kleinste `date` unter allen Artikeln, die aktuell bereits `arc_id == arc_id` tragen (oder `start_date` falls größer; für Zeitfenster nicht nötig, da wir das jüngste Artikeldatum als Obergrenze nutzen: Artikel **vor** dem jüngsten zugeordneten Artikeldatum oder einfach die jüngsten `--max-candidates` Artikel mit leerem `arc_id` unabhängig von Arc-Date, da Titel/Summary-Match ohnehin explizit zur Arc-Beschreibung geprüft wird). Einfachste und robuste Regel: Kandidaten = alle Artikel in `Archive/**/*.md` mit gültigem Frontmatter, vorhandenem `uuid`, **leerem `arc_id` (`not fm.get("arc_id")`)**, nicht-leerem `summary`, sortiert nach `date` absteigend (neueste zuerst), begrenzt auf `--max-candidates`. So werden frühe Vorläufer-Artikel mit erwischt und Artikel mit bereits gesetztem `arc_id` sind zu 100 % geschützt.
     - Bündel von `batch_size` Kandidaten bilden. Prompt (mit `call_kimi` aus `llm_enrich.py` aufrufen, damit JSON-Mode, Retries, Pacer und QuotaGuard automatisch greifen):
       - Beschreibung des Ziel-Arcs (`name`, `description`, `summary`, `outcome`) als einzige Zielgeschichte.
       - Liste der Kandidaten als JSON-Objekt `{"<key>": {"date": ..., "title": ..., "summary": ...}}` mit Keys `"1".."n"`.
       - Anweisung: „Return JSON `{"match": ["1", "5"]}` containing ONLY keys of articles that unambiguously belong to this exact storyline (including direct prequels, build-up or origin events explicitly about the same people/factions and conflict). Be conservative: when in doubt, do not include a key. Return `{"match": []}` if none fit. Do not include keys for articles that belong to unrelated politics/conflicts.“
     - Rückgabe validieren: nur Strings, die in `payload.keys()` vorkommen. Parallelisierung über vorhandenes `run_parallel` aus `llm_followup.py` mit `workers` (StopIteration für QuotaGuard wird dort bereits sicher behandelt).
  3. Schreiben pro gematchtem Artikel:
     - Pfad aus `payload`/Kandidaten-Map rekonstruieren (nie blinden Pfad aus LLM-Antwort übernehmen – die Keys mappen serverseitig auf die lokalen `Path`-Objekte!).
     - Datei frisch einlesen, prüfen dass `arc_id` **immer noch leer** ist (sonst überspringen), Frontmatter `arc_id = arc_id_ziel` setzen, `yaml.safe_dump(..., allow_unicode=True, sort_keys=False, width=100)` + `atomic_write`, `yaml.safe_load` des geschriebenen Frontmatters verifizieren. Bei Ausnahme Originaltext per `atomic_write` zurückschreiben und Fehler per `log_error("llm_enrich", "arc_backfill_failed", ...)` melden.
  4. Erfolgreich zugeordnete Anzahl je Arc zählen. `RUN_STATE_FILE` über `write_state` aus `llm_enrich` mit `{"backfill_arcs": {arc_id: n_zugeordnet}}` updaten (funktioniert auch wenn `RUN_STATE_FILE` vorher nicht existierte, weil `write_state` sie anlegt und merged – aber nur im Nicht-Dry-Run und wenn mindestens 1 Zuordnung oder State bereits existiert). Wenn `--dry-run`: nur Kandidatenliste der Vorschläge pro Arc auf stdout drucken.

---

## 5. Alte Workflows und Backlog-Werkzeuge aufräumen

Nach erfolgreichem Abschluss der Audio-Backlog-Kette (Schritt 1 Gate erfüllt) im Cutover-Commit:

1. **Löschen:**
   - `.github/workflows/audio-de-sprint.yml` (hatte Selbst-Ankettung + 4h-Sicherheits-Cron `37 */4 * * *` – Löschen stoppt künftige Cron-Auslöser und entfernt den Eintrag aus der Actions-Liste; bereits laufende Runs gibt es laut Gate keine mehr).
   - `.github/workflows/audio-generation.yml` (ersetzt durch Unified-Workflow; beseitigt insbesondere seine Multi-GB-MP3-Cache-Last, das separate `pages`-Deployment und parallele Fetch-/Build-Läufe).
2. **Ersetzen:**
   - `.github/workflows/enrich-translate.yml` durch den Unified-Workflow aus Abschnitt 3 (Dateiname und Workflow-`name` exakt beibehalten: `name: Enrich & Translate (Kimi)`).
3. **Behalten:**
   - `.github/workflows/deploy.yml` (für manuelle Deploys und Nutzer-Code-Pushes bleibt es nützlich und aktiv – keine Änderung nötig).
   - `.github/workflows/full-bio-de.yml` und `scripts/translate_full_bios.py` (kein Schedule, nur manueller `workflow_dispatch` – nützliches Wartungswerkzeug für später angereicherte Volltexte). Keine Änderung nötig.
   - `scripts/llm_errors.py` (wird weiter vom Unified-Workflow für Logs/Step Summary genutzt oder kann optional zusätzlich eingebaut werden: Schritt `python3 scripts/llm_errors.py summary` mit `if: ${{ always() }}` und `continue-on-error: true` vor dem Commit/Push in Job 2 einbauen – empfohlen, weil die Step Summary im Stundenlauf dann künftig ebenfalls Fehler sofort sichtbar macht).

## 6. Externe Trigger (`:05` und `:07`) – Handhabung

Wir haben in der Actions-Liste regelmäßig gesehen:
- Stündliche `workflow_dispatch`-Starts für `Audio Generation` um ca. `:05:18 UTC` bzw. MEZ-Minute :05.
- Stündliche `workflow_dispatch`-Starts für `Enrich & Translate (Kimi)` um ca. Minute :07.

Behandlung beim Cutover:
- **`:07`-Trigger (`Enrich & Translate (Kimi)`):** Bleibt durch gleiche Datei und gleichen `name` **kompatibel**. Externe Einstellung muss dafür nicht geändert werden (kann aber gerne auf einen neuen Namen zeigen, falls der Nutzer ihn anpasst – wir behalten den Namen zur Null-Reibung bei).
- **`:05`-Trigger (`Audio Generation`):**
  - Da `audio-generation.yml` im Cutover gelöscht wird, schlägt ein externer API-Aufruf `gh workflow run audio-generation.yml` (oder Workflow-ID) danach schlicht mit „404 workflow not found“ fehl – er startet keine Jobs mehr und verändert keine Dateien. Es entsteht kein Schaden.
  - Für saubere Verhältnisse (keine Fehler im fremden Cron-Log) soll der Nutzer seinen externen `:05`-Trigger auf dem NAS/Server/PC deaktivieren oder auf den Unified-Workflow umleiten (falls umgeleitet, soll er ihn durch die Concurrency-Gruppe ohnehin zusätzlich zu :07 ausführen – **empfohlene Zielvorgabe an Nutzer: `:05`-Trigger einfach abschalten, `:07`-Trigger allein reicht stündlich**).
  - Im Abschlussbericht an den Nutzer diesen einen externen Punkt ausdrücklich hervorheben.

## 7. Dokumentations-Updates (Projektpflicht laut AGENTS.md)

Nach den Änderungen `AGENTS.md` aktualisieren (Achtung: kann lokal andere gleichzeitige Änderungen enthalten – Abschnitte punktgenau per String-Edit ändern, nie Datei blind überschreiben und lokal per `git add AGENTS.md` **nur** im isolierten Worktree ohne fremde lokale Änderungen committen; beachten dass `AGENTS.md` aktuell getrackt ist):
- Abschnitt 3/Struktur und Abschnitt 6b sowie 7 beschreiben künftig **einen Unified-Workflow** (`enrich-translate.yml` mit Jobs `detect` → `process` → `deploy`), beschreiben `--trust-manifest` in `generate_audio.py` (Manifest-Hash allein entscheidet im Normalbetrieb; MP3s liegen in R2), `scripts/llm_arc_backfill.py` (neue Arcs ziehen ältere passende Artikel mit leerem `arc_id` rückwirkend nach; `phases` chronologisch; `outcome`/`outcome_de` neu), Stimmen `Teddy` (EN) und `Mika` (DE) unverändert, und dass `audio-de-sprint.yml` + `audio-generation.yml` entfernt wurden.
- Ausdrücklich in `AGENTS.md` die `GITHUB_TOKEN`-Regel für Deploys (`on: push` wird durch `GITHUB_TOKEN` nicht ausgelöst → Unified-Workflow deployt selbst inline) sowie die Unzuverlässigkeit von GitHub-`schedule`-Crons auf diesem Repo festhalten.

---

## 8. Tests vor dem Commit / Push (alle offline, ohne `KIMI_API_KEY` und ohne Audio-Synthese)

Alle Tests in einem temporären Verzeichnis (`tempfile.TemporaryDirectory()`) durchführen, mit Monkeypatching von `ROOT`, `ARCHIVE`, `USAGE_FILE`, `ERROR_LOG` etc. Keine Testdateien im Repo anlegen.

1. **Statische Checks:**
   - `python3 -m py_compile scripts/generate_audio.py scripts/llm_enrich.py scripts/llm_followup.py scripts/llm_arc_backfill.py`
   - Alle `.github/workflows/*.yml` mit `yaml.safe_load` parsen; für jeden `run`-Block aller modifizierten/neuen Workflows `subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)` mit Exit-Code 0 prüfen (besonders wichtig für die Python-Heredocs `python3 - <<'EOF'` mit korrekter YAML-Einrückung).
2. **`build_queue(..., trust_manifest=True)`:**
   - Fixture: Artikel A hat passenden Hash im Manifest, aber lokale MP3 fehlt → mit `trust_manifest=True` landet A **nicht** in `queue`; ohne Flag landet A in `queue`. Artikel B ohne Manifest-Eintrag landet in `queue_new` vor Hash-Refresh-Items.
3. **`generate_audio.py` Laufverhalten ohne MP3-Cache:**
   - Prüfen, dass `audio_remaining.py` unverändert `{"de": 0, "en": 0}` liefert und `generate_audio.py --trust-manifest` auf dem echten Repo im `--max-runtime`-Nicht-Start (bzw. Mock von `call_kimi`/`ptts` nicht nötig, wenn Queue leer: reines CLI `python3 scripts/generate_audio.py --lang en --trust-manifest --batch-size 0 --max-runtime 60` **nur lokal**? Achtung: lokales Ausführen von `generate_audio.py` ohne Queue kehrt vor `import ptts` (innerhalb `main` aber nach Queue-Check!) zurück – `import ptts` steht oben in `main` **vor** Queue-Check → lokal ohne `ptts` würde es scheitern! Für lokalen Test `ptts` nicht nötig halten: `import ptts` innerhalb `main` **erst direkt vor `ptts.set_num_threads(...)`** (also nach der `if not queue: return` Leer-Prüfung) platzieren statt direkt nach `def main():`! Das ist eine kleine, sichere Verbesserung: Dann kehrt ein leerer Lauf wirklich ohne installiertes `ptts`, `HF_TOKEN` oder `ffmpeg` sofort mit `Nothing to do` zurück und ist lokal testbar, ohne je Audio zu erzeugen. In Plan und Umsetzung genau so machen und mit Test verifizieren.)
4. **`llm_enrich` `new_arcs` im State:**
   - Temporäres Artikel-Fixture + Fake-`call_kimi`, das eine neue `arc_id` mit `arc_new` liefert → `apply_fields` legt Arc-Datei an, `main()`/`_process_one`-State enthält `new_arcs` mit dem neuen Slug.
5. **`llm_arc_backfill.py`:**
   - Fixture mit neuem Ziel-Arc, 4 alten Artikeln ohne `arc_id` (2 mit passender Summary für Vorläufer, 2 mit völlig anderem Thema) und 1 Artikel mit bereits gesetztem `arc_id` eines anderen Arcs:
     - Fake-`call_kimi` gibt nur die Keys der 2 passenden Artikel in `match` zurück, enthält zusätzlich testweise einen ungültigen Key `"99"` und einen Dateinamen-Versuch → nur die 2 echten, lokal gemappten Kandidaten-Pfade werden geändert; fremdes `arc_id` und `"99"` werden ignoriert; alle geänderten YAMLs parsen sauber.
     - `RUN_STATE_FILE` enthält danach `backfill_arcs` mit dem Zähler 2 für den Ziel-Arc.
     - Dry-Run ändert keine Datei und schreibt keinen State.
6. **`update_arc` mit chronologischen Phasen & `force_outcome=True`:**
   - Fake-`call_kimi` gibt `{"outcome": "...", "outcome_de": "..."}` zurück; Artikel mit Rückwirkungs-Phasen liegen unsortiert im Archiv-Fixture → geschriebene `phases` im Arc-File sind nach Datum aufsteigend sortiert, `article_count` stimmt, `force_outcome=True` ruft das Outcome-LLM auch auf wenn `new_phases` leer war (und der Prompt enthält die chronologische Gesamtliste).
7. **Repo-weiter Ist-Check vor Live-Schaltung:**
   - `python3 scripts/audio_remaining.py` → muss `{"de": 0, "en": 0}` liefern.

---

## 9. Live-Cutover, Verifikation und Rollback

### Schritt A: Cutover-Push (aus isoliertem Worktree auf Basis frischem `origin/main`)

1. Frischen Worktree anlegen: `git fetch origin` (lokal) und `git worktree add /tmp/ed-lore-cutover origin/main` – darin sind **keine** lokalen uncommitteten UI-Änderungen anderer Sessions.
2. Dort alle Änderungen aus Abschnitten 3–7 durchführen und Tests aus Abschnitt 8 laufen lassen.
3. Explizit nur die eigenen Dateien stagen:
   - `git add scripts/generate_audio.py scripts/llm_enrich.py scripts/llm_followup.py scripts/llm_arc_backfill.py .github/workflows/enrich-translate.yml AGENTS.md`
   - `git rm .github/workflows/audio-de-sprint.yml .github/workflows/audio-generation.yml`
   - Prüfen mit `git status -sb` im Worktree, dass keine fremden Dateien im Commit sind.
4. Commit ohne `[skip ci]`? **Bewusst MIT `[skip ci]` pushen**, damit der Code-Push nicht parallel zur noch laufenden alten Pipeline deployt. Danach sofort den Unified-Workflow per **`workflow_dispatch`** starten (`workflow_dispatch` ist für `GITHUB_TOKEN`/API-Trigger erlaubt und unabhängig von `on: push`):
   `gh workflow run "Enrich & Translate (Kimi)" --ref main`
   Danach den temporären Worktree wieder entfernen (`git worktree remove /tmp/ed-lore-cutover`).

### Schritt B: Den ersten Unified-Lauf Ende-zu-Ende beobachten

Run per `gh run watch <run_id> --exit-status` verfolgen. Danach prüfen:
1. Job-Reihenfolge `detect` → `process` → `deploy` gelaufen (falls inhaltlich nichts Neues anfiel, ist `process`/`deploy` via `if` übersprungen und `detect` hat in <60 s mit `has_work=false` geendet – beides ist ein korrektes Ergebnis!). Um die **volle Strecke auch im Leerlauf-Modus zu beweisen**, einen einmaligen Testlauf mit `arc_backfill_now=true` und kleinem `--max-articles` (falls `dry_run`/`arc_backfill_now` in `detect` `has_work` auf `true` setzt) starten: Dann laufen `process` und `deploy` sicher durch.
2. **Nach dem ersten echten Schreiblauf auf `origin/main` prüfen:**
   - `python3 scripts/audio_remaining.py` → **weiterhin exakt `{"de": 0, "en": 0}`** (beweist, dass keine alten Stimmen/Hashes neu in die Synthese gezogen wurden).
   - DE-Manifest hat weiterhin `2603` Einträge, EN-Manifest weiterhin `2634` Einträge (oder mehr falls echte neue GalNet-Artikel hinzukamen). Prüfen per Python auf `origin/main`.
   - Keine Bestandsartikel überschrieben durch `fetch.py` (`git diff` des Fetch-Commits zeigt ausschließlich `A` Added-Dateien in `Archive/`, keine `M` Modified an alten Artikeln – per `git show --name-status <fetch_commit>` prüfen).
   - `Deploy` Job des Unified-Workflows war `success` → Live-Webseite per `curl -sL https://kernicde.github.io/ed-lore/data/version.json` erreichbar und aktueller Build-Zeitstempel.
   - Actions-Liste nach einigen Stunden kontrollieren (`gh run list --limit 15`): Es tauchen keine `Audio DE Sprint` und keine `Audio Generation` Läufe mehr auf. (Falls externe `:05`-Dispatches weiterhin laufen und 404 liefern, tauchen diese in `gh run list` gar nicht auf, weil kein Workflow mehr existiert.)

### Schritt C: Optionales Nachräumen von GitHub-Actions-Caches

Erst **nach 1–2 erfolgreichen Live-Läufen** (oder wenn Nutzer explizit OK gibt):
- `gh cache list` ansehen (große `audio-cache-*` und `audio-de-cache-*` Einträge der alten Workflows – mehrere GB).
- Mit `gh cache delete <id>` diese alten MP3-Caches löschen (löscht ausschließlich GitHub-Actions-Caches; R2-Objekte und Repo-Dateien bleiben unberührt). Den Phonon-Modell-Cache (`phonon-models-v1`) **behalten** (wird vom Unified-Workflow weiter genutzt).

### Rollback-Plan (falls der erste Live-Lauf unerwartet Probleme macht)

- Cutover-Commit liegt als ein einzelner Commit auf `main` (SHA in Abschlussnotiz festhalten). Rückbau über neuen Worktree auf `origin/main` und `git revert <cutover_sha>` + `git push origin main` (statt löschen wieder hergestellt; keine Force-Pushes auf `main`).
- Weil wir den Cutover erst nach `de=0, en=0` ausführen und Audio-/Artikel-Manifeste durch Union-Merge geschützt sind, gehen beim Rollback keine fertigen Übersetzungen oder Audiodateien verloren.
- Bis zum erfolgreichen Abschluss des ersten Unified-Laufs (Schritt B) sollten `full-bio-de.yml` und lokale Skripte nicht gelöscht werden – sie bleiben als Referenz erhalten.

---

## 10. Ergebnis-Definition („Fertig“ heißt)

Der Plan gilt als vollständig ausgeführt, wenn:
1. `audio_remaining.py` weiterhin `{"de": 0, "en": 0}` liefert.
2. Nur noch `Enrich & Translate (Kimi)` als stündlicher Content-Workflow aktiv im Repo existiert (plus `deploy.yml` für Code-/manuelle Deploys und `full-bio-de.yml` manuell); `audio-de-sprint.yml` und `audio-generation.yml` sind gelöscht, es gibt keine Sprint- oder Haupt-Audio-Dauerläufe mehr.
3. Ein kompletter Unified-Testlauf Ende-zu-Ende (`detect` → `process` → `deploy` oder sauberer Leerlauf-Guard für `detect` sowie getesteter `process`/`deploy`-Pfad) `success` war und die Live-Webseite aktualisiert deployed wurde.
4. Neue Arcs im Live-Code nachweislich Alt-Artikel über den Backfill finden (per lokal getestetem Backfill-Skript und mindestens einem `--dry-run` / Testlauf mit Vorschlagsausgabe gegen einen realen jüngeren Arc aus `Entities/Arcs/` dokumentiert im Abschlussbericht).
5. Dem Nutzer im Abschluss die beiden externen Trigger-Punkte klar mitgegeben werden: **`:07`-Trigger funktioniert unverändert weiter, `:05`-Trigger für die gelöschte `Audio Generation` sollte einmal auf seinem externen System abgeschaltet werden.**
