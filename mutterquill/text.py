"""Turn text into comparable tokens and generate the word forms of a term."""

import re

STOPWORDS = frozenset(
    "a an the i you he she it we they to of and or is in on at with my your his her our their its this that these "
    "those there then them than for from have has had be was were are am do does did can will would could should "
    "what who how so if but not no yes just up out".split()
)

_TOKEN = re.compile(r"\+|[a-z0-9]+(?:['’][a-z]+)*")
_NUMBERS = {"one": "1", "two": "2", "three": "3"}
_IRREGULAR_PLURALS = {"wolf": "wolves", "elf": "elves", "dwarf": "dwarves", "thief": "thieves", "knife": "knives"}
_VOWELS = "aeiou"


def tokenize(text):
    """Lowercase words with apostrophes removed. "+1" and "plus one" both become ["plus", "1"]."""
    tokens = []
    for raw in _TOKEN.findall(text.lower()):
        token = "plus" if raw == "+" else raw.replace("'", "").replace("’", "")
        if tokens and tokens[-1] == "plus":
            token = _NUMBERS.get(token, token)
        tokens.append(token)
    return tokens


def _plural(word):
    if word in _IRREGULAR_PLURALS:
        return _IRREGULAR_PLURALS[word]
    if len(word) > 1 and word.endswith("y") and word[-2] not in _VOWELS:
        return word[:-1] + "ies"
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return word + "es"
    return word + "s"


def _verb_forms(word):
    if word.endswith("ee"):
        return {word + "d", word + "ing"}
    if word.endswith("e"):
        return {word + "d", word[:-1] + "ing"}
    if len(word) > 1 and word.endswith("y") and word[-2] not in _VOWELS:
        return {word[:-1] + "ied", word + "ing"}
    short_closed = (
        3 <= len(word) <= 4 and word[-1] not in _VOWELS + "wxy" and word[-2] in _VOWELS and word[-3] not in _VOWELS
    )
    stem = word + word[-1] if short_closed else word
    return {stem + "ed", stem + "ing"}


def _noun_forms(word):
    if word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        return {word[:-1]}
    if word.endswith("ed") or not word.isalpha():
        return set()
    return {_plural(word)}


def word_forms(tokens, verbs=False):
    """Plurals (and, for single words when verbs is true, tenses) of a term, as token tuples."""
    tokens = tuple(tokens)
    forms = set()
    last = tokens[-1]
    for form in _noun_forms(last):
        forms.add(tokens[:-1] + (form,))
    if "of" in tokens[1:]:
        head = tokens.index("of", 1) - 1
        for form in _noun_forms(tokens[head]):
            forms.add(tokens[:head] + (form,) + tokens[head + 1:])
    if verbs and len(tokens) == 1 and last.isalpha() and len(last) > 2 and not last.endswith(("ed", "ing")):
        forms.update((form,) for form in _verb_forms(last))
    forms.discard(tokens)
    return forms
