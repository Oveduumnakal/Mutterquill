"""Turn engine state into plain values for the screen. Uses no Qt, so it can be tested on its own."""

import re

from mutterquill.engine import POPUP

CATEGORY_NAMES = {
    "spell": "Spell", "condition": "Condition", "rule": "Rule", "feature": "Feature", "monster": "Monster",
    "magic_item": "Magic item", "equipment": "Equipment", "trap": "Trap", "npc": "NPC", "note": "Note",
}
_SUBTITLE_FACTS = {"spell": ("School", "Classes"), "monster": ("Size", "Type", "Alignment")}
_ORDINALS = {"1": "1st", "2": "2nd", "3": "3rd"}
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_TAG = re.compile(r"</?[a-zA-Z!][^>]*>")


def safe_markdown(text):
    """Card text may come from someone else's pack, so pictures by path and raw HTML are removed."""
    return _TAG.sub("", _IMAGE.sub("", text))


def badge(card, facts):
    label = CATEGORY_NAMES[card["category"]]
    if card["category"] == "spell" and "Level" in facts:
        level = facts["Level"]
        label += " · Cantrip" if level == "Cantrip" else f" · {_ORDINALS.get(level, level + 'th')} level"
    if card["category"] == "monster" and "Challenge" in facts:
        label += f" · CR {facts['Challenge'].split()[0]}"
    return label.upper()


def card_model(shown, custom=False):
    """shown is the result of CardEngine.show()."""
    facts = {item["label"]: item["value"] for item in shown["facts"]}
    category = shown["category"]
    in_subtitle = _SUBTITLE_FACTS.get(category, ())
    used = set(in_subtitle) | ({"Level"} if category == "spell" else set())
    highlighted = {item["label"] for item in shown["facts"] if item.get("highlight")}
    return {
        "id": shown["id"],
        "name": shown["name"],
        "category": "custom" if custom else category,
        "badge": ("CUSTOM · " if custom else "") + badge(shown, facts),
        "subtitle": " · ".join(facts[label] for label in in_subtitle if label in facts),
        "facts": [(key, value) for key, value in facts.items() if key not in used | highlighted],
        "highlights": [(key, value) for key, value in facts.items() if key in highlighted],
        "body": [(part["heading"], safe_markdown(part["text"])) for part in shown["body"]],
        "footer": "Custom card" if custom else "SRD 5.1 · CC-BY 4.0",
    }


_GLANCE = ("Damage", "Healing", "Save", "Area", "Armor class", "Hit points", "Speed", "Casting time", "Range")
COMPACT_FACTS = 4
COMPACT_CHARACTERS = 160


def compact_content(model):
    """(facts, text) for a small card: up to four key facts, or the start of the text when there are none."""
    available = dict(model["highlights"] + model["facts"])
    facts = [(name, available[name]) for name in _GLANCE if name in available][:COMPACT_FACTS]
    if facts or not model["body"]:
        return facts or model["facts"][:COMPACT_FACTS], ""
    text = model["body"][0][1]
    if len(text) > COMPACT_CHARACTERS:
        text = text[:COMPACT_CHARACTERS].rsplit(" ", 1)[0] + " …"
    return [], text


def hidden_note(card, shown, mode):
    """What to say when player mode left something out."""
    if mode != "player" or len(shown["body"]) == len(card.get("body", [])):
        return ""
    if card["category"] == "magic_item":
        return "Properties are hidden until the item is identified."
    return "Some details are hidden in player mode."


def tab_title(cards, ids):
    names = list(dict.fromkeys(cards[card]["name"] for card in ids))
    return names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}"


def reason(assessment):
    """One line saying why a term popped up or is only suggested."""
    parts = [f"heard “{assessment.heard}”"]
    if assessment.fuzzy_edits:
        parts.append("close match")
    if assessment.in_party:
        parts.append("in your party")
    if assessment.cue:
        parts.append("with a cue word")
    elif assessment.common and assessment.decision != POPUP:
        parts.append("no cue word")
    return ", ".join(parts)
