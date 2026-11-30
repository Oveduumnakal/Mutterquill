"""What a card shows in each mode. Hidden data is left out of the result, not just hidden on screen."""

DM = "dm"
PLAYER = "player"


def visible_to(card, mode):
    """False for cards that must not appear at all, including as suggestions."""
    return mode == DM or card.get("visibility") != DM


def view(card, mode, identified=False):
    """A copy of the card holding only what the mode may see, or None if the whole card is hidden."""
    if not visible_to(card, mode):
        return None
    allowed = {PLAYER, "identified"} if identified else {PLAYER}

    def shown(part):
        return mode == DM or part["visibility"] in allowed

    body = [part for part in card.get("body", []) if shown(part)]
    complete = len(body) == len(card.get("body", []))
    return {
        "id": card["id"],
        "name": card["name"],
        "category": card["category"],
        "facts": [item for item in card.get("facts", []) if shown(item)],
        "body": body,
        "see_also": list(card.get("see_also", [])) if complete else [],
        "image": card.get("image", ""),
    }
