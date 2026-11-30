"""Check data/srd/cards.json against the official SRD 5.1 document. Needs pdftotext (poppler).

Usage: python3 tools/check_srd.py path/to/SRD_CC_v5.1.pdf
The document is at https://media.wizards.com/2023/downloads/dnd/SRD_CC_v5.1.pdf and is not stored here.

It compares spell casting time, range, components and duration, monster armor class, hit points, speeds, challenge
and ability scores, and lists card text that mostly does not appear in the document. Monsters with several forms
are not compared.
"""

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = 403
SIZE = re.compile(r"^(Tiny|Small|Medium|Large|Huge|Gargantuan) ")
LEVEL = re.compile(r"^(\d+(st|nd|rd|th)-level \w+|\w+ cantrip)", re.I)
NEXT_LABEL = re.compile(r"^(Armor Class|Hit Points|Speed|STR|Casting Time|Range|Components|Duration)")
RENAMED = {"Drow": "Elf, Drow", "Deep Gnome": "Gnome, Deep (Svirfneblin)"}
SPELL_FIELDS = (
    ("Casting Time:", "Casting time"), ("Range:", "Range"), ("Duration:", "Duration"), ("Components:", "Components"),
)
LOW_COVERAGE = 0.5
SHINGLE = 5


def document_lines(pdf):
    """The text in reading order: each page's left column, then its right column."""
    parts = []
    for page in range(1, PAGES + 1):
        for left in ("0", "306"):
            made = subprocess.run(
                ["pdftotext", "-f", str(page), "-l", str(page), "-x", left, "-y", "0", "-W", "306", "-H", "792",
                 str(pdf), "-"], capture_output=True, check=True)
            parts.append(made.stdout.decode("utf-8"))
    lines = [re.sub(r"[\s ]+", " ", line).strip() for line in "\n".join(parts).split("\n")]
    return [
        re.sub("[-­‐‑]{2,}|[‐‑]", "-", line) for line in lines
        if line and line != "System Reference Document 5.1" and not line.isdigit()
    ]


def norm(value):
    value = value.lower().replace("’", "'").replace("−", "-").replace("–", "-").replace("—", "-")
    return re.sub(r"[^a-z0-9/+]", "", value)


def blocks(lines):
    """({name: stat block lines}, {name: spell lines})."""
    monsters, spells = {}, {}
    for i, line in enumerate(lines[:-3]):
        if SIZE.match(lines[i + 1]) and any(later.startswith("Armor Class") for later in lines[i + 2:i + 4]):
            block = []
            for later in lines[i + 1:i + 40]:
                block.append(later)
                if later.startswith("Challenge"):
                    break
            monsters[norm(line)] = block
        if LEVEL.match(lines[i + 1]):
            spells[norm(line)] = lines[i + 1:i + 14]
    return monsters, spells


def field(block, label):
    for i, line in enumerate(block):
        if line.startswith(label):
            value = line[len(label):].strip()
            for extra in block[i + 1:i + 4]:
                unfinished = label == "Speed" or value.count("(") > value.count(")")
                if NEXT_LABEL.match(extra) or not unfinished:
                    break
                value += " " + extra
            return value
    return None


def speeds(text):
    found = re.findall(r"(?:^|, )(?:(walk|fly|swim|climb|burrow) )?(\d+) ft", text)
    return {mode or "walk": int(number) for mode, number in found if int(number)}


def check_monster(card, facts, block):
    ac = re.match(r"\d+", field(block, "Armor Class") or "")
    if ac and facts.get("Armor class") != ac[0]:
        yield "Armor class", facts.get("Armor class"), ac[0]
    hit = re.match(r"(\d+) \(([^)]*)\)", field(block, "Hit Points") or "")
    if hit and norm(facts.get("Hit points", "")) != norm(f"{hit[1]} ({hit[2]})"):
        yield "Hit points", facts.get("Hit points"), f"{hit[1]} ({hit[2]})"
    speed = field(block, "Speed")
    if speed and speeds(speed) != speeds(facts.get("Speed", "")):
        yield "Speed", facts.get("Speed"), speed[:80]
    challenge = re.match(r"([\d/]+)", field(block, "Challenge") or "")
    if challenge:
        top, _, bottom = challenge[1].partition("/")
        if float(facts.get("Challenge", "-1").split()[0]) != int(top) / int(bottom or 1):
            yield "Challenge", facts.get("Challenge"), challenge[1]
    scored = " ".join(block).split("Hit Points", 1)[-1].split("Senses")[0].split("Speed", 1)[-1]
    official = re.findall(r"(\d+) ?\([+−\-–]?\d+\)", scored)[:6]
    mine = re.findall(r"[A-Z]{3} (\d+)", facts.get("Abilities", ""))
    if len(official) == 6 and mine != official:
        yield "Abilities", " ".join(mine), " ".join(official)


def check_spell(facts, block):
    for printed, label in SPELL_FIELDS:
        official = field(block, printed)
        mine = facts.get(label)
        if official is None or mine is None:
            continue
        if label in ("Components", "Casting time"):
            cut = "(" if label == "Components" else ","
            first, second = norm(mine.split(cut)[0]), norm(official.split(cut)[0])
        else:
            first, second = (norm(value).replace("upto", "").replace("one", "1") for value in (mine, official))
        if first != second:
            yield label, mine, official[:90]


def words(text):
    text = text.lower().replace("’", "").replace("'", "")
    return re.findall(r"[a-z0-9]+", text)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    lines = document_lines(sys.argv[1])
    monsters, spells = blocks(lines)
    source = words(" ".join(lines))
    known = {tuple(source[i:i + SHINGLE]) for i in range(len(source) - SHINGLE)}
    cards = json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8"))["cards"]
    problems, missing, unfamiliar, compared = [], [], [], 0
    for card in cards:
        facts = {item["label"]: item["value"] for item in card["facts"]}
        name = norm(RENAMED.get(card["name"], card["name"]))
        forms = any(part["heading"].startswith("Stats (") for part in card["body"])
        if card["category"] in ("monster", "spell") and not forms:
            block = (monsters if card["category"] == "monster" else spells).get(name)
            if block is None:
                missing.append(card["id"])
            else:
                compared += 1
                found = check_monster(card, facts, block) if card["category"] == "monster" else check_spell(facts, block)
                problems += [(card["id"], *row) for row in found]
        for part in card["body"]:
            mine = words(re.sub(r"[*#|>_`]", " ", part["text"]))
            shingles = [tuple(mine[i:i + SHINGLE]) for i in range(len(mine) - SHINGLE + 1)]
            if len(shingles) >= 10 and sum(item in known for item in shingles) / len(shingles) < LOW_COVERAGE:
                unfamiliar.append((card["id"], part["heading"]))
    print(f"compared {compared} spells and monsters")
    print(f"not found in the document: {len(missing)} {missing}")
    print(f"values that differ: {len(problems)}")
    for row in problems:
        print("  ", *row, sep=" | ")
    print(f"text sections mostly not in the document: {len(unfamiliar)}")
    for row in unfamiliar:
        print("  ", *row)


if __name__ == "__main__":
    main()
