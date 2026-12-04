"""The window, driven off screen. Skipped when PySide6 is not installed."""

import os
import subprocess
import sys
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import preferences

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialog, QLabel, QPushButton

    from mutterquill.ui import layouts, theme
    from mutterquill.ui.updater import Updater
    from tests.qt_support import destroy_widgets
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
        self.addCleanup(destroy_widgets)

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
        script = (
            "import sys; from PySide6.QtCore import QCoreApplication; from mutterquill.ui import app;"
            "keep = QCoreApplication([]); app.CONTROL_NAME = sys.argv[1];"
            "sys.exit(0 if app.send_command('mute') else 1)"
        )
        sender = subprocess.Popen([sys.executable, "-c", script, name], cwd=self.ui.ROOT)
        for _ in range(1000):
            QTest.qWait(20)
            if sender.poll() is not None:
                break
        self.assertEqual((0, True), (sender.poll(), self.window.engine.settings.muted))

    def test_settings_apply_only_what_the_dialog_holds_and_are_saved(self):
        self.window.hear("I cast fireball")
        self.now = 30
        self.window.hear("the owlbear attacks you")
        dialog = self.window.settings_dialog()
        dialog.max_open.setCurrentIndex(dialog.max_open.findData(1))
        dialog.theme.setCurrentIndex(dialog.theme.findData("light"))
        dialog.categories["spell"].setChecked(False)
        self.assertEqual(2, len(self.window.engine.open))
        self.window.apply_settings(dialog)
        self.assertEqual(1, len(self.window.engine.open))
        settings, appearance = preferences.load(self.window.preferences_path)
        self.assertEqual((1, "light", False), (settings.max_open, appearance.theme, "spell" in settings.categories))

    def test_ignore_closes_the_card_and_can_be_undone(self):
        self.window.hear("I cast fireball")
        self.window.ignore()
        self.assertEqual(({"spell:fireball"}, []), (self.window.engine.settings.ignored, self.window.engine.open))
        dialog = self.window.settings_dialog()
        dialog.ignored.setCurrentRow(0)
        dialog.restore_selected()
        self.window.apply_settings(dialog)
        self.assertEqual(set(), self.window.engine.settings.ignored)

    def test_every_theme_keeps_text_readable(self):
        def luminance(color):
            parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
            return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

        pairs = [(text, back) for text in ("text", "body", "muted", "accent") for back in ("ground", "panel", "card")]
        pairs += [("accent_text", "accent")] + [(f"{kind}_text", f"{kind}_back") for kind in theme.BADGE_KINDS]
        for name, palette in theme.THEMES.items():
            for front, back in pairs:
                high, low = sorted((luminance(palette[front]), luminance(palette[back])), reverse=True)
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, (name, front, back))

    def test_the_window_fits_a_deck_screen_at_every_text_size(self):
        self.window.show()
        for scale in (80, 100, 110, 111, 130, 160):
            self.window.appearance.text_scale = scale
            self.window.apply_appearance()
            self.application.processEvents()
            self.assertLessEqual(self.window.minimumSizeHint().width(), 1280, scale)
        self.window.appearance.text_scale = 100
        self.window.apply_appearance()

    def pretend_updater(self, **parts):
        values = {"configured": lambda: True, "can_install": lambda home: True, "check": lambda: None,
                  "download": lambda update, folder: "file", "install": lambda file, home: "Ready. Restart."}
        values.update(parts)
        updater = Updater(**values)
        self.window.connect_updater(updater)
        said = []
        updater.status.connect(said.append)
        return updater, said

    def wait(self, updater):
        for _ in range(300):
            QTest.qWait(10)
            if not updater.busy:
                return

    def test_an_update_is_offered_then_installed(self):
        found = type("Found", (), {"version": "9.0"})()
        updater, said = self.pretend_updater(check=lambda: found)
        updater.look()
        self.wait(updater)
        self.assertEqual("Update to 9.0", self.window.update_button.text())
        updater.fetch(found)
        self.wait(updater)
        self.assertEqual(("Ready. Restart.", True), (said[-1], self.window.update_button.isHidden()))
        self.assertEqual("Checking for updates…", said[0])

    def test_update_failures_are_shown_and_an_unset_up_copy_checks_nothing(self):
        def fail():
            raise OSError("no internet")

        updater, said = self.pretend_updater(check=fail)
        updater.look()
        self.wait(updater)
        self.assertEqual("no internet", said[-1])
        updater, said = self.pretend_updater(configured=lambda: False, check=fail)
        updater.look(quiet=True)
        updater.look()
        self.assertEqual(["Updates are not set up for this version yet."], said)

    def test_the_startup_check_stays_quiet_when_offline_and_a_busy_updater_says_so(self):
        def fail():
            raise OSError("no internet")

        updater, said = self.pretend_updater(check=fail)
        updater.look(quiet=True)
        self.wait(updater)
        self.assertEqual([], said)
        updater, said = self.pretend_updater(check=lambda: QTest.qWait(200))
        updater.look()
        updater.look()
        self.assertEqual("An update is already being checked or downloaded.", said[-1])
        self.wait(updater)
        self.window._update = None
        self.window._offer_update()

    def test_check_now_keeps_the_changes_made_in_settings(self):
        dialog = self.window.settings_dialog()
        dialog.check_updates.setChecked(False)
        dialog.theme.setCurrentIndex(dialog.theme.findData("light"))
        self.window.updater = self.pretend_updater()[0]
        dialog._check_now()
        self.assertEqual(QDialog.Accepted, dialog.result())
        self.window.apply_settings(dialog)
        self.assertEqual(("light", False), (self.window.appearance.theme, self.window.appearance.check_updates))

    def test_text_size_scales_every_font(self):
        self.assertIn("font-size: 28px", theme.style_sheet(text_scale=200))
        self.assertNotIn("font-size: 14px", theme.style_sheet(text_scale=200))

    def three_popups(self):
        for sentence in ("I cast fireball", "the owlbear attacks you", "I want to grapple", "grab your shield"):
            self.window.hear(sentence)
            self.now += 25

    def test_every_layout_shows_the_cards_and_the_suggestion(self):
        self.three_popups()
        for kind in layouts.NAMES:
            self.window.set_layout(kind)
            self.application.processEvents()
            shown = " ".join(
                [item.text() for item in self.window.view.findChildren(QLabel)]
                + [item.text() for item in self.window.view.findChildren(QPushButton)]
            )
            for name in ("Grappled", "Shield"):
                self.assertIn(name, shown, kind)
            if kind in (layouts.STACKED, layouts.GRID, layouts.COMPACT):
                for name in ("Fireball", "Owlbear"):
                    self.assertIn(name, shown, kind)
            self.assertEqual(3, len(self.window.engine.open), kind)

    def test_player_mode_hides_dm_data_in_every_layout(self):
        self.window.hear("the owlbear attacks you")
        self.window.switch_mode()
        for kind in layouts.NAMES:
            self.window.set_layout(kind)
            if kind == layouts.TICKER:
                self.window.view.toggle(("monster:owlbear",))
            self.application.processEvents()
            shown = " ".join(item.text() for item in self.window.scroll.widget().findChildren(QLabel))
            self.assertIn("Owlbear", shown, kind)
            for secret in ("ARMOR CLASS", "HIT POINTS", "Beak"):
                self.assertNotIn(secret, shown, kind)

    def test_small_layouts_stay_on_top_and_lead_back(self):
        self.window.set_layout(layouts.GRID)
        self.window.set_layout(layouts.COMPACT)
        self.assertTrue(self.window.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertFalse(self.window.header.isVisibleTo(self.window))
        self.window.leave_small_layout()
        self.assertEqual(layouts.GRID, self.window.appearance.layout)
        self.assertFalse(self.window.windowFlags() & Qt.WindowStaysOnTopHint)

    def test_ticker_opens_and_closes_a_card(self):
        self.window.show()
        self.application.processEvents()
        self.window.set_layout(layouts.TICKER)
        self.window.hear("I cast fireball")
        self.assertEqual(layouts.TICKER_HEIGHT, self.window.height())
        self.window.view.toggle(("spell:fireball",))
        self.assertEqual(layouts.TICKER_OPEN_HEIGHT, self.window.height())
        self.window.dismiss_ids(("spell:fireball",))
        self.assertEqual((None, layouts.TICKER_HEIGHT), (self.window.view.opened, self.window.height()))

    def test_pack_text_cannot_bring_in_pictures_or_html(self):
        self.assertEqual("a  b c", self.presenter.safe_markdown('a ![x](/home/me/secret.png) <img src="y">b <b>c</b>'))


if __name__ == "__main__":
    unittest.main()
