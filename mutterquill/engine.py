"""Decide what pops up, what waits in the suggestion tray, and what has focus.

Only card ids and times are kept. Heard text is never stored.
"""

from dataclasses import dataclass, field

from mutterquill import scoring, views
from mutterquill.matcher import CATEGORY_ORDER
from mutterquill.text import tokenize

FLASH = "flash"
TAKE_UNLESS_PINNED = "take_unless_pinned"
TAKE_AFTER_DELAY = "take_after_delay"
POPUP = "popup"
TRAY = "tray"
DROP = "drop"
_TRAY_LIMIT = 50


@dataclass
class Settings:
    """User choices. Cards are referred to by id."""

    mode: str = views.DM
    sensitivity: float = 0.5
    categories: set = field(default_factory=lambda: set(CATEGORY_ORDER))
    ignored: set = field(default_factory=set)
    party: set = field(default_factory=set)
    identified: set = field(default_factory=set)
    muted: bool = False
    focus_rule: str = TAKE_AFTER_DELAY
    focus_delay: float = 20
    cooldown: float = 120
    max_open: int = 4
    tray_shown: int = 8
    fade_after: float = 600


@dataclass
class OpenCard:
    """A popup. cards holds the ids grouped under one term."""

    cards: tuple
    opened: float
    pinned: bool = False
    flashing: bool = False


@dataclass(frozen=True)
class Assessment:
    """Why a term would or would not fire, for the engine and for the card editor's test box."""

    heard: str
    cards: tuple
    score: float
    cue: bool
    repeated: bool
    in_party: bool
    fuzzy_edits: int
    common: bool
    certainty: float
    decision: str


@dataclass(frozen=True)
class Suggestion:
    """A chip in the tray."""

    cards: tuple
    score: float


