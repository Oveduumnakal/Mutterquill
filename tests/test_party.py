"""Party characters: matching boost, who-has-it notes, stub cards and files."""

import os
import pathlib
import tempfile
import unittest
import zipfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import packs, party, views

try:
    from PySide6.QtWidgets import QLabel

    from mutterquill.ui import app as ui
    from mutterquill.ui import party_dialog
    from mutterquill.ui.party_dialog import CharacterDialog
    from tests.qt_support import destroy_widgets
except ImportError:
    QLabel = None


def kara(**extra):
    values = {"uid": "kara", "name": "Kara", "spells": ["Shield", "Silvery Barbs"], "equipment": ["Bag of Holding"]}
    values.update(extra)
    return party.Character(**values)


CARDS = [
    {"id": "spell:shield", "name": "Shield", "category": "spell"},
    {"id": "equipment:shield", "name": "Shield", "category": "equipment"},
    {"id": "magic_item:bag-of-holding", "name": "Bag of Holding", "category": "magic_item"},
]


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)


class PartyTest(Folder):
    def test_names_resolve_to_cards_of_the_right_kind_and_unknown_spells_get_stubs(self):
        found = party.resolve([kara()], CARDS)
        self.assertEqual({"spell:shield"}, found.ids)
        self.assertEqual(["Silvery Barbs"], [card["name"] for card in found.stubs])
        self.assertEqual(["Kara"], found.holders["spell:shield"])
        self.assertEqual(["Kara"], found.holders["magic_item:bag-of-holding"])
        self.assertEqual(["Kara"], found.holders["spell:party/silvery-barbs"])
        self.assertEqual(set(), found.identified)
        self.assertEqual({"magic_item:bag-of-holding"}, party.resolve([kara(mine=True)], CARDS).identified)

    def test_save_load_and_a_damaged_file_is_skipped(self):
        party.save(self.root, kara(mine=True))
        (self.root / "party" / "broken.json").write_text("{", encoding="utf-8")
        self.assertEqual([kara(mine=True)], party.load_all(self.root))

    def test_a_shared_file_is_never_marked_as_mine(self):
        party.export_file(kara(mine=True), self.root / "k.zip")
        self.assertEqual(kara(), party.import_file(self.root / "k.zip"))
        with self.assertRaisesRegex(packs.PackError, "Party screen"):
            packs.read_pack(self.root / "k.zip")

    def test_an_encrypted_or_odd_zip_is_refused_with_a_message(self):
        (self.root / "odd.zip").write_bytes(b"PK\x03\x04 not really")
        with self.assertRaises(party.CharacterError):
            party.import_file(self.root / "odd.zip")

    def test_bad_files_and_values_are_refused(self):
        with zipfile.ZipFile(self.root / "bad.zip", "w") as archive:
            archive.writestr("character.json", "{}")
            archive.writestr("manifest.json", "{}")
            archive.writestr("run.py", "x")
        with self.assertRaises(party.CharacterError):
            party.import_file(self.root / "bad.zip")
        for values in ({"uid": "../x"}, {"level": 99}, {"spells": "Shield"}, {"name": " "}):
            with self.assertRaises(party.CharacterError, msg=values):
                kara(**values)


