"""Merge the dnd5eapi and Open5e SRD 5.1 snapshots into data/srd/cards.json and report their differences."""

import difflib
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CURATION = ROOT / "data" / "curation"
TRAPS = {
    "collapsing roof", "falling net", "fire breathing statue", "pits", "poison darts", "poison needle",
    "rolling sphere", "sphere of annihilation",
}
TEXT_MATCH = 0.97


def load(source, name):
    return json.loads((RAW / source / name).read_text(encoding="utf-8"))


def open5e(name):
    return [dict(row["fields"], pk=row["pk"]) for row in load("open5e", name)]


def base_name(name):
    name = re.sub(r"\s*\([^)]*\)", "", name)
    return re.sub(r",\s*\w+ form$", "", name, flags=re.I).strip()


def slug(name):
    return re.sub(r"[^a-z0-9+]+", "-", name.lower().replace("’", "").replace("'", "")).strip("-")


def key(name):
    return slug(base_name(name)).replace("-", " ")


def word_key(name):
    """Key that ignores word order, so "Crossbow, light" matches "Light crossbow"."""
    return " ".join(sorted(key(name).split()))


def text_of(value):
    if isinstance(value, list):
        return "\n\n".join(value)
    return (value or "").replace("\r\n", "\n")


def comparable(text):
    return re.findall(r"[a-z0-9]+", text.lower().replace("’", "'").replace("'", ""))


def similarity(first, second):
    return difflib.SequenceMatcher(None, comparable(first), comparable(second), autojunk=False).ratio()


def fact(label, value, visibility="player"):
    return {"label": label, "value": str(value), "visibility": visibility}


def section(text, visibility="player", heading=""):
    return {"heading": heading, "text": text, "visibility": visibility}


class Cards:
    """Cards keyed by id, plus the differences found while merging."""

    def __init__(self):
        self.cards = {}
        self.differences = []
        self.only_in = []

    def add(self, category, name, source, facts=(), body=()):
        identifier = f"{category}:{slug(base_name(name))}"
        card = self.cards.get(identifier)
        if card is None:
            card = {
                "id": identifier, "name": base_name(name), "category": category, "aliases": [], "risk": "distinctive",
                "trigger": True, "facts": list(facts), "body": [], "see_also": [], "sources": [source],
            }
            self.cards[identifier] = card
        elif source not in card["sources"]:
            card["sources"].append(source)
        for part in body:
            if part["text"] and part["text"] not in [existing["text"] for existing in card["body"]]:
                card["body"].append(part)
        return card

    def differ(self, card, label, first, second):
        if first != second:
            self.differences.append((card["id"], label, first, second))

    def differ_text(self, card, first, second):
        ratio = similarity(first, second)
        if ratio < TEXT_MATCH:
            self.differences.append((card["id"], "text", f"{ratio:.0%} similar", ""))


def casting(value):
    value = value.lower().replace("-", " ")
    value = re.sub(r"^1 ?(?=action|bonus|reaction)", "", value)
    return re.sub(r"[^a-z0-9]", "", value.split(",")[0]).rstrip("s")


def duration(value):
    value = value.lower().replace("up to ", "")
    return re.sub(r"[^a-z0-9]", "", value).rstrip("s")


def highlights(row):
    """The numbers a player reaches for first: damage or healing, saving throw and area."""
    found = []
    damage = row.get("damage") or []
    amounts = []
    for part in damage:
        table = part.get("damage_at_slot_level") or part.get("damage_at_character_level")
        if table:
            kind = part.get("damage_type", {}).get("name", "").lower()
            amounts.append(f"{next(iter(table.values()))} {kind}".strip())
    if amounts:
        found.append(("Damage", " + ".join(amounts)))
    healing = row.get("heal_at_slot_level")
    if healing:
        found.append(("Healing", next(iter(healing.values()))))
    save = row.get("dc")
    if save:
        half = ", half on success" if save.get("dc_success") == "half" else ""
        found.append(("Save", save["dc_type"]["name"] + half))
    area = row.get("area_of_effect")
    if area:
        shape = {"sphere": "radius sphere", "cylinder": "radius cylinder"}.get(area["type"], area["type"])
        found.append(("Area", f"{area['size']}-ft {shape}"))
    return [dict(fact(label, value), highlight=True) for label, value in found]


