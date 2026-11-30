"""The corrections checked against the official SRD 5.1 stay applied, and known bad text stays out."""

import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class CorrectionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((ROOT / "data" / "srd" / "cards.json").read_text(encoding="utf-8"))
        cls.cards = {card["id"]: card for card in data["cards"]}
        cls.fixes = json.loads((ROOT / "data" / "curation" / "corrections.json").read_text(encoding="utf-8"))

    def test_corrected_values_are_on_the_cards(self):
        for identifier, values in self.fixes["facts"].items():
            facts = {item["label"]: item["value"] for item in self.cards[identifier]["facts"]}
            self.assertEqual(values, {label: facts[label] for label in values}, identifier)

    def test_cards_not_in_the_srd_are_gone(self):
        self.assertEqual([], [name for name in self.fixes["not_in_srd"] if name in self.cards])

    def test_replaced_text_is_in_place(self):
        for identifier, pairs in self.fixes["replacements"].items():
            text = " ".join(part["text"] for part in self.cards[identifier]["body"])
            for _, new in pairs:
                self.assertIn(new, text, identifier)

    def test_no_dice_written_with_letters(self):
        bad = re.compile(r"\b\d*d[lIO]\d*\b|\b[lI]d\d+\b|\b\d+d\d*[lO]\b")
        found = [
            (card["id"], match.group()) for card in self.cards.values() for part in card["body"]
            for match in bad.finditer(part["text"])
        ]
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()
