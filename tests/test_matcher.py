"""Matcher behavior, on a small card list and on the real SRD data with typed transcripts."""

import pathlib
import random
import unittest

from mutterquill.matcher import FUZZY_MINIMUM, Matcher, edit_distance, tolerance
from mutterquill.text import tokenize, word_forms

ROOT = pathlib.Path(__file__).resolve().parent.parent


def card(identifier, name, aliases=(), trigger=True):
    return {
        "id": identifier, "name": name, "category": identifier.split(":")[0], "aliases": list(aliases),
        "trigger": trigger,
    }


CARDS = [
    card("spell:fireball", "Fireball"),
    card("spell:hideous-laughter", "Hideous Laughter"),
    card("spell:laughter", "Laughter"),
    card("spell:shield", "Shield"),
    card("spell:web", "Web"),
    card("condition:grappled", "Grappled", ["grapple"]),
    card("rule:grappling", "Grappling", ["grapple"]),
    card("monster:wolf", "Wolf"),
    card("magic_item:potion-of-healing", "Potion of Healing"),
    card("rule:speed", "Speed", trigger=False),
]


class TextTest(unittest.TestCase):
    def test_tokenize_normalizes_apostrophes_hyphens_and_plus(self):
        self.assertEqual(["tashas", "two", "handed", "plus", "1", "bow"], tokenize("Tasha's two-handed +1 bow"))
        self.assertEqual(["plus", "1"], tokenize("plus one"))

    def test_word_forms(self):
        self.assertIn(("grappling",), word_forms(("grapple",), verbs=True))
        self.assertIn(("webbed",), word_forms(("web",), verbs=True))
        self.assertIn(("wolves",), word_forms(("wolf",)))
        self.assertIn(("potions", "of", "healing"), word_forms(("potion", "of", "healing")))

    def test_edit_distance_counts_a_swap_once_and_stops_at_the_limit(self):
        self.assertEqual(1, edit_distance("fireball", "fierball", 2))
        self.assertEqual(2, edit_distance("fireball", "owlbear", 1))


class MatcherTest(unittest.TestCase):
    def setUp(self):
        self.matcher = Matcher(CARDS, ["shield", "web", "wolf", "speed"])

    def ids(self, text):
        return [match.card_ids for match in self.matcher.match(text)]

    def test_exact_name(self):
        self.assertEqual([("spell:fireball",)], self.ids("I cast Fireball!"))

    def test_spaces_and_hyphens_are_ignored(self):
        self.assertEqual([("spell:fireball",)], self.ids("fire ball"))
        self.assertEqual([("spell:fireball",)], self.ids("fire-ball"))

    def test_related_forms_group_into_one_match(self):
        expected = [("condition:grappled", "rule:grappling")]
        for text in ("grapple", "grapples", "grappled", "grappling"):
            self.assertEqual(expected, self.ids(text), text)

    def test_spell_names_get_no_tenses(self):
        self.assertEqual([], self.ids("he is webbed"))
        self.assertEqual([("spell:web",)], self.ids("two webs"))

    def test_longest_phrase_wins(self):
        self.assertEqual([("spell:hideous-laughter",)], self.ids("he uses hideous laughter"))

    def test_plurals(self):
        self.assertEqual([("monster:wolf",)], self.ids("three wolves"))
        self.assertEqual([("magic_item:potion-of-healing",)], self.ids("two potions of healing"))

    def test_fuzzy_hit_reports_its_distance(self):
        match = self.matcher.match("i cast fierball")[0]
        self.assertEqual(("spell:fireball",), match.card_ids)
        self.assertEqual(1, match.distance)

    def test_a_tie_reports_both_names(self):
        matcher = Matcher([card("spell:fireball", "Fireball"), card("spell:fire-bolt", "Fire Bolt")])
        match = matcher.match("fireboll")[0]
        self.assertEqual({("spell:fireball",), ("spell:fire-bolt",)}, {match.card_ids, *match.alternatives})

    def test_fuzzy_does_not_swallow_the_word_before(self):
        self.assertEqual("fierball", self.matcher.match("a fierball")[0].heard)

    def test_short_names_need_an_exact_match(self):
        self.assertEqual([], self.ids("wep"))
        self.assertEqual([], self.ids("wold"))

    def test_common_words_are_flagged(self):
        self.assertTrue(self.matcher.match("shield")[0].common)
        self.assertFalse(self.matcher.match("fireball")[0].common)

    def test_cards_without_a_trigger_never_match(self):
        self.assertEqual([], self.ids("what is your speed"))


class SrdTranscriptTest(unittest.TestCase):
    """Each line of transcripts/table.tsv is a sentence, a tab, then the card ids that must match, no others."""

    @classmethod
    def setUpClass(cls):
        cls.matcher = Matcher.from_file(ROOT / "data" / "srd" / "cards.json")

    def test_transcript(self):
        lines = (ROOT / "tests" / "transcripts" / "table.tsv").read_text(encoding="utf-8").splitlines()
        for line in lines:
            if not line or line.startswith("#"):
                continue
            sentence, _, expected = line.partition("\t")
            found = {card for match in self.matcher.match(sentence) for card in match.card_ids}
            with self.subTest(sentence=sentence):
                self.assertEqual(set(filter(None, expected.split(","))), found)


class FuzzyIndexTest(unittest.TestCase):
    """The deletion index must find exactly what comparing against every name would find."""

    def test_index_agrees_with_brute_force(self):
        matcher = Matcher.from_file(ROOT / "data" / "srd" / "cards.json")
        names = sorted(key for key, term in matcher._terms.items() if term.fuzzy and tolerance(key))
        rng = random.Random(1)
        for name in rng.sample(names, 60):
            heard = list(name)
            for _ in range(rng.randint(1, 2)):
                i = rng.randrange(len(heard) - 1)
                edit = rng.choice(("drop", "swap", "change", "add"))
                if edit == "drop":
                    del heard[i]
                elif edit == "swap":
                    heard[i], heard[i + 1] = heard[i + 1], heard[i]
                elif edit == "change":
                    heard[i] = rng.choice("abcdefghij")
                else:
                    heard.insert(i, rng.choice("abcdefghij"))
            heard = "".join(heard)
            if heard in matcher._terms or len(heard) < FUZZY_MINIMUM:
                continue
            expected = {
                key for key in names
                if matcher._terms[key].words == 1 and edit_distance(heard, key, tolerance(key)) <= tolerance(key)
            }
            found = {key for key, *_ in matcher._candidates([heard], 0, 1) if matcher._terms[key].words == 1}
            self.assertEqual(expected, found, heard)


class ChatterTest(unittest.TestCase):
    """Ordinary table talk must not produce fuzzy hits."""

    KNOWN = set()

    def test_no_new_fuzzy_hits(self):
        matcher = Matcher.from_file(ROOT / "data" / "srd" / "cards.json")
        lines = (ROOT / "tests" / "transcripts" / "chatter.txt").read_text(encoding="utf-8").splitlines()
        hits = {
            (match.heard, match.term)
            for line in lines if not line.startswith("#")
            for match in matcher.match(line) if match.distance
        }
        self.assertEqual(self.KNOWN, hits)


if __name__ == "__main__":
    unittest.main()
