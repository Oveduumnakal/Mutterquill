"""What the card editor does, without any screen code: finding, saving, clashes, the test box and player drafts."""

import dataclasses
import pathlib
import re

from mutterquill import library, packs, views
from mutterquill.custom import CustomCard, FACT_TEMPLATES, duplicate, fact_visibility
from mutterquill.engine import CardEngine, Settings
from mutterquill.matcher import Matcher

FIRST = "first"
BEHIND = "behind"
OVERRIDE = "override"


def new_uid(title, taken):
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:56] or "card"
    uid, number = base, 2
    while uid in taken:
        uid, number = f"{base}-{number}", number + 1
    return uid


def blank(card_type, uid="card", title="New card"):
    return CustomCard(uid=uid, title=title, type=card_type, facts={name: "" for name in FACT_TEMPLATES[card_type]})


def layer_of(identifier):
    """The layer of a custom card id such as "npc:personal/baron", or None for an SRD card."""
    _, _, rest = identifier.partition(":")
    layer, slash, _ = rest.partition("/")
    return layer if slash else None


def cards_in(user_data, layer):
    if layer == library.PERSONAL:
        return {card.uid: card for card in library.load_cards(pathlib.Path(user_data) / "cards")}
    return packs.load_installed(pathlib.Path(user_data) / "packs", layer)[0].cards


def find(user_data, identifier):
    return cards_in(user_data, layer_of(identifier))[identifier.rsplit("/", 1)[1]]


def copy_of(shown_or_card, user_data):
    """ "Duplicate and edit". Pass the card as the current mode may see it, so a player never receives DM data."""
    uid = new_uid(shown_or_card["name"], cards_in(user_data, library.PERSONAL))
    return duplicate(shown_or_card, uid)


def save(user_data, layer, card):
    if layer == library.PERSONAL:
        library.save_card(pathlib.Path(user_data) / "cards", card)
        return
    root = pathlib.Path(user_data) / "packs"
    current, original = packs.load_installed(root, layer)
    current.cards[card.uid] = card
    if card.image and card.image not in current.media:
        current.media[card.image] = (pathlib.Path(user_data) / "media" / card.image).read_bytes()
    packs.save_installed(root, current, original)


def delete(user_data, layer, uid):
    if layer == library.PERSONAL:
        (pathlib.Path(user_data) / "cards" / f"{uid}.md").unlink(missing_ok=True)
        return
    root = pathlib.Path(user_data) / "packs"
    current, original = packs.load_installed(root, layer)
    current.cards.pop(uid, None)
    packs.save_installed(root, current, original)


def image_bytes(user_data, layer, name):
    """The picture's contents, or None if it is missing."""
    if layer != library.PERSONAL:
        found = packs.load_installed(pathlib.Path(user_data) / "packs", layer)[0].media.get(name)
        if found:
            return found
    path = pathlib.Path(user_data) / "media" / pathlib.Path(name).name
    return path.read_bytes() if path.is_file() else None


def visible_facts(card, mode):
    """Fact names the editor may show in this mode."""
    return [name for name in card.facts if mode == views.DM or fact_visibility(card.type, name) != "dm"]


def draft_for(card, mode):
    """The copy handed to the editor. In player mode it holds no DM notes and no DM facts."""
    if mode == views.DM:
        return card
    return dataclasses.replace(card, dm_notes="", facts={name: card.facts[name] for name in visible_facts(card, mode)})


def merge_draft(original, edited, mode):
    """Put back whatever draft_for() held out."""
    if mode == views.DM or original is None:
        return edited
    hidden = {name: value for name, value in original.facts.items() if name not in visible_facts(original, mode)}
    return dataclasses.replace(edited, dm_notes=original.dm_notes, facts={**edited.facts, **hidden})


def _layers_with(user_data, layer, card, uid_to_drop):
    layers, _ = library.load_layers(user_data)
    result = []
    for name, cards in layers:
        if name == layer:
            cards = [other for other in cards if other.uid != uid_to_drop]
            cards = cards + [card] if card else cards
        result.append((name, cards))
    return result


def clashes(srd_cards, user_data, mode, layer, card):
    """[(id, name)] of other cards answering to one of this card's triggers.

    A copy that replaces an SRD card does not count words it shares only because the original already did.
    """
    others = library.combine(srd_cards, _layers_with(user_data, layer, None, card.uid), mode)
    names = {other["id"]: other["name"] for other in others}
    found = library.find_clashes(card, others)
    base = next((made for made in srd_cards if made["id"] == card.overrides), None)
    if base:
        original = CustomCard(uid=card.uid, title=base["name"], aliases=list(base.get("aliases", [])),
                              overrides=card.overrides)
        inherited = set(library.find_clashes(original, others))
        found = [identifier for identifier in found if identifier not in inherited]
    return [(identifier, names[identifier]) for identifier in found]


def settle(card, choice, other_id="", suppress=False):
    """Apply the user's answer to a trigger clash."""
    if choice == FIRST:
        return dataclasses.replace(card, priority=1)
    if choice == BEHIND:
        return dataclasses.replace(card, priority=-1)
    return dataclasses.replace(card, overrides=other_id, suppress_base=suppress, priority=0)


def try_sentence(data, user_data, mode, layer, card, sentence):
    """The test box: which cards the sentence would fire, and why. The unsaved card is included."""
    cards = library.combine(data["cards"], _layers_with(user_data, layer, card, card.uid), mode)
    table = CardEngine(cards, Matcher.from_data(data, cards), Settings(mode=mode))
    lines = []
    for item in table.assess(sentence):
        names = ", ".join(
            table.cards[identifier]["name"] + (" (custom)" if table.cards[identifier].get("custom") else "")
            for identifier in item.cards
        )
        reasons = [f"score {item.score:.2f}", "exact" if not item.fuzzy_edits else "close match"]
        reasons.append("cue word" if item.cue else "no cue word")
        if item.common:
            reasons.append("everyday word")
        lines.append(f"{names}: {item.decision.upper()} ({', '.join(reasons)}; heard “{item.heard}”)")
    return "\n".join(lines) or "Nothing would fire."
