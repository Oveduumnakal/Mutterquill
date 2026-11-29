"""Play a typed session through the card engine. Nothing is saved.

Usage: python3 tools/replay.py [file] [--player]
Each line of the file is seconds, a tab, then what was said.
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mutterquill.engine import CardEngine, Settings  # noqa: E402
from mutterquill.matcher import Matcher  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", default=ROOT / "tests" / "transcripts" / "session.tsv")
    parser.add_argument("--player", action="store_true", help="run in player mode")
    options = parser.parse_args()
    data = json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8"))
    settings = Settings(mode="player" if options.player else "dm")
    table = CardEngine(data["cards"], Matcher.from_data(data), settings)

    def names(ids):
        return " + ".join(dict.fromkeys(table.cards[card]["name"] for card in ids))

    for line in pathlib.Path(options.file).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        seconds, _, sentence = line.partition("\t")
        before_open = [item.cards for item in table.open]
        before_tray = [item.cards for item in table.tray]
        table.hear(sentence, float(seconds))
        print(f"{float(seconds):>5.0f}s  {sentence}")
        for item in table.open:
            if item.cards not in before_open:
                state = "flashing tab" if item.flashing else "focused"
                print(f"        POPUP  {names(item.cards)} ({state})")
        for item in table.tray:
            if item.cards not in before_tray:
                print(f"        tray   {names(item.cards)} ({item.score:.2f})")


if __name__ == "__main__":
    main()