def spells(cards):
    other = {key(row["name"]): row for row in open5e("Spell.json")}
    for row in load("dnd5eapi", "5e-SRD-Spells.json"):
        components = ", ".join(row["components"])
        if row.get("material"):
            components += f" ({row['material']})"
        text = text_of(row["desc"])
        higher = text_of(row.get("higher_level"))
        faithful = other.get(key(row["name"]))
        if faithful and f"spell:{slug(base_name(row['name']))}" in corrections()["text_from_open5e"]:
            text = text_of(faithful["desc"])
            higher = text_of(faithful.get("higher_level"))
        card = cards.add("spell", row["name"], "dnd5eapi", [
            fact("Level", row["level"] or "Cantrip"),
            fact("School", row["school"]["name"]),
            fact("Casting time", row["casting_time"]),
            fact("Range", row["range"]),
            fact("Duration", ("Concentration, " if row["concentration"] else "") + row["duration"]),
            fact("Components", components),
            fact("Classes", ", ".join(item["name"] for item in row["classes"])),
            *highlights(row),
        ], [section(text), section(higher, heading="At higher levels")])
        match = other.pop(key(row["name"]), None)
        if not match:
            cards.only_in.append((card["id"], "dnd5eapi"))
            continue
        card["sources"].append("open5e")
        cards.differ(card, "level", row["level"], match["level"])
        cards.differ(card, "school", row["school"]["name"].lower(), str(match["school"]).split("_")[-1].lower())
        cards.differ(card, "concentration", row["concentration"], match["concentration"])
        cards.differ(card, "ritual", row["ritual"], match["ritual"])
        cards.differ(card, "casting time", casting(row["casting_time"]), casting(match["casting_time"]))
        cards.differ(card, "duration", duration(row["duration"]), duration(match["duration"]))
        cards.differ_text(card, text, text_of(match["desc"]))
    for match in other.values():
        card = cards.add("spell", match["name"], "open5e", body=[section(text_of(match["desc"]))])
        cards.only_in.append((card["id"], "open5e"))


def named_blocks(rows):
    return "\n\n".join(f"**{row['name']}.** {row.get('desc', '')}" for row in rows or [])


