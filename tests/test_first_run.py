"""First-run setup with a pretend machine: no downloads, no recording. Skipped without PySide6."""

import os
import pathlib
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from mutterquill import paths, preferences, views

try:
    from PySide6.QtTest import QTest

    from mutterquill.speech.engine import Hardware
    from mutterquill.ui import app as ui
    from tests.qt_support import destroy_widgets
except ImportError:
    QTest = None


class FakeMonitor:
    def __init__(self):
        self.error = None
        self.stopped = False
        self.chunker = type("Level", (), {"level": 0.0})()

    def stop(self):
        self.stopped = True


class FakeSetup:
    def __init__(self, seconds=0.5, fail=""):
        self.seconds, self.fail = seconds, fail
        self.downloaded, self.monitors = set(), []

    def hardware(self):
        return Hardware("base.en", "cpu", "int8", 4)

    def is_downloaded(self, model):
        return model in self.downloaded

    def download(self, model):
        if self.fail:
            raise OSError(self.fail)
        self.downloaded.add(model)

    def benchmark(self, model):
        return self.seconds

    def level_monitor(self, source):
        self.monitors.append(FakeMonitor())
        return self.monitors[-1]


@unittest.skipIf(QTest is None, "PySide6 is not installed")
class FirstRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = ui.application([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.window = ui.build_window(folder.name)
        self.addCleanup(destroy_widgets)

    def finish_download(self, dialog):
        dialog.model_page.download()
        for _ in range(200):
            QTest.qWait(10)
            if not dialog.model_page.busy:
                return

    def test_nothing_is_downloaded_or_recorded_just_by_opening(self):
        setup = FakeSetup()
        dialog = self.window.setup_dialog(setup)
        for _ in range(3):
            dialog.go(1)
        self.assertEqual((set(), []), (setup.downloaded, setup.monitors))

    def test_download_then_speed_report(self):
        for seconds, word in ((0.5, "Ready. About 0.5"), (9.0, "slow on this computer")):
            setup = FakeSetup(seconds)
            dialog = self.window.setup_dialog(setup)
            self.finish_download(dialog)
            self.assertEqual({"base.en"}, setup.downloaded)
            self.assertIn(word, dialog.model_page.status.text())

    def test_a_failed_download_is_explained(self):
        dialog = self.window.setup_dialog(FakeSetup(fail="no internet"))
        self.finish_download(dialog)
        self.assertIn("no internet", dialog.model_page.status.text())
        self.assertTrue(dialog.model_page.download_button.isEnabled())

    def test_level_test_reports_sound_and_stops_when_leaving(self):
        setup = FakeSetup()
        dialog = self.window.setup_dialog(setup)
        page = dialog.audio_pages[0]
        dialog.go(1)
        dialog.go(1)
        page.toggle()
        setup.monitors[0].chunker.level = 0.1
        page.read_level()
        self.assertIn("working", page.status.text())
        dialog.go(1)
        self.assertTrue(setup.monitors[0].stopped)

    def test_closing_stops_a_running_test(self):
        setup = FakeSetup()
        dialog = self.window.setup_dialog(setup)
        dialog.audio_pages[1].toggle()
        dialog.reject()
        self.assertTrue(setup.monitors[0].stopped)

    def test_choices_are_kept(self):
        dialog = self.window.setup_dialog(FakeSetup())
        dialog.mode.setCurrentIndex(dialog.mode.findData("player"))
        dialog.model_page.model.setCurrentIndex(dialog.model_page.model.findData("tiny.en"))
        self.window.finish_setup(dialog)
        settings, appearance = preferences.load(self.window.preferences_path)
        self.assertEqual((views.PLAYER, "tiny.en", True),
                         (settings.mode, appearance.speech_model, appearance.setup_done))


class PathsTest(unittest.TestCase):
    def test_from_source_everything_is_in_the_project(self):
        self.assertEqual(paths.RESOURCES, pathlib.Path(__file__).resolve().parent.parent)
        self.assertEqual((paths.HOME, paths.CARDS.is_file()), (paths.RESOURCES, True))


if __name__ == "__main__":
    unittest.main()
