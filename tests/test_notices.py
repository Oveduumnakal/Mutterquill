"""The license notices cover the runtime libraries. Skipped parts need the libraries installed."""

import importlib.util
import pathlib
import runpy
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
READY = all(importlib.util.find_spec(name) for name in ("packaging", "faster_whisper", "PySide6", "soundcard"))

if READY:

    class NoticesTest(unittest.TestCase):
        def test_every_runtime_library_has_a_license_and_av_is_left_out(self):
            tool = runpy.run_path(str(ROOT / "tools" / "third_party_notices.py"), run_name="notices")
            libraries = tool["bundled_libraries"]()
            self.assertNotIn("av", libraries)
            text = tool["build"]()
            for name in ("faster-whisper", "ctranslate2", "PySide6_Essentials", "numpy", "Silero", "CC-BY"):
                self.assertIn(name, text)
