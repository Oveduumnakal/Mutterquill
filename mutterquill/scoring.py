"""Give each match a confidence score. All numbers are drafts to be tuned on recordings."""

from mutterquill.text import tokenize

DISTINCTIVE = 0.75
COMMON = 0.40
FUZZY_PENALTY = 0.15
CUE_BONUS = 0.25
REPEAT_BONUS = 0.10
PARTY_BONUS = 0.25
AUTO_THRESHOLD = 0.65
TRAY_THRESHOLD = 0.30
SENSITIVITY_RANGE = 0.30
CUE_WINDOW = 6
REPEAT_SECONDS = 30

_FAMILIES = {
    "casting": ["cast", "casts", "casting", "spell", "cantrip", "slot", "concentrating"],
    "roll": ["saving throw", "saving throws", "save", "saves", "attack roll", "dc", "damage", "takes"],
    "use": ["I use", "uses", "has", "prepared", "wielding", "activate", "activates"],
    "encounter": ["you see", "roll initiative", "attacks you", "appears", "appear", "a group of"],
}
_CATEGORY_FAMILIES = {
    "spell": ("casting", "roll", "use"),
    "condition": ("casting", "roll"),
    "rule": ("roll", "use"),
    "feature": ("use", "roll"),
    "monster": ("encounter", "roll"),
    "magic_item": ("use",),
    "equipment": ("use",),
    "trap": ("encounter", "roll"),
    "npc": ("encounter", "use"),
    "note": (),
}
_CUES = {name: [tuple(tokenize(phrase)) for phrase in phrases] for name, phrases in _FAMILIES.items()}


def has_cue(tokens, start, end, categories):
    """True when a cue for one of the categories lies within CUE_WINDOW words of tokens[start:end]."""
    families = {family for category in categories for family in _CATEGORY_FAMILIES.get(category, ())}
    before = tokens[max(0, start - CUE_WINDOW):start]
    after = tokens[end:end + CUE_WINDOW]
    for side in (before, after):
        for family in families:
            for cue in _CUES[family]:
                if any(tuple(side[i:i + len(cue)]) == cue for i in range(len(side) - len(cue) + 1)):
                    return True
    return False


def score(match, cue=False, repeated=False, in_party=False, certainty=1.0):
    """Confidence from 0 up. certainty is the speech engine's probability for the least certain word."""
    value = COMMON if match.common else DISTINCTIVE
    value -= FUZZY_PENALTY * match.distance
    value += CUE_BONUS * cue + REPEAT_BONUS * repeated + PARTY_BONUS * in_party
    return round(value * (0.5 + 0.5 * certainty), 3)


def thresholds(sensitivity):
    """(auto, tray) thresholds. sensitivity runs from 0 (fewer popups) to 1 (more); 0.5 is Balanced."""
    shift = (0.5 - sensitivity) * SENSITIVITY_RANGE
    return round(AUTO_THRESHOLD + shift, 3), round(TRAY_THRESHOLD + shift, 3)
