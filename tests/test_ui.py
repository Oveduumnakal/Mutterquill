"""The window, driven off screen. Skipped when PySide6 is not installed."""

import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

try:
    from PySide6.QtWidgets import QLabel
except ImportError:
    QLabel = None


@unittest.skipIf(QLabel is None, "PySide6 is not installed")
class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mutterquill.ui import app, presenter

        cls.ui, cls.presenter = app, presenter
        cls.application = app.application([])

    def setUp(self):
        self.now = 0.0
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.window = self.ui.build_window(folder.name, clock=lambda: self.now)
        self.addCleanup(self.window.close)

    def texts(self):
        self.application.processEvents()
        return " ".join(item.text() for item in self.window.scroll.widget().findChildren(QLabel))

    def focus(self):
        return self.window.engine.focus.cards

    def test_hearing_a_term_shows_its_card(self):
        self.window.hear("I cast fireball")
        self.assertEqual(("spell:fireball",), self.focus())
        self.assertIn("8d6 fire", self.texts())

    def test_switching_to_player_mode_removes_dm_data_from_the_screen(self):
        self.window.hear("the owlbear attacks you")
        self.assertIn("ARMOR CLASS", self.texts())
        self.window.switch_mode()
        shown = self.texts()
        self.assertNotIn("ARMOR CLASS", shown)
        self.assertNotIn("Beak", shown)
        self.assertIn("hidden in player mode", shown)

    def test_player_can_mark_an_item_identified(self):
        self.window.switch_mode()
        self.window.open_by_name("Bag of Holding")
        self.assertIn("hidden until the item is identified", self.texts())
        self.window.identify("magic_item:bag-of-holding")
        self.assertIn("RARITY", self.texts())

    def test_search_opens_a_card_and_dismiss_moves_it_to_history(self):
        self.window.open_by_name("grappled")
        self.assertEqual(("condition:grappled",), self.focus())
        self.window.dismiss()
        self.assertEqual([("condition:grappled",)], self.window.engine.history)

    def test_muted_window_ignores_speech_and_shows_none_of_it(self):
        self.window.toggle_mute()
        self.window.hear("I cast fireball")
        self.assertEqual(([], ""), (self.window.engine.open, self.window.heard_line.text()))

    def test_audio_starts_switched_off(self):
        self.assertFalse(any(toggle.button.isChecked() for toggle in self.window.toggles.values()))

    def test_another_process_can_toggle_mute(self):
        name = f"mutterquill-test-{os.getpid()}"
        server = self.ui.listen_for_commands(self.window, name)
        self.addCleanup(server.close)
        original = self.ui.CONTROL_NAME
        self.ui.CONTROL_NAME = name
        self.addCleanup(setattr, self.ui, "CONTROL_NAME", original)
        self.assertTrue(self.ui.send_command("mute"))
        for _ in range(50):
            self.application.processEvents()
            if self.window.engine.settings.muted:
                break
        self.assertTrue(self.window.engine.settings.muted)

    def test_pack_text_cannot_bring_in_pictures_or_html(self):
        self.assertEqual("a  b c", self.presenter.safe_markdown('a ![x](/home/me/secret.png) <img src="y">b <b>c</b>'))


if __name__ == "__main__":
    unittest.main()