@unittest.skipIf(QLabel is None, "PySide6 is not installed")
class PartyWindowTest(Folder):
    @classmethod
    def setUpClass(cls):
        cls.application = ui.application([])

    def setUp(self):
        super().setUp()
        self.window = ui.build_window(self.root)
        self.addCleanup(destroy_widgets)

    def shown(self):
        self.application.processEvents()
        return " ".join(item.text() for item in self.window.scroll.widget().findChildren(QLabel))

    def test_adding_a_character_makes_a_bare_common_word_pop_and_names_the_holder(self):
        self.window.hear("grab your shield")
        self.assertEqual([], self.window.engine.open)
        self.window.party_dialog().keep(kara())
        self.window.hear("grab your shield")
        self.assertEqual(1, len(self.window.engine.open))
        self.assertIn("Kara has this prepared", self.shown())

    def test_party_gear_and_unknown_feats_need_a_cue(self):
        self.window.party_dialog().keep(kara(equipment=["Torch"], features=["Lucky Charm"]))
        self.window.hear("grab a torch, you got lucky charm")
        self.assertEqual([], self.window.engine.open)
        self.window.hear("I use my lucky charm")
        self.assertEqual(("feature:party/lucky-charm",), self.window.engine.focus.cards)

    def test_importing_a_character_with_a_saved_name_asks_first(self):
        dialog = self.window.party_dialog()
        dialog.keep(kara(mine=True, level=5))
        party.export_file(kara(level=7), self.root / "k.zip")
        self.assertFalse(dialog.import_path(self.root / "k.zip", ask=lambda *_: None))
        self.assertEqual([kara(mine=True, level=5)], party.load_all(self.root))
        self.assertTrue(dialog.import_path(self.root / "k.zip", ask=lambda *_: party_dialog.KEEP_BOTH))
        self.assertEqual({"kara", "kara-2"}, {c.uid for c in party.load_all(self.root)})
        self.assertTrue(dialog.import_path(self.root / "k.zip", ask=lambda *_: party_dialog.REPLACE))
        self.assertIn(kara(mine=True, level=7), party.load_all(self.root))

    def test_exporting_to_a_folder_that_cannot_be_written_says_so(self):
        dialog = self.window.party_dialog()
        self.assertFalse(dialog.export_path(kara(), self.root / "missing" / "k.zip"))
        self.assertIn("Could not save", dialog.status.text())

    def test_an_item_marked_by_hand_stays_identified_when_my_character_drops_it(self):
        self.window.engine.settings.mode = views.PLAYER
        self.window.identify("magic_item:bag-of-holding")
        dialog = self.window.party_dialog()
        dialog.keep(kara(mine=True))
        dialog.remove_character("kara")
        self.assertIn("magic_item:bag-of-holding", self.window.engine.settings.identified)
        again = ui.build_window(self.root)
        self.assertIn("magic_item:bag-of-holding", again.engine.settings.identified)

    def test_a_stub_card_pops_up_and_can_be_duplicated(self):
        self.window.party_dialog().keep(kara())
        self.window.hear("I cast silvery barbs")
        self.assertEqual(("spell:party/silvery-barbs",), self.window.engine.focus.cards)
        self.assertIn("Not in the SRD", self.shown())
        self.assertEqual("Duplicate and edit", self.window.edit_label("spell:party/silvery-barbs"))

    def test_removing_a_character_removes_its_effects(self):
        dialog = self.window.party_dialog()
        dialog.keep(kara(mine=True))
        self.assertIn("magic_item:bag-of-holding", self.window.engine.settings.identified)
        dialog.remove_character("kara")
        settings = self.window.engine.settings
        self.assertEqual((set(), set()), (settings.party, settings.identified))
        self.assertNotIn("spell:party/silvery-barbs", self.window.engine.cards)

    def test_party_survives_a_mode_switch(self):
        self.window.party_dialog().keep(kara())
        self.window.switch_mode()
        self.assertEqual(views.PLAYER, self.window.engine.settings.mode)
        self.assertIn("spell:shield", self.window.engine.settings.party)

    def test_the_form_points_out_unknown_names(self):
        dialog = CharacterDialog(None, list(self.window.engine.cards.values()))
        dialog.name.setText("Bram")
        dialog.lists["spells"].setPlainText("Fireball\nSilvery Barbs")
        self.assertIn("Silvery Barbs", dialog.unknown.text())
        self.assertNotIn("Fireball", dialog.unknown.text())
        self.assertEqual("bram", dialog.character().uid)


if __name__ == "__main__":
    unittest.main()
