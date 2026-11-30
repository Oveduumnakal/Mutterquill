"""Custom cards: the Markdown file format, and turning a custom card into an engine card.

A card file is a block of "key: JSON value" lines between two "---" lines, then the Markdown body. Anything after
the DM_MARKER line is DM notes.
"""

import json
import re
from dataclasses import dataclass, field, fields

from mutterquill.matcher import SRD_RANK

DM_MARKER = "<!-- dm-notes -->"
TYPES = ("spell", "monster", "item", "rule", "npc", "note")
VISIBILITIES = ("everyone", "dm", "private")
SAFE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
_CATEGORY = {"item": "magic_item"}
_PLAYER_FACTS = {"monster": {"Size", "Type", "Movement"}, "npc": {"Size", "Type"}, "item": {"Type"}}
FACT_TEMPLATES = {
    "spell": ("Level", "School", "Casting time", "Range", "Duration", "Components"),
    "monster": ("Size", "Type", "Movement", "Armor class", "Hit points", "Speed", "Abilities", "Challenge"),
    "item": ("Type", "Rarity", "Attunement"),
    "rule": (),
    "npc": ("Size", "Type", "Armor class", "Hit points"),
    "note": (),
}


class CardError(ValueError):
    """A card file or card value is not acceptable."""


@dataclass
class CustomCard:
    """One user-made card."""

    uid: str
    title: str
    type: str = "note"
    triggers: list = field(default_factory=list)
    aliases: list = field(default_factory=list)
    visibility: str = "everyone"
    see_also: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    overrides: str = ""
    suppress_base: bool = False
    always_auto: bool = False
    licensed: bool = False
    source_book: str = ""
    page: str = ""
    image: str = ""
    priority: int = 0
    body: str = ""
    dm_notes: str = ""

    def __post_init__(self):
        if not isinstance(self.uid, str) or not SAFE_ID.match(self.uid):
            raise CardError(f"card id must be lowercase letters, digits and hyphens: {self.uid!r}")
        for item in fields(self):
            if not isinstance(getattr(self, item.name), item.type):
                raise CardError(f"{self.uid}: '{item.name}' must be of type {item.type.__name__}")
        for name in ("triggers", "aliases", "see_also"):
            if not all(isinstance(value, str) for value in getattr(self, name)):
                raise CardError(f"{self.uid}: '{name}' must hold text only")
        if not all(isinstance(key, str) and isinstance(value, str) for key, value in self.facts.items()):
            raise CardError(f"{self.uid}: 'facts' must map text to text")
        if not self.title.strip():
            raise CardError(f"{self.uid}: a card needs a title")
        if self.type not in TYPES:
            raise CardError(f"{self.uid}: unknown card type {self.type!r}")
        if self.visibility not in VISIBILITIES:
            raise CardError(f"{self.uid}: unknown visibility {self.visibility!r}")


def to_markdown(card):
    lines = ["---"]
    for item in fields(card):
        value = getattr(card, item.name)
        if item.name not in ("body", "dm_notes") and (value or item.name in ("uid", "title", "type", "visibility")):
            lines.append(f"{item.name}: {json.dumps(value, ensure_ascii=False)}")
    lines += ["---", card.body.strip()]
    if card.dm_notes.strip():
        lines += ["", DM_MARKER, card.dm_notes.strip()]
    return "\n".join(lines) + "\n"


def from_markdown(text):
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise CardError("a card file starts with a block between two --- lines")
    end = lines.index("---", 1)
    known = {item.name for item in fields(CustomCard)} - {"body", "dm_notes"}
    values = {}
    for line in lines[1:end]:
        name, separator, raw = line.partition(":")
        if not separator or name not in known:
            continue
        try:
            values[name] = json.loads(raw)
        except json.JSONDecodeError as error:
            raise CardError(f"'{name}' is not valid: {error}") from error
    if "uid" not in values or "title" not in values:
        raise CardError("a card needs a uid and a title")
    body, _, notes = "\n".join(lines[end + 1:]).partition(DM_MARKER)
    return CustomCard(**values, body=body.strip(), dm_notes=notes.strip())


def fact_visibility(card_type, label):
    """Same player and DM split as the SRD data."""
    if card_type in ("monster", "npc"):
        return "player" if label in _PLAYER_FACTS[card_type] else "dm"
    if card_type == "item":
        return "player" if label in _PLAYER_FACTS["item"] else "identified"
    return "player"


def to_engine_card(card, layer, rank):
    """The dictionary the matcher, engine and views work with. layer names where the card came from.

    A priority above zero puts a card ahead within its layer; below zero puts it after every other card, SRD
    included.
    """
    rank = rank - 0.001 * card.priority if card.priority >= 0 else SRD_RANK + 1
    category = _CATEGORY.get(card.type, card.type)
    body_visibility = "identified" if card.type == "item" else "player"
    body = [{"heading": "", "text": card.body, "visibility": body_visibility}] if card.body else []
    if card.dm_notes:
        body.append({"heading": "DM notes", "text": card.dm_notes, "visibility": "dm"})
    names = [name for name in card.triggers + card.aliases if name != card.title]
    return {
        "id": f"{category}:{layer}/{card.uid}",
        "name": card.title,
        "category": category,
        "aliases": names,
        "risk": "distinctive",
        "trigger": True,
        "facts": [
            {"label": label, "value": value, "visibility": fact_visibility(card.type, label)}
            for label, value in card.facts.items() if value
        ],
        "body": body,
        "see_also": list(card.see_also),
        "visibility": card.visibility,
        "always_auto": card.always_auto,
        "custom": True,
        "image": card.image,
        "rank": rank,
    }


def duplicate(srd_card, uid):
    """ "Duplicate and edit": a custom copy of any SRD card, set to override it."""
    card_type = {"magic_item": "item", "condition": "rule", "feature": "rule", "equipment": "item", "trap": "note"}
    category = srd_card["category"]

    def text(parts):
        return "\n\n".join(
            (f"### {part['heading']}\n\n" if part["heading"] else "") + part["text"] for part in parts
        )

    return CustomCard(
        uid=uid,
        title=srd_card["name"],
        type=card_type.get(category, category),
        aliases=list(srd_card.get("aliases", [])),
        see_also=list(srd_card.get("see_also", [])),
        facts={item["label"]: item["value"] for item in srd_card.get("facts", [])},
        overrides=srd_card["id"],
        body=text(part for part in srd_card.get("body", []) if part["visibility"] != "dm"),
        dm_notes=text(part for part in srd_card.get("body", []) if part["visibility"] == "dm"),
    )
