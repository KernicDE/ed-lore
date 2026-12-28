#!/usr/bin/env python3
"""Count remaining audio items whose manifest hash does not match current TTS hash.

Uses the exact same article eligibility rules as generate_audio.py (DE requires
non-empty body_de, EN includes all items with uuid) and compares manifest[uuid]
against compute_hash(build_tts_text(...), model, voice). Independent of local MP3
cache state, so it is stable for chain decisions.

Usage: python3 scripts/audio_remaining.py  -> prints JSON {"de": X, "en": Y}
"""

import json
import sys

from generate_audio import (
    ARCHIVE_DIR,
    CHRONICLES_DIR,
    LANG_CONFIG,
    build_tts_text,
    compute_hash,
    extract_body,
    parse_frontmatter,
)


def _articles_for_lang(lang: str):
    items = []
    for md_file in ARCHIVE_DIR.rglob("*.md"):
        fm = parse_frontmatter(md_file)
        if not fm or not fm.get("uuid"):
            continue
        if lang == "de":
            body_de = (fm.get("body_de") or "").strip()
            if not body_de:
                continue
            items.append((fm["uuid"], fm, body_de))
        else:
            items.append((fm["uuid"], fm, extract_body(md_file)))
    if CHRONICLES_DIR.exists():
        for md_file in CHRONICLES_DIR.rglob("*.md"):
            fm = parse_frontmatter(md_file)
            if not fm or not fm.get("uuid"):
                continue
            if lang == "de":
                body_de = (fm.get("body_de") or "").strip()
                if not body_de:
                    continue
                items.append((fm["uuid"], fm, body_de))
            else:
                items.append((fm["uuid"], fm, extract_body(md_file)))
    return items


def remaining_for_lang(lang: str) -> int:
    cfg = LANG_CONFIG[lang]
    manifest = {}
    if cfg["manifest"].exists():
        manifest = json.loads(cfg["manifest"].read_text(encoding="utf-8"))
    voice = cfg["voice"]
    count = 0
    for uuid, fm, body in _articles_for_lang(lang):
        text_hash = compute_hash(build_tts_text(fm, body, cfg), cfg["model"], voice)
        if manifest.get(uuid) != text_hash:
            count += 1
    return count


def main():
    print(json.dumps({"de": remaining_for_lang("de"), "en": remaining_for_lang("en")}))


if __name__ == "__main__":
    main()
