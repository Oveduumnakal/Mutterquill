"""Type sentences and see which cards match. Nothing is saved. Usage: python3 tools/try_matcher.py ["text"]"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mutterquill.matcher import Matcher  # noqa: E402


def main():
    matcher = Matcher.from_file(ROOT / "data" / "srd" / "cards.json")
    lines = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else sys.stdin
    for line in lines:
        for match in matcher.match(line):
            kind = "exact" if not match.distance else f"fuzzy {match.distance}"
            risk = ", common word" if match.common else ""
            print(f"{match.heard!r} -> {', '.join(match.card_ids)} ({kind}{risk})")


if __name__ == "__main__":
    main()
