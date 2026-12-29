#!/usr/bin/env python3
"""
generate_audio.py — Incremental TTS audio generation for GalNet articles.
Uses Gradium Phonon (ptts, local CPU inference) with Teddy (EN) and Mika (DE,
articles with body_de only). WAV output is encoded to MP3 via ffmpeg.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).parent.parent
ARCHIVE_DIR = BASE_DIR / "Archive"
COMMUNITY_DIR = BASE_DIR / "Community"
CHRONICLES_DIR = COMMUNITY_DIR / "chronicles"
AUDIO_DIR = BASE_DIR / "website" / "public" / "audio"
AUDIO_DIR_DE = BASE_DIR / "website" / "public" / "audio-de"
MANIFEST_PATH = BASE_DIR / "scripts" / "audio_manifest.json"
MANIFEST_DE_PATH = BASE_DIR / "scripts" / "audio_manifest_de.json"

# Per-language configuration. DE audio is generated from the `body_de`
# frontmatter field and stored in a parallel manifest/directory.
# DE uses phonon-40m-de (CC BY-NC 4.0, gated on Hugging Face -> HF_TOKEN required).
LANG_CONFIG = {
    "en": {
        "lang": "en",
        "model": "hf://gradium/phonon-31m-en",
        "quant": "q8_0",
        "voice": "Teddy",
        "manifest": MANIFEST_PATH,
        "audio_dir": AUDIO_DIR,
        "date_joiner": "on",
        "analysis_label": "AI analysis.",
        "player_impact_label": "Player impact:",
        "modern_impact_label": "Future impact:",
    },
    "de": {
        "lang": "de",
        "model": "hf://gradium/phonon-40m-de",
        "quant": "q8_0",
        "voice": "Mika",
        "manifest": MANIFEST_DE_PATH,
        "audio_dir": AUDIO_DIR_DE,
        "date_joiner": "vom",
        "analysis_label": "KI-Analyse.",
        "player_impact_label": "Auswirkung für Piloten:",
        "modern_impact_label": "Zukünftige Bedeutung:",
    },
}

AUDIO_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR_DE.mkdir(parents=True, exist_ok=True)


def parse_frontmatter(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None
    try:
        return yaml.safe_load(parts[1].strip()) or {}
    except yaml.YAMLError:
        return None


def extract_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return text
    parts = text.split("---", 2)
    return parts[2] if len(parts) >= 3 else ""


def sanitize_for_tts(text: str) -> str:
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    text = re.sub(r'__([^_]+)__', r'\1', text)
    text = re.sub(r'_([^_]+)_', r'\1', text)
    text = re.sub(r'^#+\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^---+\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'^[\*\-\+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\d+\.\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)', '', text)
    text = re.sub(r'\n+', '\n', text)
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\*\*Pilots Federation ALERT\*\*', 'Pilots Federation Alert.', text, flags=re.IGNORECASE)
    text = re.sub(r'\bALERT\b', 'Alert', text)
    text = text.replace(' & ', ' and ')
    text = text.replace('—', '-').replace('–', '-')
    text = text.replace('|', '').replace('~', '').replace('^', '')
    return text.strip()


MONTHS_DE = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]
MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def spoken_date(date: str, lang: str) -> str:
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', str(date).strip())
    if m and lang in ("de", "en"):
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            if lang == "de":
                return f"{day}. {MONTHS_DE[month - 1]} {year}"
            return f"{day} {MONTHS_EN[month - 1]} {year}"
    return str(date)


def build_tts_text(fm: dict, body: str, cfg: dict) -> str:
    title = (fm.get("title_de") if cfg["lang"] == "de" else None) or fm.get("title", "Untitled")
    date = spoken_date(fm.get("date", ""), cfg["lang"])
    arc_id = fm.get("arc_id")
    # DE runs prefer the translated *_de impact fields, falling back to EN
    impact_suffix = "_de" if cfg["lang"] == "de" else ""
    player_impact = fm.get(f"player_impact{impact_suffix}") or fm.get("player_impact", "")
    modern_impact = fm.get(f"modern_impact{impact_suffix}") or fm.get("modern_impact", "")

    clean_body = sanitize_for_tts(body)
    parts = [f"{title} {cfg['date_joiner']} {date}.", clean_body]

    outro_parts = []
    if arc_id:
        outro_parts.append(f"Arc: {arc_id.replace('-', ' ').title()}.")
    if player_impact:
        outro_parts.append(f"{cfg['player_impact_label']} {sanitize_for_tts(player_impact)}")
    if modern_impact:
        outro_parts.append(f"{cfg['modern_impact_label']} {sanitize_for_tts(modern_impact)}")

    if outro_parts:
        parts.append(cfg["analysis_label"] + " " + " ".join(outro_parts))

    tts_text = "\n\n".join(parts)

    if len(tts_text) > 4500:
        intro = f"{title} {cfg['date_joiner']} {date}."
        outro = cfg["analysis_label"] + " " + " ".join(outro_parts) if outro_parts else ""
        max_body = max(100, 4500 - len(intro) - len(outro) - 50)
        tts_text = f"{intro}\n\n{sanitize_for_tts(body)[:max_body]}\n\n{outro}".strip()

    return tts_text


def compute_hash(text: str, model: str, voice: str) -> str:
    return hashlib.sha256(f"{model}|{voice}|{text}".encode("utf-8")).hexdigest()[:16]


def find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def generate_one(tts: "ptts.TTS", text: str, output_path: Path, ffmpeg_bin: str) -> bool:
    wav_path = output_path.with_suffix(".tmp.wav")
    try:
        tts.save(str(wav_path), text)
        subprocess.run(
            [ffmpeg_bin, "-y", "-loglevel", "error", "-i", str(wav_path),
             "-codec:a", "libmp3lame", "-q:a", "4", str(output_path)],
            check=True,
        )
        return output_path.exists() and output_path.stat().st_size > 0
    except Exception as e:
        print(f"  ERROR {output_path.stem}: {e}", file=sys.stderr)
        # Remove partial/empty output so a failed run can't leave a
        # corrupt MP3 behind for the sync step to upload.
        for p in (output_path, wav_path):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        return False
    finally:
        if wav_path.exists():
            try:
                wav_path.unlink()
            except OSError:
                pass


def build_queue(articles, manifest, audio_dir, cfg, voice, batch_size=0, trust_manifest=False):
    queue_new = []
    queue_refresh = []
    missing_files = 0
    for uuid, fm, body in articles:
        tts_text = build_tts_text(fm, body, cfg)
        text_hash = compute_hash(tts_text, cfg["model"], voice)
        output_path = audio_dir / f"{uuid}.mp3"
        if manifest.get(uuid) == text_hash:
            if trust_manifest or output_path.exists():
                continue
            missing_files += 1
        item = (uuid, tts_text, output_path, text_hash)
        if uuid not in manifest:
            queue_new.append(item)
        else:
            queue_refresh.append(item)
    queue = queue_new + queue_refresh
    if batch_size > 0:
        queue = queue[:batch_size]
    return queue, missing_files


def main():
    parser = argparse.ArgumentParser(description="Generate TTS audio for GalNet articles")
    parser.add_argument("--lang", choices=["en", "de"], default="en",
                        help="Language to generate (de = articles with body_de only)")
    parser.add_argument("--batch-size", type=int, default=0, help="Max articles to generate (0 = all)")
    parser.add_argument("--sort", choices=["recent", "oldest"], default="recent", help="Process order")
    parser.add_argument("--threads", type=int, default=0,
                        help="CPU threads for Phonon (0 = all available cores)")
    parser.add_argument("--max-runtime", type=int, default=0, help="Max runtime in seconds (0 = no limit)")
    parser.add_argument("--trust-manifest", action="store_true",
                        help="Skip items whose manifest hash matches without requiring local MP3 files (MP3s already on R2)")
    args = parser.parse_args()

    cfg = LANG_CONFIG[args.lang]
    voice = cfg["voice"]
    manifest_path = cfg["manifest"]
    audio_dir = cfg["audio_dir"]

    manifest = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    articles = []
    for md_file in ARCHIVE_DIR.rglob("*.md"):
        fm = parse_frontmatter(md_file)
        if not fm or not fm.get("uuid"):
            continue
        if args.lang == "de":
            body_de = (fm.get("body_de") or "").strip()
            if not body_de:
                continue
            articles.append((fm.get("uuid"), fm, body_de))
        else:
            articles.append((fm.get("uuid"), fm, extract_body(md_file)))

    if CHRONICLES_DIR.exists():
        for md_file in CHRONICLES_DIR.rglob("*.md"):
            fm = parse_frontmatter(md_file)
            if not fm or not fm.get("uuid"):
                continue
            if args.lang == "de":
                body_de = (fm.get("body_de") or "").strip()
                if not body_de:
                    continue
                articles.append((fm.get("uuid"), fm, body_de))
            else:
                articles.append((fm.get("uuid"), fm, extract_body(md_file)))

    print(f"[{args.lang}] Found {len(articles)} articles. Manifest has {len(manifest)} entries.", flush=True)

    reverse = args.sort == "recent"
    articles.sort(key=lambda x: str(x[1].get("date", "")), reverse=reverse)

    queue, missing_files = build_queue(articles, manifest, audio_dir, cfg, voice, args.batch_size,
                                        trust_manifest=args.trust_manifest)
    new_count = sum(1 for item in queue if item[0] not in manifest)

    valid_uuids = {uuid for uuid, _, _ in articles}
    stale = [u for u in list(manifest.keys()) if u not in valid_uuids]
    removed_mp3s = 0
    for u in stale:
        del manifest[u]
        stale_mp3 = audio_dir / f"{u}.mp3"
        if stale_mp3.exists():
            stale_mp3.unlink()
            removed_mp3s += 1
    if stale:
        print(f"Removed {len(stale)} stale manifest entries for deleted articles")
        if removed_mp3s:
            print(f"  Also removed {removed_mp3s} stale MP3 files")
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"Need to generate: {len(queue)} articles (skipped {len(articles) - len(queue)}) — {new_count} new audio, {len(queue) - new_count} voice/hash refresh", flush=True)
    if missing_files:
        print(f"  ({missing_files} had manifest entries but missing MP3 files)")
    if not queue:
        print("Nothing to do — all audio up to date.")
        return

    if args.lang == "de" and not os.environ.get("HF_TOKEN"):
        print("HF_TOKEN is not set — phonon-40m-de is gated on Hugging Face. Skipping DE run.", file=sys.stderr, flush=True)
        return

    ffmpeg_bin = find_ffmpeg()
    if not ffmpeg_bin:
        print("ERROR: ffmpeg not found (install ffmpeg or imageio-ffmpeg). Aborting before TTS synthesis.", file=sys.stderr, flush=True)
        sys.exit(1)
    import ptts

    print(f"Using ffmpeg: {ffmpeg_bin}", flush=True)

    start_time = time.monotonic()
    ptts.set_num_threads(args.threads or (os.cpu_count() or 4))
    tts = ptts.TTS(cfg["model"], lang=cfg["lang"], voice=voice, quant=cfg["quant"])
    generated = failed = 0

    for i, (uuid, text, output_path, text_hash) in enumerate(queue, 1):
        if generate_one(tts, text, output_path, ffmpeg_bin):
            manifest[uuid] = text_hash
            generated += 1
        else:
            failed += 1

        if i % 10 == 0 or i == len(queue):
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            elapsed = time.monotonic() - start_time
            print(f"  Progress {i}/{len(queue)}: {generated} generated, {failed} failed "
                  f"({elapsed:.0f}s elapsed, {elapsed / i:.1f}s/article)", flush=True)

        if args.max_runtime > 0:
            elapsed = time.monotonic() - start_time
            if elapsed >= args.max_runtime:
                manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                remaining = len(queue) - (generated + failed)
                print(f"\nRuntime limit reached ({int(elapsed)}s). "
                      f"{remaining} articles remaining for next run.")
                break

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nDone: {generated} generated, {failed} failed")
    print(f"Audio files: {len(manifest)} in manifest, {len(list(audio_dir.glob('*.mp3')))} on disk")
    if generated == 0 and failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
