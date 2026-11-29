"""Download the pinned SRD 5.1 source files into data/raw. Network use is for data preparation only."""

import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCES = {
    "dnd5eapi": (
        "https://raw.githubusercontent.com/5e-bits/5e-srd-api/68674b4a007fa6b682aed26c0ccb837689133a21/"
        "packages/5e-database/src/2014/en/",
        [
            "5e-SRD-Conditions.json",
            "5e-SRD-Equipment.json",
            "5e-SRD-Features.json",
            "5e-SRD-Magic-Items.json",
            "5e-SRD-Monsters.json",
            "5e-SRD-Rules.json",
            "5e-SRD-Spells.json",
            "5e-SRD-Traits.json",
        ],
    ),
    "open5e": (
        "https://raw.githubusercontent.com/open5e/open5e-api/7d21c969d9290259a04ab678addc6c758f4ffa03/"
        "data/v2/wizards-of-the-coast/srd-2014/",
        [
            "ClassFeature.json",
            "ConditionDescription.json",
            "Creature.json",
            "Document.json",
            "Item.json",
            "MagicItem.json",
            "Rule.json",
            "RuleSet.json",
            "Spell.json",
        ],
    ),
}


def main():
    for source, (base, names) in SOURCES.items():
        folder = ROOT / "data" / "raw" / source
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            with urllib.request.urlopen(base + name, timeout=60) as response:
                (folder / name).write_bytes(response.read())
            print(f"{source}/{name}")


if __name__ == "__main__":
    main()
