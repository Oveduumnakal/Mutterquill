"""Saved choices survive a round trip, and a damaged file never stops the app."""

import pathlib
import tempfile
import unittest

from mutterquill import engine, preferences, views


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = pathlib.Path(folder.name) / "settings.json"

    def test_round_trip(self):
        settings = engine.Settings(
            mode=views.PLAYER, sensitivity=0.8, ignored={"spell:web"}, identified={"magic_item:x"},
            focus_rule=engine.FLASH, max_open=2, categories={"spell"},
        )
        appearance = preferences.Appearance("light", 130, True, "ticker")
        preferences.save(self.path, settings, appearance)
        self.assertEqual((settings, appearance), preferences.load(self.path))

    def test_pack_unlocks_are_left_to_the_pack(self):
        settings = engine.Settings(identified={"magic_item:mine", "magic_item:loot/ring"})
        preferences.save(self.path, settings, preferences.Appearance(), {"magic_item:loot/ring"})
        self.assertEqual({"magic_item:mine"}, preferences.load(self.path)[0].identified)

    def test_mute_is_never_saved(self):
        preferences.save(self.path, engine.Settings(muted=True), preferences.Appearance())
        self.assertFalse(preferences.load(self.path)[0].muted)

    def test_missing_damaged_or_wrong_values_fall_back_to_defaults(self):
        defaults = (engine.Settings(), preferences.Appearance())
        self.assertEqual(defaults, preferences.load(self.path))
        for text in ("{", "[1]", '{"sensitivity": 9, "max_open": true, "theme": "neon", "ignored": "web",'
                     ' "text_scale": 5000, "mode": "god", "on_top": "yes", "focus_rule": 3}'):
            self.path.write_text(text, encoding="utf-8")
            self.assertEqual(defaults, preferences.load(self.path), text)


if __name__ == "__main__":
    unittest.main()
