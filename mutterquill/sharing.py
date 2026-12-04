"""What the pack screens do, without any screen code."""

import dataclasses
import pathlib
import shutil

from mutterquill import library, packs
from mutterquill.packs import Manifest, Pack

_DAMAGED = {
    "author": "", "version": "?", "type": "", "cards": 0, "has_dm_only": False, "has_licensed": False,
    "has_images": False,
}


def _root(user_data):
    return pathlib.Path(user_data) / "packs"


def installed(user_data):
    """Installed packs in priority order, as dictionaries for the list."""
    listing = library.load_pack_list(user_data)
    found = {path.parent.name for path in _root(user_data).glob("*/current.zip")}
    order = [name for name in listing["order"] if name in found] + sorted(found - set(listing["order"]))
    rows = []
    for name in order:
        try:
            summary = packs.load_installed(_root(user_data), name)[0].summary()
        except (packs.PackError, OSError):
            summary = dict(_DAMAGED, name=f"{name} (damaged: remove it)")
        rows.append(dict(summary, id=name, enabled=name not in listing["disabled"]))
    return rows


def _save_listing(user_data, rows):
    library.save_pack_list(
        user_data, [row["id"] for row in rows], [row["id"] for row in rows if not row["enabled"]]
    )


def set_enabled(user_data, pack_id, enabled):
    rows = installed(user_data)
    for row in rows:
        if row["id"] == pack_id:
            row["enabled"] = enabled
    _save_listing(user_data, rows)


def move(user_data, pack_id, step):
    """step -1 raises a pack's priority, +1 lowers it."""
    rows = installed(user_data)
    index = next(i for i, row in enumerate(rows) if row["id"] == pack_id)
    target = max(0, min(len(rows) - 1, index + step))
    rows.insert(target, rows.pop(index))
    _save_listing(user_data, rows)


def remove(user_data, pack_id):
    """Uninstall a pack, including any local edits to its cards."""
    rows = [row for row in installed(user_data) if row["id"] != pack_id]
    shutil.rmtree(packs.installed_folder(_root(user_data), pack_id))
    _save_listing(user_data, rows)


def inspect(user_data, path):
    """(pack, installed version or None) for a pack file. Raises PackError if the file is not usable."""
    pack = packs.read_pack(path)
    if not (packs.installed_folder(_root(user_data), pack.manifest.id) / "current.zip").exists():
        return pack, None
    return pack, packs.load_installed(_root(user_data), pack.manifest.id)[1].manifest.version


def install(user_data, pack):
    packs.install(_root(user_data), pack)
    _save_listing(user_data, installed(user_data))


def edited_cards(user_data, incoming):
    """Cards an update cannot settle alone: [(uid, title, can_merge, dm_only)]."""
    try:
        current, original = packs.load_installed(_root(user_data), incoming.manifest.id)
    except FileNotFoundError:
        return []
    found = []
    for uid in sorted(set(current.cards) | set(original.cards) | set(incoming.cards)):
        base, local, new = (pack.cards.get(uid) for pack in (original, current, incoming))
        if local != base and new != base and new != local:
            known = local or new or base
            hidden = any(card and card.visibility == "dm" for card in (base, local, new))
            found.append((uid, known.title, all((base, local, new)), hidden))
    return found


def update(user_data, incoming, choices=None, field_choices=None):
    """Raises packs.NeedsDecision while something is undecided; nothing is written until then."""
    packs.update(_root(user_data), incoming, choices=choices, field_choices=field_choices)


def next_version(version):
    parts = version.split(".")
    parts[-1] = str(int(parts[-1]) + 1)
    return ".".join(parts)


def build_pack(user_data, manifest, uids):
    """A pack from some of the user's own cards, with their pictures."""
    cards = {card.uid: card for card in library.load_cards(pathlib.Path(user_data) / "cards") if card.uid in uids}
    media = {}
    for card in cards.values():
        if card.image:
            media[card.image] = (pathlib.Path(user_data) / "media" / card.image).read_bytes()
    return Pack(manifest, cards, media)


def load_for_export(user_data, pack_id):
    return packs.load_installed(_root(user_data), pack_id)[0]


def personal_manifest(pack_id, name, author, version, unlocked=()):
    return Manifest(pack_id, version.strip(), name.strip(), author.strip(), "campaign", list(unlocked))


def with_unlocks(pack, uids):
    return dataclasses.replace(pack, manifest=dataclasses.replace(pack.manifest, identified=sorted(uids)))
