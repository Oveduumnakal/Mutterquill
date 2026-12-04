"""Party characters, entered by hand: their spells and features are favored, and cards show who has them.

A character is shared as a small zip holding manifest.json and character.json. It is data only.
"""

import dataclasses
import json
import pathlib
import re
import zipfile

from mutterquill import files
from mutterquill.custom import SAFE_ID
from mutterquill.matcher import SRD_RANK
from mutterquill.text import tokenize

MAX_FILE_BYTES = 256 * 1024
MAX_ENTRIES_PER_LIST = 500
_KINDS = {"spells": ("spell",), "features": ("feature",), "equipment": ("magic_item", "equipment")}
_STUB_CATEGORY = {"spells": "spell", "features": "feature"}
_FAVORED = ("spells", "features")
_STUB_TEXT = "Not in the SRD, so there is no rules text. Use “Duplicate and edit” to add your own."


class CharacterError(ValueError):
    """A character or character file is not acceptable."""


@dataclasses.dataclass
class Character:
    """One player character. mine marks the character of this copy's owner."""

    uid: str
    name: str
    class_name: str = ""
    level: int = 1
    race: str = ""
    spells: list = dataclasses.field(default_factory=list)
    features: list = dataclasses.field(default_factory=list)
    equipment: list = dataclasses.field(default_factory=list)
    mine: bool = False

    def __post_init__(self):
        if not isinstance(self.uid, str) or not SAFE_ID.match(self.uid):
            raise CharacterError(f"bad character id: {self.uid!r}")
        for item in dataclasses.fields(self):
            if not isinstance(getattr(self, item.name), item.type):
                raise CharacterError(f"'{item.name}' has the wrong type")
        for name in _KINDS:
            values = getattr(self, name)
            if len(values) > MAX_ENTRIES_PER_LIST or not all(isinstance(value, str) for value in values):
                raise CharacterError(f"'{name}' must be a list of names")
        if not self.name.strip():
            raise CharacterError("a character needs a name")
        if not 1 <= self.level <= 20:
            raise CharacterError("level must be from 1 to 20")


def _folder(user_data):
    return pathlib.Path(user_data) / "party"


def load_all(user_data):
    """Every saved character. A damaged file is skipped, so it cannot stop the app."""
    found = []
    for path in sorted(_folder(user_data).glob("*.json")):
        try:
            found.append(Character(**json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError, TypeError):
            continue
    return found


def save(user_data, character):
    text = json.dumps(dataclasses.asdict(character), indent=2, ensure_ascii=False)
    files.write_text(_folder(user_data) / f"{character.uid}.json", text)


def remove(user_data, uid):
    if SAFE_ID.match(uid):
        (_folder(user_data) / f"{uid}.json").unlink(missing_ok=True)


def export_file(character, path):
    manifest = {"id": character.uid, "version": "1", "name": character.name, "type": "character"}
    shared = dataclasses.replace(character, mine=False)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("character.json", json.dumps(dataclasses.asdict(shared), ensure_ascii=False))


def import_file(path):
    """The Character in a file. It is never marked as this owner's own."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = sorted(entry.filename for entry in archive.infolist())
            if names != ["character.json", "manifest.json"]:
                raise CharacterError("that is not a character file")
            if any(entry.file_size > MAX_FILE_BYTES for entry in archive.infolist()):
                raise CharacterError("the character file is too large")
            data = json.loads(archive.read("character.json").decode("utf-8"))
        return dataclasses.replace(Character(**data), mine=False)
    except (
        zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeDecodeError, json.JSONDecodeError, TypeError, RuntimeError,
        EOFError,
    ) as error:
        raise CharacterError(f"not a usable character file: {error}") from error


def _key(name):
    return "".join(tokenize(name))


@dataclasses.dataclass
class Party:
    """What the characters add: favored card ids, who has each card, stub cards and identified items."""

    ids: set = dataclasses.field(default_factory=set)
    holders: dict = dataclasses.field(default_factory=dict)
    stubs: list = dataclasses.field(default_factory=list)
    identified: set = dataclasses.field(default_factory=set)
    unknown: dict = dataclasses.field(default_factory=dict)


def resolve(characters, cards):
    """Match each character's names to cards. Unknown spells and features become name-only stub cards."""
    by_name = {}
    for card in cards:
        for name in [card["name"], *card.get("aliases", [])]:
            by_name.setdefault((card["category"], _key(name)), set()).add(card["id"])
    found = Party()
    stubs = {}
    for character in characters:
        for kind, categories in _KINDS.items():
            for name in (value.strip() for value in getattr(character, kind)):
                if not _key(name):
                    continue
                ids = set().union(*(by_name.get((category, _key(name)), set()) for category in categories))
                if not ids:
                    found.unknown.setdefault(character.uid, []).append(name)
                    if kind not in _STUB_CATEGORY:
                        continue
                    ids = {_stub(stubs, _STUB_CATEGORY[kind], name)}
                if kind in _FAVORED:
                    found.ids |= ids - set(stubs)
                for identifier in ids:
                    holders = found.holders.setdefault(identifier, [])
                    if character.name not in holders:
                        holders.append(character.name)
                if kind == "equipment" and character.mine:
                    found.identified |= ids
    found.stubs = list(stubs.values())
    return found


def _stub(stubs, category, name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "entry"
    identifier = f"{category}:party/{slug}"
    stubs.setdefault(identifier, {
        "id": identifier, "name": name, "category": category, "aliases": [], "trigger": True, "facts": [],
        "body": [{"heading": "", "text": _STUB_TEXT, "visibility": "player"}], "see_also": [], "rank": SRD_RANK,
        "stub": True, "common": True,
    })
    return identifier
