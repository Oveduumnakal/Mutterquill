"""Find card terms in a piece of transcribed text. Scoring and popup decisions are not made here."""

import json
from dataclasses import dataclass

from mutterquill.text import STOPWORDS, tokenize, word_forms

FUZZY_MINIMUM = 6
CATEGORY_ORDER = ("condition", "spell", "rule", "feature", "monster", "magic_item", "equipment", "trap", "npc", "note")
SRD_RANK = 1000
_VERB_CATEGORIES = {"condition", "rule", "feature"}


@dataclass(frozen=True)
class Match:
    """One term heard in the text."""

    heard: str
    term: str
    card_ids: tuple
    start: int
    end: int
    distance: int
    common: bool
    quiet: bool = False
    alternatives: tuple = ()


@dataclass
class _Term:
    text: str
    words: int
    card_ids: set
    common: bool
    fuzzy: bool
    cue_only: bool


def tolerance(key):
    """Edits allowed for a fuzzy hit. Short names must match exactly."""
    if len(key) < FUZZY_MINIMUM:
        return 0
    return 1 if len(key) < 9 else 2


def deletions(word, depth):
    """word and every string made by removing up to depth characters from it."""
    found = {word}
    edge = found
    for _ in range(depth):
        edge = {item[:i] + item[i + 1:] for item in edge for i in range(len(item))}
        found = found | edge
    return found


def edit_distance(first, second, limit):
    """Edit distance counting a swap of neighbors as one edit; returns limit + 1 once it is exceeded."""
    if abs(len(first) - len(second)) > limit:
        return limit + 1
    before = None
    previous = list(range(len(second) + 1))
    for i, a in enumerate(first, 1):
        current = [i]
        for j, b in enumerate(second, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a != b))
            if before and j > 1 and a == second[j - 2] and first[i - 2] == b:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        if min(current) > limit:
            return limit + 1
        before, previous = previous, current
    return min(previous[-1], limit + 1)


class Matcher:
    """Index of every trigger term. Spaces and hyphens are ignored when comparing."""

    def __init__(self, cards, common_words=(), cue_only_words=(), ordinary_words=()):
        self._common_words = set(common_words)
        self._cue_only_words = set(cue_only_words)
        self._ordinary_words = set(ordinary_words)
        self._ranks = {}
        self._categories = {}
        self._terms = {}
        self._fuzzy = {}
        self._fuzzy_lengths = set()
        self._longest = 1
        for card in cards:
            if card.get("trigger", True):
                self._add_card(card)
        for key, term in self._terms.items():
            if term.fuzzy and tolerance(key):
                self._fuzzy_lengths.update(range(len(key) - 2, len(key) + 3))
                for shortened in deletions(key, tolerance(key)):
                    self._fuzzy.setdefault(shortened, []).append(key)

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as handle:
            return cls.from_data(json.load(handle))

    @classmethod
    def from_data(cls, data, cards=None):
        """Build from the contents of cards.json, optionally with a combined card list in place of its cards."""
        return cls(
            data["cards"] if cards is None else cards,
            data["common_words"], data["cue_only_words"], data["ordinary_words"],
        )

    def _add_card(self, card):
        verbs = card["category"] in _VERB_CATEGORIES
        self._ranks[card["id"]] = card.get("rank", SRD_RANK)
        self._categories[card["id"]] = card["category"]
        for name in [card["name"], *card.get("aliases", [])]:
            tokens = tuple(tokenize(name))
            if not tokens:
                continue
            joined = "".join(tokens)
            flags = (joined in self._common_words or card.get("common", False), joined in self._cue_only_words)
            self._add_term(tokens, card["id"], flags, fuzzy=True)
            for form in word_forms(tokens, verbs):
                self._add_term(form, card["id"], flags, fuzzy=False)

    def _add_term(self, tokens, card_id, flags, fuzzy):
        common, cue_only = flags
        key = "".join(tokens)
        term = self._terms.get(key)
        if term is None:
            term = self._terms[key] = _Term(" ".join(tokens), len(tokens), set(), common, fuzzy, cue_only)
        term.card_ids.add(card_id)
        term.common = term.common and common
        term.cue_only = term.cue_only and cue_only
        term.fuzzy = term.fuzzy or fuzzy
        self._longest = max(self._longest, len(tokens))

    def match(self, text):
        """Non-overlapping matches in spoken order; the longest and closest phrase wins."""
        tokens = tokenize(text)
        candidates = []
        for start in range(len(tokens)):
            for end in range(start + 1, min(len(tokens), start + self._longest + 1) + 1):
                candidates.extend(self._candidates(tokens[start:end], start, end))
        candidates.sort(key=lambda item: (-(len(item[0]) - 3 * item[1]), item[1], item[2], item[3], item[0]))
        taken = set()
        matches = []
        for key, distance, start, end in candidates:
            if taken.isdisjoint(range(start, end)):
                taken.update(range(start, end))
                tied = [
                    other for other, *rest in candidates
                    if distance and other != key and rest == [distance, start, end] and len(other) == len(key)
                ]
                matches.append(self._build(tokens, key, distance, start, end, tied))
        return sorted(matches, key=lambda match: match.start)

    def _candidates(self, window, start, end):
        heard = "".join(window)
        term = self._terms.get(heard)
        if term is not None:
            split_differently = len(window) != term.words
            if not split_differently or (len(heard) >= 6 and all(len(token) > 1 for token in window)):
                yield heard, 0, start, end
            return
        if len(heard) < FUZZY_MINIMUM or window[0] in STOPWORDS or window[-1] in STOPWORDS:
            return
        if heard in self._ordinary_words or len(heard) not in self._fuzzy_lengths:
            return
        near = {key for shortened in deletions(heard, tolerance(heard + "xx")) for key in self._fuzzy.get(shortened, ())}
        for key in near:
            limit = tolerance(key)
            if abs(len(window) - self._terms[key].words) > 1:
                continue
            distance = edit_distance(heard, key, limit)
            if distance <= limit:
                yield key, distance, start, end

    def _ordered(self, key):
        return tuple(sorted(
            self._terms[key].card_ids,
            key=lambda card: (self._ranks[card], CATEGORY_ORDER.index(self._categories[card]), card),
        ))

    def _build(self, tokens, key, distance, start, end, tied):
        term = self._terms[key]
        ordered = self._ordered(key)
        quiet = term.common and (term.cue_only or all(self._categories[card] == "equipment" for card in ordered))
        alternatives = tuple(dict.fromkeys(ids for ids in map(self._ordered, tied) if ids != ordered))
        heard = " ".join(tokens[start:end])
        return Match(heard, term.text, ordered, start, end, distance, term.common, quiet, alternatives)