class CardEngine:
    """Feed it transcribed text with hear(); read open, focus, tray and history."""

    def __init__(self, cards, matcher, settings=None):
        self.cards = {card["id"]: card for card in cards}
        self.matcher = matcher
        self.settings = settings or Settings()
        self.open = []
        self.focus = None
        self.history = []
        self._tray = []
        self._focused_at = 0
        self._popped = {}
        self._mentions = {}

    @property
    def tray(self):
        """Suggestions on screen, newest first."""
        return self._tray[:self.settings.tray_shown]

    def hear(self, text, now, certainties=None):
        """Handle one chunk of speech. certainties, if given, holds one probability per word of the text."""
        self.tick(now)
        if self.settings.muted:
            return []
        results = self.assess(text, now, certainties)
        for item in results:
            self._mentions[item.cards] = now
            if item.decision == POPUP:
                self._pop(item.cards, now)
            elif item.decision == TRAY:
                self._suggest(item.cards, item.score, now)
        return results

    def assess(self, text, now=0, certainties=None):
        """What each term in the text would do. Changes nothing, so the editor's test box can use it."""
        tokens = tokenize(text)
        per_token = self._per_token(text, certainties)
        results = []
        heard_now = set()
        for match in self.matcher.match(text):
            options = [
                tuple(card for card in group if self._allowed(card))
                for group in (match.card_ids, *match.alternatives)
            ]
            options = [ids for ids in options if ids]
            in_party = [ids for ids in options if any(card in self.settings.party for card in ids)]
            if len(in_party) == 1:
                options = in_party
            for ids in options:
                unsure = len(options) > 1
                results.append(self._judge(match, ids, tokens, per_token, now, ids in heard_now, unsure))
                heard_now.add(ids)
        return results

    def reload(self, cards, matcher, now):
        """Swap in a new card list, as after a mode switch. Anything that may no longer be seen is removed."""
        self.cards = {card["id"]: card for card in cards}
        self.matcher = matcher

        def keep(ids):
            return all(card in self.cards and views.visible_to(self.cards[card], self.settings.mode) for card in ids)

        self.history = [ids for ids in self.history if keep(ids)]
        self._tray = [item for item in self._tray if keep(item.cards)]
        self.open = [item for item in self.open if keep(item.cards)]
        self._mentions = {}
        if self.focus not in self.open:
            self._set_focus(self.open[-1] if self.open else None, now)

    def show(self, identifier):
        """The card as the current mode may see it."""
        return views.view(self.cards[identifier], self.settings.mode, identifier in self.settings.identified)

    def _per_token(self, text, certainties):
        if certainties is None:
            return None
        return [value for word, value in zip(text.split(), certainties) for _ in tokenize(word)]

    def _allowed(self, identifier):
        card = self.cards[identifier]
        return (
            card["category"] in self.settings.categories
            and identifier not in self.settings.ignored
            and views.visible_to(card, self.settings.mode)
        )

    def _judge(self, match, ids, tokens, per_token, now, said_earlier, unsure):
        categories = {self.cards[card]["category"] for card in ids}
        cue = scoring.has_cue(tokens, match.start, match.end, categories)
        in_party = any(card in self.settings.party for card in ids)
        last = self._mentions.get(ids)
        repeated = said_earlier or (last is not None and now - last <= scoring.REPEAT_SECONDS)
        certainty = min(per_token[match.start:match.end], default=1.0) if per_token else 1.0
        value = scoring.score(match, cue, repeated, in_party, certainty)
        auto, tray = scoring.thresholds(self.settings.sensitivity)
        allowed_to_pop = not match.common or cue or in_party
        if any(self.cards[card].get("always_auto") for card in ids) or (allowed_to_pop and not unsure and value >= auto):
            decision = POPUP
        elif match.quiet and not cue and not in_party:
            decision = DROP
        else:
            decision = TRAY if value >= tray else DROP
        return Assessment(
            match.heard, ids, value, cue, repeated, in_party, match.distance, match.common, certainty, decision
        )

    def _cooling(self, ids, now):
        return all(card in self._popped and now - self._popped[card] < self.settings.cooldown for card in ids)

    def _find(self, ids):
        return next((item for item in self.open if item.cards == ids), None)

    def _pop(self, ids, now):
        if self._find(ids) or self._cooling(ids, now):
            return
        self._tray = [item for item in self._tray if item.cards != ids]
        card = OpenCard(ids, now)
        self.open.append(card)
        self._popped.update((identifier, now) for identifier in ids)
        if self._takes_focus(now):
            self._set_focus(card, now)
        else:
            card.flashing = True
        self.trim()

    def _takes_focus(self, now):
        current = self.focus
        if current is None:
            return True
        if current.pinned or self.settings.focus_rule == FLASH:
            return False
        if self.settings.focus_rule == TAKE_UNLESS_PINNED:
            return True
        return now - self._focused_at >= self.settings.focus_delay

    def _suggest(self, ids, value, now):
        if self._find(ids) or self._cooling(ids, now):
            return
        self._tray = [Suggestion(ids, value)] + [item for item in self._tray if item.cards != ids]
        del self._tray[_TRAY_LIMIT:]

    def _set_focus(self, card, now):
        self.focus = card
        self._focused_at = now
        if card:
            card.flashing = False

    def trim(self):
        """Close the oldest spare cards until the open limit is met."""
        while len(self.open) > self.settings.max_open:
            spare = [item for item in self.open if not item.pinned and item is not self.focus]
            if not spare:
                return
            self._remove(spare[0], spare[0].opened)

    def _remove(self, card, now):
        self.open = [item for item in self.open if item is not card]
        self.history = [card.cards] + [ids for ids in self.history if ids != card.cards]
        if card is self.focus:
            self._set_focus(self.open[-1] if self.open else None, now)

    def tap(self, ids, now):
        """Open a suggestion or a history entry and focus it, ignoring any cooldown."""
        self._tray = [item for item in self._tray if item.cards != ids]
        card = self._find(ids)
        if card is None:
            card = OpenCard(ids, now)
            self.open.append(card)
            self._popped.update((identifier, now) for identifier in ids)
        self._set_focus(card, now)
        self.trim()

    def dismiss(self, ids, now):
        card = self._find(ids)
        if card:
            self._remove(card, now)
        self._tray = [item for item in self._tray if item.cards != ids]

    def pin(self, ids, pinned=True):
        card = self._find(ids)
        if card:
            card.pinned = pinned

    def next_tab(self, now):
        if self.open:
            index = next((i for i, item in enumerate(self.open) if item is self.focus), -1)
            self._set_focus(self.open[(index + 1) % len(self.open)], now)

    def tick(self, now):
        """Fade unpinned cards that have been up too long. The focused card stays."""
        for card in list(self.open):
            if not card.pinned and card is not self.focus and now - card.opened >= self.settings.fade_after:
                self._remove(card, now)
