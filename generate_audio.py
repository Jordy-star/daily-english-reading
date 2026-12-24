#!/usr/bin/env python3
"""Generate per-sentence TTS audio + word timestamps for all lessons in data/.

Voice: en-US-AvaMultilingualNeural (American, chosen by user after A/B listening 2026-12-08).
Idempotent: existing mp3 files are skipped unless --force is passed.
"""
import asyncio
import json
import os
import sys

import edge_tts

VOICE = os.environ.get("TTS_VOICE", "en-US-AvaMultilingualNeural")
RATE = os.environ.get("TTS_RATE", "-8%")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FORCE = "--force" in sys.argv


async def synth(text, out_path):
    """Synthesize text to out_path; return word boundary list."""
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE, boundary="WordBoundary")
    words = []
    with open(out_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "text": chunk["text"],
                    "offset": round(chunk["offset"] / 1e7, 3),
                    "duration": round(chunk["duration"] / 1e7, 3),
                })
    return words


async def process_lesson(path):
    with open(path, encoding="utf-8") as f:
        lesson = json.load(f)
    lid = lesson["id"]
    audio_dir = os.path.join(DATA_DIR, "audio", lid)
    os.makedirs(audio_dir, exist_ok=True)

    idx = 0
    for para in lesson["paragraphs"]:
        for sent in para:
            idx += 1
            fname = f"s{idx:02d}.mp3"
            out = os.path.join(audio_dir, fname)
            sent["audio"] = f"audio/{lid}/{fname}"
            if FORCE or not os.path.exists(out) or "words" not in sent:
                sent["words"] = await synth(sent["en"], out)
                print(f"[{lid}] {fname}: {len(sent['words'])} words")
            await asyncio.sleep(0.3)

    # Vocabulary word pronunciations
    word_dir = os.path.join(DATA_DIR, "audio", lid, "words")
    os.makedirs(word_dir, exist_ok=True)
    for v in lesson.get("vocab", []):
        fname = v["word"].replace(" ", "_") + ".mp3"
        out = os.path.join(word_dir, fname)
        v["audio"] = f"audio/{lid}/words/{fname}"
        if FORCE or not os.path.exists(out):
            # A lone word can sound clipped; embed then it is still fine for tap-to-hear.
            await synth(v["word"] + ".", out)
            print(f"[{lid}] word {fname}")
        await asyncio.sleep(0.3)

    # Pattern example sentences
    for i, p in enumerate(lesson.get("patterns", []), 1):
        fname = f"pattern{i}.mp3"
        out = os.path.join(audio_dir, fname)
        p["audio"] = f"audio/{lid}/{fname}"
        if FORCE or not os.path.exists(out):
            await synth(p["example"], out)
            print(f"[{lid}] {fname}")
        await asyncio.sleep(0.3)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(lesson, f, ensure_ascii=False, indent=1)
    print(f"[{lid}] done, {idx} sentences")


async def main():
    lessons = sorted(
        os.path.join(DATA_DIR, n) for n in os.listdir(DATA_DIR)
        if n.startswith("lesson-") and n.endswith(".json")
    )
    for path in lessons:
        await process_lesson(path)


if __name__ == "__main__":
    asyncio.run(main())
