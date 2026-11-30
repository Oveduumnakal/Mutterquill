"""The card editor's logic and window, driven off screen. Skipped when PySide6 is not installed."""

import os
import pathlib
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import editing, library, views
from mutterquill.custom import CustomCard

try:
    from PySide6.QtGui import QColor, QImage

    from mutterquill.ui import app as ui
    from mutterquill.ui import images
    from mutterquill.ui.markdown_edit import MarkdownEditor
    from tests.qt_support import destroy_widgets
except ImportError:
    QImage = None


class EditingTest(unittest.TestCase):
    def test_new_uid_avoids_taken_ones(self):
        self.assertEqual("the-baron-2", editing.new_uid("The Baron!", {"the-baron"}))
        self.assertEqual("card", editing.new_uid("???", set()))

    def test_player_draft_holds_nothing_secret_and_saving_keeps_it(self):
        card = CustomCard(uid="x", title="X", type="monster", dm_notes="Secret.",
                          facts={"Size": "Large", "Armor class": "15"})
        draft = editing.draft_for(card, views.PLAYER)
        self.assertEqual(("", {"Size": "Large"}), (draft.dm_notes, draft.facts))
        self.assertEqual(card, editing.merge_draft(card, draft, views.PLAYER))
        self.assertEqual(card, editing.draft_for(card, views.DM))


@unittest.skipIf(QImage is None, "PySide6 is not installed")
class EditorWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = ui.application([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.now = 0.0
        self.window = ui.build_window(self.root, clock=lambda: self.now)
        self.addCleanup(destroy_widgets)
        self.asked = []

    def ask(self, card, clashes):
        self.asked.append([name for _, name in clashes])
        return editing.settle(card, self.choice, clashes[0][0])

    def save(self, dialog, before, existing=False):
        return self.window.save_card(before, dialog.card(), library.PERSONAL, existing, self.ask)

    def new_dialog(self, title, **fields):
        card = editing.blank("note", editing.new_uid(title, editing.cards_in(self.root, library.PERSONAL)), title)
        dialog = self.window.editor_for(card, library.PERSONAL, False)
        for name, value in fields.items():
            getattr(dialog, name).setText(value)
        return card, dialog

    def test_a_new_card_is_saved_and_answers_to_its_trigger(self):
        card, dialog = self.new_dialog("Baron Vell", triggers="the baron, vell")
        dialog.body.switch_view()
        dialog.body.plain.setPlainText("Owns the **mill**.")
        made = self.save(dialog, card)
        self.assertEqual("note:personal/baron-vell", made)
        self.assertEqual([], self.asked)
        self.window.dismiss()
        self.now = 500
        self.window.hear("we visit the baron")
        self.assertEqual([("note:personal/baron-vell",)], [item.cards for item in self.window.engine.open])
        self.assertEqual("Owns the **mill**.", editing.find(self.root, made).body)

    def test_duplicate_and_edit_overrides_the_original(self):
        card = editing.copy_of(self.window.engine.show("condition:grappled"), self.root)
        dialog = self.window.editor_for(card, library.PERSONAL, False)
        dialog.title.setText("House grappled")
        dialog.suppress.setChecked(True)
        made = self.save(dialog, card)
        self.assertNotIn("condition:grappled", self.window.engine.cards)
        self.assertIn(made, self.window.engine.cards)

    def test_a_clash_is_asked_once_and_the_answer_sets_the_order(self):
        self.choice = editing.BEHIND
        card, dialog = self.new_dialog("My fire", triggers="fireball")
        made = self.save(dialog, card)
        self.assertEqual([["Fireball"]], self.asked)
        self.window.engine.reload(list(self.window.engine.cards.values()), self.window.engine.matcher, 1000)
        self.assertEqual(
            ("spell:fireball", made), self.window.engine.matcher.match("fireball")[0].card_ids
        )
        stored = editing.find(self.root, made)
        self.window.save_card(stored, stored, library.PERSONAL, True, self.ask)
        self.assertEqual(1, len(self.asked))

    def test_cancelling_the_clash_saves_nothing(self):
        card, dialog = self.new_dialog("My fire", triggers="fireball")
        self.assertIsNone(self.window.save_card(card, dialog.card(), library.PERSONAL, False, lambda *_: None))
        self.assertEqual({}, editing.cards_in(self.root, library.PERSONAL))

    def test_the_test_box_includes_the_unsaved_card(self):
        _, dialog = self.new_dialog("Glimmerfang", triggers="glimmerfang")
        dialog.sentence.setText("you see glimmerfang")
        dialog.run_test()
        self.assertIn("Glimmerfang (custom): POPUP", dialog.result.text())
        self.assertEqual({}, editing.cards_in(self.root, library.PERSONAL))

    def test_player_mode_editor_never_shows_dm_material(self):
        self.window.switch_mode()
        copied = editing.copy_of(self.window.engine.show("monster:owlbear"), self.root)
        self.assertNotIn("Beak", copied.body + copied.dm_notes)
        self.assertNotIn("Armor class", copied.facts)
        library.save_card(self.root / "cards", CustomCard(
            uid="town", title="Town", type="npc", dm_notes="Secret.", facts={"Armor class": "18"}))
        self.window.reload_cards()
        stored = editing.find(self.root, "npc:personal/town")
        dialog = self.window.editor_for(stored, library.PERSONAL, True)
        self.assertEqual("", dialog.dm_notes.text())
        self.assertNotIn("Armor class", dialog.facts)
        self.window.save_card(stored, dialog.card(), library.PERSONAL, True, self.ask)
        self.assertEqual(stored, editing.find(self.root, "npc:personal/town"))

    def test_see_also_links_are_added_by_name(self):
        card, dialog = self.new_dialog("Link test")
        dialog.add_link("grappled")
        dialog.add_link("Grappled")
        self.assertEqual(["condition:grappled"], dialog.card().see_also)

    def test_a_picture_is_shrunk_stored_and_shown(self):
        big = QImage(3000, 1000, QImage.Format_RGB32)
        big.fill(QColor("red"))
        big.save(str(self.root / "big.png"))
        name = images.import_image(self.root / "big.png", self.root)
        self.assertEqual(1280, QImage(str(self.root / "media" / name)).width())
        card, dialog = self.new_dialog("Map")
        dialog.attach_file(self.root / "big.png")
        made = self.save(dialog, card)
        self.assertTrue(self.window.picture(made))
        with self.assertRaises(ValueError):
            images.import_image(self.root / "cards" / "map.md", self.root)

    def test_delete_removes_the_card(self):
        card, dialog = self.new_dialog("Temporary")
        self.save(dialog, card)
        self.window.delete_card(library.PERSONAL, card.uid)
        self.assertEqual(({}, []), (editing.cards_in(self.root, library.PERSONAL), self.window.engine.open))

    def test_formatted_view_does_not_rewrite_text_it_only_showed(self):
        source = "A very long line " * 12 + "\n\n| Die | Result |\n|---|---|\n| 1 | Nothing |"
        editor = MarkdownEditor(source)
        editor.switch_view()
        editor.switch_view()
        self.assertEqual(source, editor.text())

    def test_formatted_edits_become_markdown(self):
        editor = MarkdownEditor("plain words")
        editor.rich.selectAll()
        editor.bold()
        self.assertEqual("**plain words**", editor.text())


if __name__ == "__main__":
    unittest.main()
