"""Pack files: reading, installing, updating and exporting. Packs hold data only and are never executed.

A pack is a zip with manifest.json, cards/<uid>.md and media/<file>.
"""

import dataclasses
import json
import pathlib
import re
import shutil
import zipfile

from mutterquill.custom import SAFE_ID, CardError, CustomCard, from_markdown, to_markdown

PACK_TYPES = ("campaign", "character", "content")
MAX_ENTRIES = 2000
MAX_CARD_BYTES = 256 * 1024
MAX_MEDIA_BYTES = 5 * 1024 * 1024
MAX_PACK_BYTES = 100 * 1024 * 1024
LOCAL = "local"
NEW = "new"
MERGE = "merge"
COPYRIGHT_WARNING = "Imported book content is under copyright. Share it only if you have the right to."
IMAGE_NOTE = "This pack contains pictures. Make sure you may share them."
_CARD_NAME = re.compile(r"cards/([a-z0-9][a-z0-9-]{0,63})\.md\Z")
_MEDIA_NAME = re.compile(r"media/([A-Za-z0-9][A-Za-z0-9_-]{0,63}\.(?:png|jpe?g|webp|gif))\Z")
_VERSION = re.compile(r"\d+(\.\d+){0,3}\Z")


class PackError(ValueError):
    """The pack cannot be used."""


class NeedsDecision(PackError):
    """An update has edits that only the user can settle. conflicts lists (uid, field or None)."""

    def __init__(self, conflicts):
        super().__init__(f"{len(conflicts)} choices needed")
        self.conflicts = conflicts


@dataclasses.dataclass
class Manifest:
    """What a pack says about itself. identified lists item ids the pack unlocks for players."""

    id: str
    version: str
    name: str
    author: str = ""
    type: str = "campaign"
    identified: list = dataclasses.field(default_factory=list)

    def __post_init__(self):
        text_fields = (self.id, self.version, self.name, self.author, self.type)
        if not all(isinstance(value, str) for value in text_fields) or not isinstance(self.identified, list):
            raise PackError("manifest values have the wrong type")
        if not all(isinstance(value, str) for value in self.identified):
            raise PackError("manifest 'identified' must hold text only")
        if not SAFE_ID.match(self.id) or self.id in ("personal", "party"):
            raise PackError(f"pack id must be lowercase letters, digits and hyphens: {self.id!r}")
        if not _VERSION.match(self.version):
            raise PackError(f"version must look like 1 or 1.2.0: {self.version!r}")
        if self.type not in PACK_TYPES:
            raise PackError(f"unknown pack type {self.type!r}")


@dataclasses.dataclass
class Pack:
    """A pack in memory. cards and media are keyed by uid and file name."""

    manifest: Manifest
    cards: dict
    media: dict = dataclasses.field(default_factory=dict)

    def summary(self):
        """What the user sees before confirming an install."""
        return {
            "name": self.manifest.name,
            "author": self.manifest.author,
            "version": self.manifest.version,
            "type": self.manifest.type,
            "cards": len(self.cards),
            "has_dm_only": any(card.visibility == "dm" or card.dm_notes for card in self.cards.values()),
            "has_licensed": any(card.licensed for card in self.cards.values()),
            "has_images": bool(self.media),
        }