def monsters(cards):
    other = {key(row["name"]): row for row in open5e("Creature.json")}
    for row in load("dnd5eapi", "5e-SRD-Monsters.json"):
        speeds = row["speed"]
        movement = [mode for mode, value in speeds.items() if mode != "hover" and not str(value).startswith("0 ")]
        speed_text = ", ".join(
            f"{mode} {value}" + (" (hover)" if mode == "fly" and speeds.get("hover") else "")
            for mode, value in speeds.items() if mode != "hover"
        )
        armor = row["armor_class"][0]["value"]
        abilities = ", ".join(
            f"{name[:3].upper()} {row[name]}"
            for name in ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
        )
        resistances = "; ".join(
            f"{label}: {', '.join(row[field])}"
            for label, field in (
                ("Vulnerable", "damage_vulnerabilities"), ("Resists", "damage_resistances"),
                ("Immune", "damage_immunities"),
            )
            if row[field]
        )
        form = re.search(r",\s*(\w+ form)$", row["name"], flags=re.I)
        suffix = f" ({form.group(1).lower()})" if form else ""
        stats = f"Armor class {armor}; hit points {row['hit_points']}; speed {speed_text}; {abilities}"
        if form:
            stats = f"{form.group(1).capitalize()}: {stats}"
        card = cards.add("monster", row["name"], "dnd5eapi", [
            fact("Size", row["size"]),
            fact("Type", row["type"]),
            fact("Movement", ", ".join(movement)),
            fact("Armor class", armor, "dm"),
            fact("Hit points", f"{row['hit_points']} ({row.get('hit_points_roll', row['hit_dice'])})", "dm"),
            fact("Speed", speed_text, "dm"),
            fact("Abilities", abilities, "dm"),
            fact("Challenge", f"{row['challenge_rating']} ({row['xp']} XP)", "dm"),
            fact("Alignment", row["alignment"], "dm"),
            fact("Senses", ", ".join(f"{name.replace('_', ' ')} {value}" for name, value in row["senses"].items()), "dm"),
            fact("Languages", row.get("languages") or "None", "dm"),
        ] + ([fact("Damage defenses", resistances, "dm")] if resistances else [])
          + ([fact("Condition immunities", ", ".join(item["name"] for item in row["condition_immunities"]), "dm")]
             if row["condition_immunities"] else []), [
            section(stats if form else "", "dm", f"Stats{suffix}"),
            section(named_blocks(row.get("special_abilities")), "dm", f"Traits{suffix}"),
            section(named_blocks(row.get("actions")), "dm", f"Actions{suffix}"),
            section(named_blocks(row.get("reactions")), "dm", f"Reactions{suffix}"),
            section(named_blocks(row.get("legendary_actions")), "dm", f"Legendary actions{suffix}"),
        ])
        for item in card["facts"]:
            if item["label"] == "Movement":
                item["value"] = ", ".join(dict.fromkeys(item["value"].split(", ") + movement))
        match = other.pop(key(row["name"]), None)
        if not match:
            cards.only_in.append((card["id"], "dnd5eapi"))
            continue
        card["sources"].append("open5e")
        if form:
            continue
        cards.differ(card, "size", row["size"].lower(), str(match["size"]).lower())
        cards.differ(card, "type", row["type"].lower().split()[-1].rstrip("s") if "swarm" in row["type"] else row["type"].lower(), str(match["type"]).split("_")[-1].lower())
        cards.differ(card, "armor class", armor, match["armor_class"])
        cards.differ(card, "hit points", row["hit_points"], match["hit_points"])
        cards.differ(card, "challenge", float(row["challenge_rating"]), float(match["challenge_rating"]))
        for mode in ("walk", "fly", "swim", "climb", "burrow"):
            first = float(speeds[mode].split()[0]) if mode in speeds else 0.0
            cards.differ(card, f"{mode} speed", first, float(match.get(mode) or 0))
    known = {key(card["name"]) for card in cards.cards.values() if card["category"] == "monster"}
    for match in other.values():
        if key(match["name"]) in known:
            continue
        card = cards.add("monster", match["name"], "open5e", [
            fact("Size", match["size"]), fact("Type", str(match["type"]).split("_")[-1]),
        ])
        cards.only_in.append((card["id"], "open5e"))


def conditions(cards):
    other = {key(row["describes"]): row for row in open5e("ConditionDescription.json")}
    for row in load("dnd5eapi", "5e-SRD-Conditions.json"):
        text = text_of(row["desc"]).replace("\n\n- ", "\n- ")
        card = cards.add("condition", row["name"], "dnd5eapi", body=[section(text)])
        match = other.pop(key(row["name"]), None)
        if match:
            card["sources"].append("open5e")
            cards.differ_text(card, text, text_of(match["desc"]))


