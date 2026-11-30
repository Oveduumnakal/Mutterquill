"""Put the cards together: SRD, custom cards and packs for the mode, plus what the party's characters add."""

from mutterquill import library, party
from mutterquill.matcher import Matcher


def assemble(data, user_data, mode):
    """(cards, matcher, party result). user_data holds custom cards, packs and characters."""
    layers, unlocked = library.load_layers(user_data)
    cards = library.combine(data["cards"], layers, mode)
    found = party.resolve(party.load_all(user_data), cards)
    cards += found.stubs
    found.identified |= unlocked
    return layers, cards, Matcher.from_data(data, cards), found