def version_key(version):
    parts = [int(part) for part in version.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def read_pack(path):
    """Read and check a pack file. Entries are read by name; nothing is unpacked to a path from the zip."""
    try:
        with zipfile.ZipFile(path) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(entries) > MAX_ENTRIES or sum(entry.file_size for entry in entries) > MAX_PACK_BYTES:
                raise PackError("the pack is too large")
            return _read_entries(archive, entries)
    except (
        zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeDecodeError, json.JSONDecodeError, CardError, TypeError,
        RuntimeError, EOFError,
    ) as error:
        raise PackError(f"not a usable pack: {error}") from error


def _read_entries(archive, entries):
    manifest = None
    cards = {}
    media = {}
    for entry in entries:
        card = _CARD_NAME.match(entry.filename)
        picture = _MEDIA_NAME.match(entry.filename)
        limit = MAX_MEDIA_BYTES if picture else MAX_CARD_BYTES
        if entry.filename == "character.json":
            raise PackError("this is a character file: import it from the Party screen")
        if not (card or picture or entry.filename == "manifest.json"):
            raise PackError(f"unexpected file in pack: {entry.filename!r}")
        if entry.file_size > limit:
            raise PackError(f"file too large: {entry.filename}")
        data = archive.read(entry)
        if card:
            made = from_markdown(data.decode("utf-8"))
            if made.uid != card.group(1):
                raise PackError(f"card id does not match its file name: {entry.filename}")
            cards[made.uid] = made
        elif picture:
            media[picture.group(1)] = data
        else:
            manifest = Manifest(**json.loads(data.decode("utf-8")))
    if manifest is None:
        raise PackError("the pack has no manifest.json")
    missing = [card.image for card in cards.values() if card.image and card.image not in media]
    if missing:
        raise PackError(f"pictures missing from the pack: {', '.join(missing)}")
    return Pack(manifest, cards, media)


def write_pack(pack, path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(dataclasses.asdict(pack.manifest), indent=2))
        for uid, card in sorted(pack.cards.items()):
            archive.writestr(f"cards/{uid}.md", to_markdown(card))
        for name, data in sorted(pack.media.items()):
            archive.writestr(f"media/{name}", data)


def installed_folder(root, pack_id):
    if not SAFE_ID.match(pack_id):
        raise PackError(f"bad pack id {pack_id!r}")
    return pathlib.Path(root) / pack_id


def save_installed(root, current, original):
    """Write a pack's working cards plus the untouched imported version, used to spot local edits."""
    folder = installed_folder(root, current.manifest.id)
    staging = folder.with_name(folder.name + ".new")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    write_pack(current, staging / "current.zip")
    write_pack(original, staging / "original.zip")
    if folder.exists():
        shutil.rmtree(folder)
    staging.rename(folder)


def load_installed(root, pack_id):
    """(current, original) for an installed pack."""
    folder = installed_folder(root, pack_id)
    return read_pack(folder / "current.zip"), read_pack(folder / "original.zip")


def install(root, pack):
    if installed_folder(root, pack.manifest.id).exists():
        raise PackError("already installed; use update")
    save_installed(root, pack, pack)


def update(root, incoming, choices=None, default=None, field_choices=None):
    """Replace an installed pack with a newer version, keeping the user's edits as they choose.

    choices maps uid to LOCAL, NEW or MERGE. default applies to edited cards without a choice: NEW is
    "Override all" and MERGE is "Merge changes". field_choices maps (uid, field) to LOCAL or NEW for fields that
    both sides changed. Anything still undecided raises NeedsDecision and nothing is written.
    """
    current, original = load_installed(root, incoming.manifest.id)
    if version_key(incoming.manifest.version) <= version_key(original.manifest.version):
        raise PackError("that version is not newer than the installed one")
    cards = {}
    conflicts = []
    for uid in sorted(set(current.cards) | set(incoming.cards) | set(original.cards)):
        base = original.cards.get(uid)
        local = current.cards.get(uid)
        new = incoming.cards.get(uid)
        if local == base:
            chosen = new
        elif new == base or new == local:
            chosen = local
        else:
            choice = (choices or {}).get(uid, default)
            if choice == NEW:
                chosen = new
            elif choice == LOCAL:
                chosen = local
            elif choice == MERGE and base and local and new:
                chosen = _merge(base, local, new, field_choices or {}, conflicts)
            else:
                conflicts.append((uid, None))
                continue
        if chosen is not None:
            cards[uid] = chosen
    if conflicts:
        raise NeedsDecision(conflicts)
    media = dict(incoming.media)
    for card in cards.values():
        if card.image and card.image not in media:
            media[card.image] = current.media[card.image]
    save_installed(root, Pack(incoming.manifest, cards, media), incoming)


def _merge(base, local, new, field_choices, conflicts):
    values = {}
    for item in dataclasses.fields(CustomCard):
        old, mine, theirs = (getattr(card, item.name) for card in (base, local, new))
        if mine == old:
            values[item.name] = theirs
        elif theirs == old or theirs == mine:
            values[item.name] = mine
        else:
            choice = field_choices.get((base.uid, item.name))
            if choice is None:
                conflicts.append((base.uid, item.name))
            values[item.name] = theirs if choice == NEW else mine
    return CustomCard(**values)


@dataclasses.dataclass
class ExportReport:
    """What an export left out and what to tell the user."""

    left_out: dict = dataclasses.field(default_factory=dict)
    warnings: list = dataclasses.field(default_factory=list)


def export(pack, full=False, confirm_private=False, confirm_licensed=False):
    """Return (pack to share, report). full=False is "Export for players"."""
    report = ExportReport()
    cards = {}
    for uid, card in pack.cards.items():
        if card.licensed and not confirm_licensed:
            report.left_out[uid] = "licensed"
        elif card.visibility == "private" and not (full and confirm_private):
            report.left_out[uid] = "private"
        elif card.visibility == "dm" and not full:
            report.left_out[uid] = "dm only"
        else:
            cards[uid] = card if full else _for_players(card)
    if not full:
        cards = {
            uid: dataclasses.replace(card, see_also=[
                link for link in card.see_also if link.rsplit("/", 1)[-1] not in report.left_out
            ])
            for uid, card in cards.items()
        }
    if "licensed" in report.left_out.values() or any(card.licensed for card in cards.values()):
        report.warnings.append(COPYRIGHT_WARNING)
    media = {card.image: pack.media[card.image] for card in cards.values() if card.image}
    if media:
        report.warnings.append(IMAGE_NOTE)
    unlocked = [entry for entry in pack.manifest.identified if entry.rsplit("/", 1)[-1] not in report.left_out]
    return Pack(dataclasses.replace(pack.manifest, identified=unlocked), cards, media), report


def _for_players(card):
    """Drop DM notes, and the stat facts of monsters and NPCs."""
    facts = card.facts
    if card.type in ("monster", "npc"):
        facts = {label: value for label, value in facts.items() if label in ("Size", "Type", "Movement")}
    return dataclasses.replace(card, dm_notes="", facts=facts)
