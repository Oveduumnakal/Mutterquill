"""Time the speech models on this machine with computer-generated speech. No microphone is used.

Usage: .venv/bin/python tools/latency.py [--download] [model ...]
Generated voices say nothing about accuracy at a real table; the card column is a smoke test only.
"""

import argparse
import dataclasses
import json
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mutterquill.matcher import Matcher  # noqa: E402
from mutterquill.speech import engine  # noqa: E402

SENTENCES = [
    ("I cast fireball at the goblins", {"spell:fireball", "monster:goblin"}),
    ("The owlbear attacks you and tries to grapple", {"monster:owlbear", "condition:grappled"}),
    ("She casts magic missile", {"spell:magic-missile"}),
    ("That provokes an opportunity attack", {"rule:opportunity-attacks"}),
    ("I drink a potion of healing", {"magic_item:potion-of-healing"}),
    ("He casts eldritch blast and misty step", {"spell:eldritch-blast", "spell:misty-step"}),
    ("The gelatinous cube moves toward the paladin", {"monster:gelatinous-cube"}),
    ("I use my divine smite", {"feature:divine-smite"}),
]


def synthesize(folder):
    from faster_whisper.audio import decode_audio

    clips = []
    for number, (sentence, expected) in enumerate(SENTENCES):
        path = pathlib.Path(folder) / f"{number}.wav"
        subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", str(path), sentence], check=True)
        clips.append((decode_audio(str(path), sampling_rate=engine.SAMPLE_RATE), expected))
    return clips


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*", default=["tiny.en", "base.en", "small.en"])
    parser.add_argument("--download", action="store_true", help="allow downloading models into models/")
    options = parser.parse_args()
    matcher = Matcher.from_data(json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8")))
    with tempfile.TemporaryDirectory() as folder:
        clips = synthesize(folder)
    hardware = engine.detect_hardware()
    audio = sum(len(clip) for clip, _ in clips) / engine.SAMPLE_RATE
    print(f"{len(clips)} clips, {audio:.1f} s of audio, {hardware.device}, {hardware.threads} threads")
    print(f"{'model':10} {'load s':>7} {'mean s':>7} {'worst s':>8} {'cards':>7}")
    for name in options.models:
        start = time.perf_counter()
        speech = engine.FasterWhisperEngine(
            ROOT / "models", dataclasses.replace(hardware, model=name), options.download
        )
        loaded = time.perf_counter() - start
        times, found, total = [], 0, 0
        for clip, expected in clips:
            start = time.perf_counter()
            words = speech.transcribe(clip)
            times.append(time.perf_counter() - start)
            matches = matcher.match(" ".join(word.text for word in words))
            found += len(expected & {card for match in matches for card in match.card_ids})
            total += len(expected)
        print(f"{name:10} {loaded:7.1f} {sum(times) / len(times):7.2f} {max(times):8.2f} {found:>4}/{total}")


if __name__ == "__main__":
    main()
