"""Listen to the microphone and computer audio and print the cards that would pop up. Nothing is saved.

Usage: .venv/bin/python tools/listen.py [--download] [--model NAME] [--no-computer] [--no-mic] [--show-heard]
--download fetches the speech model once into models/. --show-heard prints what was recognized, for testing.
"""

import argparse
import dataclasses
import json
import pathlib
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mutterquill.engine import CardEngine  # noqa: E402
from mutterquill.matcher import Matcher  # noqa: E402
from mutterquill.speech import capture, engine, pipeline, setup_checks  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true", help="allow the one-time model download")
    parser.add_argument("--model", help="override the model chosen for this hardware")
    parser.add_argument("--no-mic", action="store_true")
    parser.add_argument("--no-computer", action="store_true")
    parser.add_argument("--show-heard", action="store_true", help="print recognized words on screen")
    options = parser.parse_args()

    data = json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8"))
    table = CardEngine(data["cards"], Matcher.from_data(data))
    hardware = engine.detect_hardware()
    if options.model:
        hardware = dataclasses.replace(hardware, model=options.model)
    if options.download and not setup_checks.SpeechSetup(ROOT / "models").is_downloaded(hardware.model):
        print(f"Downloading {hardware.model}...")
        setup_checks.download_model(ROOT / "models", hardware.model)
    print(f"Loading {hardware.model} on {hardware.graphics or 'the processor'}...")
    speech = engine.create(ROOT / "models", hardware)

    queue = pipeline.ChunkQueue()
    wanted = [(pipeline.MICROPHONE, options.no_mic), (pipeline.COMPUTER, options.no_computer)]
    captures = [capture.Capture(source, queue) for source, off in wanted if not off]

    def on_words(source, words):
        if options.show_heard:
            print(f"  [{source}] {' '.join(word.text for word in words)}")
        before_open = [item.cards for item in table.open]
        before_tray = [item.cards for item in table.tray]
        pipeline.hear_words(table, words, time.monotonic())
        for label, now, before in (("POPUP", table.open, before_open), ("tray ", table.tray, before_tray)):
            for item in now:
                if item.cards not in before:
                    print(f"{label} {' + '.join(dict.fromkeys(table.cards[card]['name'] for card in item.cards))}")

    def work():
        while pipeline.transcribe_next(queue, speech, on_words):
            pass

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    for recorder in captures:
        recorder.start()
    print("Listening. Press Ctrl+C to stop.")
    try:
        while all(recorder.error is None for recorder in captures):
            time.sleep(0.5)
        for recorder in captures:
            if recorder.error:
                print(f"{recorder.source} stopped: {recorder.error}")
    except KeyboardInterrupt:
        pass
    finally:
        for recorder in captures:
            recorder.stop()
        queue.close()


if __name__ == "__main__":
    main()
