"""Combine SRD cards, personal cards and installed packs into the list the matcher and engine use.

Priority is personal cards first, then packs in the user's order, then the SRD.
"""

import json
import pathlib

from mutterquill import files, packs, views
from mutterquill.custom import from_markdown, to_engine_card, to_markdown
from mutterquill.matcher import Matcher

PERSONAL = "personal"


def combine(srd_cards, layers, mode):
    """layers is a list of (name, [CustomCard]) in priority order, personal first.

    A custom card hidden in this mode is left out entirely, so it never takes an SRD card away from a player.
    """
    cards = {card["id"]: dict(card) for card in srd_cards}
    own_links = {}
    custom = []
    replaced = {}
    for rank, (layer, layer_cards) in enumerate(layers):
        local = {}
        for card in layer_cards:
            made = to_engine_card(card, layer, rank)
            if not views.visible_to(made, mode):
                continue
            local[card.uid] = made["id"]
            own_links[made["id"]] = local
            base = cards.get(card.overrides)
            if base is not None and card.overrides not in replaced:
                made["aliases"] = list(dict.fromkeys(
                    made["aliases"] + [name for name in [base["name"], *base.get("aliases", [])] if name != card.title]
                ))
                replaced[card.overrides] = (made, card.suppress_base)
            custom.append(made)
    for identifier, (winner, suppress) in replaced.items():
        if suppress:
            del cards[identifier]
        else:
            cards[identifier]["trigger"] = False
            if identifier not in winner["see_also"]:
                winner["see_also"].append(identifier)
    gone = {identifier: winner["id"] for identifier, (winner, suppress) in replaced.items() if suppress}
    result = list(cards.values()) + custom
    known = {card["id"] for card in result}
    for card in result:
        local = own_links.get(card["id"], {})
        links = [gone.get(link, _resolve(link, local)) for link in card.get("see_also", [])]
        card["see_also"] = [link for link in dict.fromkeys(links) if link in known and link != card["id"]]
    return result


def load_cards(folder):
    """Personal cards saved as Markdown files. A damaged file is skipped, so it cannot stop the app."""
    found = []
    for path in sorted(pathlib.Path(folder).glob("*.md")):
        try:
            found.append(from_markdown(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, RecursionError):
            continue
    return found


def save_card(folder, card):
    files.write_text(pathlib.Path(folder) / f"{card.uid}.md", to_markdown(card))


def load_pack_list(user_data):
    """The user's pack order and which packs are switched off."""
    path = pathlib.Path(user_data) / "packs.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"order": saved.get("order", []), "disabled": saved.get("disabled", [])}


def save_pack_list(user_data, order, disabled=()):
    path = pathlib.Path(user_data) / "packs.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"order": list(order), "disabled": sorted(disabled)}, indent=2), encoding="utf-8")


def load_layers(user_data):
    """(layers for combine(), item ids unlocked by packs) from the user data folder.

    Packs missing from the saved order come last, by id.
    """
    user_data = pathlib.Path(user_data)
    listing = load_pack_list(user_data)
    installed = {path.parent.name for path in (user_data / "packs").glob("*/current.zip")}
    order = [name for name in listing["order"] if name in installed] + sorted(installed - set(listing["order"]))
    layers = [(PERSONAL, load_cards(user_data / "cards"))]
    unlocked = set()
    for name in order:
        if name in listing["disabled"]:
            continue
        try:
            pack = packs.load_installed(user_data / "packs", name)[0]
        except (packs.PackError, OSError):
            continue
        layers.append((name, list(pack.cards.values())))
        unlocked.update(
            entry if ":" in entry else f"magic_item:{name}/{entry}" for entry in pack.manifest.identified
        )
    return layers, unlocked


def _resolve(link, local):
    """Point a link at a card of the same layer, so links survive moving personal cards into a pack."""
    if "/" in link or ":" not in link:
        return local.get(link.rsplit("/", 1)[-1], link)
    return link


def find_clashes(new_card, cards):
    """Ids of other cards that already answer to one of the new card's triggers (SRD overrides excluded)."""
    matcher = Matcher([card for card in cards if card.get("trigger", True)])
    found = []
    for name in [new_card.title, *new_card.triggers, *new_card.aliases]:
        for match in matcher.match(name):
            if match.distance:
                continue
            found += [
                identifier for identifier in match.card_ids
                if identifier != new_card.overrides and not identifier.endswith(f"/{new_card.uid}")
            ]
    return list(dict.fromkeys(found))
