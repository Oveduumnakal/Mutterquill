"""The license notices cover the runtime libraries. Skipped parts need the libraries installed."""

import importlib.util
import pathlib
import runpy
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
READY = all(importlib.util.find_spec(name) for name in ("packaging", "PySide6", "soundcard"))

if READY:

    class NoticesTest(unittest.TestCase):
        def test_every_runtime_library_has_a_license(self):
            tool = runpy.run_path(str(ROOT / "tools" / "third_party_notices.py"), run_name="notices")
            text = tool["build"]()
            for name in ("whisper.cpp", "Mozilla Foundation", "Khronos", "PySide6_Essentials", "numpy", "CC-BY"):
                self.assertIn(name, text)
            self.assertNotIn("ctranslate2", text.lower())