def magic_items(cards):
    other = {}
    for row in open5e("MagicItem.json"):
        other.setdefault(key(row["name"]), row)
    for row in load("dnd5eapi", "5e-SRD-Magic-Items.json"):
        lines = row["desc"]
        attunement = "requires attunement" in lines[0].lower()
        text = text_of(lines[1:])
        card = cards.add("magic_item", row["name"], "dnd5eapi", [
            fact("Type", row["equipment_category"]["name"]),
            fact("Rarity", row["rarity"]["name"], "identified"),
            fact("Attunement", "Required" if attunement else "Not required", "identified"),
        ], [section(text, "identified")])
        match = other.pop(key(row["name"]), None)
        if not match:
            cards.only_in.append((card["id"], "dnd5eapi"))
            continue
        card["sources"].append("open5e")
        cards.differ(card, "attunement", attunement, match["requires_attunement"])
        cards.differ_text(card, text, text_of(match["desc"]))
    mundane = {key(row["name"]) for row in open5e("Item.json")}
    for name, match in other.items():
        if name in mundane or word_key(name) in {word_key(item) for item in mundane}:
            continue
        card = cards.add("magic_item", match["name"], "open5e", [
            fact("Rarity", match["rarity"], "identified"),
        ], [section(text_of(match["desc"]), "identified")])
        cards.only_in.append((card["id"], "open5e"))


def equipment(cards):
    other = {word_key(row["name"]): row for row in open5e("Item.json")}
    for row in load("dnd5eapi", "5e-SRD-Equipment.json"):
        facts = [fact("Cost", f"{row['cost']['quantity']} {row['cost']['unit']}")]
        if row.get("damage"):
            facts.append(fact("Damage", f"{row['damage']['damage_dice']} {row['damage']['damage_type']['name']}"))
        if row.get("weight"):
            facts.append(fact("Weight", f"{row['weight']} lb"))
        match = other.pop(word_key(row["name"]), None)
        card = cards.add("equipment", row["name"], "dnd5eapi", facts, [section(text_of(row.get("desc")))])
        if match:
            card["sources"].append("open5e")
        else:
            cards.only_in.append((card["id"], "dnd5eapi"))
    for match in other.values():
        card = cards.add("equipment", match["name"], "open5e", body=[section(text_of(match.get("desc")))])
        cards.only_in.append((card["id"], "open5e"))


def features(cards):
    for row in load("dnd5eapi", "5e-SRD-Features.json"):
        name = base_name(row["name"])
        if name == "Ability Score Improvement" or name.lower().endswith(" feature"):
            continue
        heading = f"{row['class']['name']} {row['level']}"
        cards.add("feature", name, "dnd5eapi", body=[section(text_of(row["desc"]), heading=heading)])
    for row in load("dnd5eapi", "5e-SRD-Traits.json"):
        cards.add("feature", row["name"], "dnd5eapi", body=[section(text_of(row["desc"]), heading="Racial trait")])


def rules(cards):
    rulesets = {row["pk"]: row["name"] for row in open5e("RuleSet.json")}
    for row in open5e("Rule.json"):
        trap = key(row["name"]) in TRAPS
        visibility = "dm" if trap else "player"
        part = section(text_of(row["desc"]), visibility, rulesets.get(row["ruleset"], ""))
        cards.add("trap" if trap else "rule", row["name"], "open5e", body=[part])


def read_list(name):
    lines = (CURATION / name).read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


def corrections():
    """Fixes checked by hand against the official SRD 5.1 document."""
    return json.loads((CURATION / "corrections.json").read_text(encoding="utf-8"))


def correct(cards):
    fixes = corrections()
    for identifier in fixes["not_in_srd"]:
        del cards.cards[identifier]
    cards.only_in = [row for row in cards.only_in if row[0] not in fixes["not_in_srd"]]
    for identifier, values in fixes["facts"].items():
        card = cards.cards[identifier]
        by_label = {item["label"]: item for item in card["facts"]}
        for label, value in values.items():
            by_label[label]["value"] = value
    for identifier, pairs in fixes["replacements"].items():
        for old, new in pairs:
            parts = [part for part in cards.cards[identifier]["body"] if old in part["text"]]
            if not parts:
                raise SystemExit(f"corrections.json: '{old}' is no longer in {identifier}")
            for part in parts:
                part["text"] = part["text"].replace(old, new)


def word_list(name):
    return sorted({word for line in read_list(name) for word in line.split()})


def default_aliases(card):
    """Spoken forms that differ from the printed name."""
    name = card["name"]
    found = []
    if "/" in name:
        found += name.split("/")
    if ", " in name and card["category"] in ("equipment", "monster"):
        head, _, tail = name.partition(", ")
        found.append(f"{tail} {head}")
    plus = re.match(r"(.+?), (\+1.*)$", name)
    if plus:
        found += [f"+{number} {plus.group(1)}" for number in re.findall(r"\+(\d)", plus.group(2))]
    dragon = re.match(r"(?:Adult|Ancient|Young) (\w+) Dragon$|(\w+) Dragon Wyrmling$", name)
    if dragon:
        found.append(f"{dragon.group(1) or dragon.group(2)} Dragon")
    return found


def curate(cards):
    common = set()
    for line in read_list("common_words.txt"):
        common.update(line.split())
    silent = set(read_list("no_trigger.txt"))
    for card in cards.cards.values():
        if card["category"] in ("rule", "equipment") and card["name"].isalpha() and card["name"] != "Grappling":
            common.add(card["name"].lower())
    for card in cards.cards.values():
        card["aliases"] = default_aliases(card)
        card["trigger"] = card["name"] not in silent
        if card["name"].lower() in common:
            card["risk"] = "common"
    for name in ("aliases.json", "mishearings.json"):
        for alias, identifiers in json.loads((CURATION / name).read_text(encoding="utf-8")).items():
            for identifier in identifiers:
                if identifier not in cards.cards:
                    raise SystemExit(f"{name}: unknown card {identifier} for '{alias}'")
                cards.cards[identifier]["aliases"].append(alias)
    return sorted(common)


def link(cards):
    """Link each card to the conditions and distinctive spells and monsters its text names."""
    targets = [
        card for card in cards.cards.values()
        if card["category"] == "condition"
        or (card["category"] in ("spell", "monster") and card["risk"] == "distinctive")
    ]
    patterns = [(card["id"], re.compile(rf"\b{re.escape(card['name'].lower())}\b")) for card in targets]
    for card in cards.cards.values():
        text = " ".join(part["text"] for part in card["body"]).lower()
        card["see_also"] = sorted(
            identifier for identifier, pattern in patterns if identifier != card["id"] and pattern.search(text)
        )
    for first, second in json.loads((CURATION / "see_also.json").read_text(encoding="utf-8")):
        for source, target in ((first, second), (second, first)):
            links = cards.cards[source]["see_also"]
            if target not in links:
                links.append(target)


def report(cards):
    lines = [
        "# Source differences", "",
        "Cards use the dnd5eapi value (Open5e for rules). Review each row once.", "",
        f"## Values that differ ({len(cards.differences)})", "",
        "| Card | Field | dnd5eapi | Open5e |", "|---|---|---|---|",
    ]
    lines += [f"| {card} | {label} | {first} | {second} |" for card, label, first, second in sorted(
        cards.differences, key=lambda row: (row[1], row[0]))]
    lines += ["", f"## Cards in only one source ({len(cards.only_in)})", "", "| Card | Source |", "|---|---|"]
    lines += [f"| {card} | {source} |" for card, source in sorted(cards.only_in)]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "source-differences.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    cards = Cards()
    for build in (spells, monsters, conditions, magic_items, equipment, features, rules):
        build(cards)
    correct(cards)
    common = curate(cards)
    link(cards)
    report(cards)
    data = {
        "common_words": common,
        "cue_only_words": word_list("cue_only.txt"),
        "ordinary_words": word_list("ordinary_words.txt"),
        "cards": sorted(cards.cards.values(), key=lambda card: card["id"]),
    }
    output = ROOT / "data" / "srd" / "cards.json"
    output.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = {}
    for card in data["cards"]:
        counts[card["category"]] = counts.get(card["category"], 0) + 1
    print(counts, "total", len(data["cards"]))
    by_field = {}
    for _, label, _, _ in cards.differences:
        by_field[label] = by_field.get(label, 0) + 1
    print("differences", by_field)
    print("only in one source", len(cards.only_in))


if __name__ == "__main__":
    main()
