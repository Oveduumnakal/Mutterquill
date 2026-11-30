"""First-run setup: speech model, microphone and computer audio. Every step can be skipped.

Nothing is recorded until a test button is pressed, and test audio is thrown away.
"""

import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from mutterquill.speech import pipeline
from mutterquill.speech.setup_checks import SIZES_MB, SLOW_SECONDS
from mutterquill.ui.settings_dialog import combo
from mutterquill.ui.widgets import button, label

HEARD_LEVEL = 0.02
_SOURCES = {
    pipeline.MICROPHONE: (
        "Check your microphone",
        "Press Start, then speak normally. The bar should move while you talk.",
        "Your microphone is working.",
    ),
    pipeline.COMPUTER: (
        "Check Discord and computer audio",
        "Wear headphones. Press Start, then play something, or have someone talk in Discord. This records what your "
        "computer plays, so any other program's sound is heard too.",
        "Computer audio is being picked up.",
    ),
}


class _Job(QObject):
    """Run one slow task off the window's thread. done carries (result, error message)."""

    done = Signal(object, str)

    def start(self, task):
        def work():
            try:
                self.done.emit(task(), "")
            except Exception as error:  # noqa: BLE001 - shown to the user
                self.done.emit(None, str(error) or type(error).__name__)

        threading.Thread(target=work, daemon=True).start()


class _AudioPage(QWidget):
    def __init__(self, source, setup):
        super().__init__()
        self.source = source
        self._setup = setup
        self._monitor = None
        self.heard = False
        title, how, self._success = _SOURCES[source]
        column = QVBoxLayout(self)
        column.addWidget(label(title, "big"))
        column.addWidget(label(how))
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        column.addWidget(self.meter)
        self.start_button = button("Start", self.toggle)
        column.addWidget(self.start_button, alignment=Qt.AlignLeft)
        self.status = label("Nothing is being recorded.", "muted")
        column.addWidget(self.status)
        column.addStretch()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.read_level)

    def toggle(self):
        if self._monitor:
            self.stop()
            return
        self.heard = False
        try:
            self._monitor = self._setup.level_monitor(self.source)
        except Exception as error:  # noqa: BLE001 - no device, no libraries
            self.status.setText(f"Could not start: {error}")
            return
        self.start_button.setText("Stop")
        self.status.setText("Listening for sound. Nothing is saved.")
        self._timer.start(100)

    def read_level(self):
        if not self._monitor:
            return
        if self._monitor.error:
            message = f"Could not record: {self._monitor.error}"
            self.stop()
            self.status.setText(message)
            return
        level = self._monitor.chunker.level
        self.meter.setValue(min(100, int(level * 700)))
        if level >= HEARD_LEVEL and not self.heard:
            self.heard = True
            self.status.setText(self._success)

    def stop(self):
        self._timer.stop()
        if self._monitor:
            self._monitor.stop()
            self._monitor = None
        self.meter.setValue(0)
        self.start_button.setText("Start")
        if not self.heard:
            self.status.setText("Nothing is being recorded.")


class _ModelPage(QWidget):
    def __init__(self, setup, current):
        super().__init__()
        self._setup = setup
        self._job = _Job()
        self._job.done.connect(self._finished)
        self.busy = False
        column = QVBoxLayout(self)
        column.addWidget(label("Get the speech model", "big"))
        column.addWidget(label(
            "Speech is turned into text on this computer. The model is downloaded once; after that no internet is "
            "needed."))
        try:
            hardware = setup.hardware()
            found = f"Found: {'NVIDIA graphics' if hardware.device == 'cuda' else 'processor only'}."
            suggested, available = hardware.model, True
        except Exception as error:  # noqa: BLE001 - speech libraries missing
            found, suggested, available = f"Speech libraries are not available: {error}", "base.en", False
        column.addWidget(label(found, "muted"))
        names = {
            name: f"{name} · about {size} MB" + (" · suggested" if name == suggested else "")
            for name, size in SIZES_MB.items()
        }
        self.model = combo(names, current or suggested)
        self.model.currentIndexChanged.connect(self.refresh)
        column.addWidget(self.model)
        self.download_button = button("Download", self.download)
        column.addWidget(self.download_button, alignment=Qt.AlignLeft)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        column.addWidget(self.progress)
        self.status = label("", "muted")
        column.addWidget(self.status)
        column.addStretch()
        self._available = available
        self.refresh()

    def chosen(self):
        return self.model.currentData()

    def refresh(self):
        have = self._available and self._setup.is_downloaded(self.chosen())
        self.download_button.setEnabled(self._available and not self.busy)
        self.download_button.setText("Test its speed" if have else "Download")
        self.status.setText("Already downloaded." if have else "")

    def download(self):
        if self.busy:
            return
        name = self.chosen()
        self.busy = True
        self.model.setEnabled(False)
        self.download_button.setEnabled(False)
        self.progress.show()
        self.status.setText("Working. A download can take a few minutes.")

        def task():
            if not self._setup.is_downloaded(name):
                self._setup.download(name)
            return self._setup.benchmark(name)

        self._job.start(task)

    def _finished(self, seconds, error):
        self.busy = False
        self.model.setEnabled(True)
        self.progress.hide()
        self.refresh()
        if error:
            self.status.setText(f"That did not work: {error}")
        elif seconds > SLOW_SECONDS:
            self.status.setText(
                f"Ready, but slow on this computer: about {seconds:.1f} seconds per phrase. A smaller model will "
                "respond sooner.")
        else:
            self.status.setText(f"Ready. About {seconds:.1f} seconds per phrase.")


class FirstRunDialog(QDialog):
    """setup is a SpeechSetup, or anything with the same methods."""

    def __init__(self, setup, mode, model="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Set up Mutterquill")
        self.resize(620, 440)
        column = QVBoxLayout(self)
        self.pages = QStackedWidget()
        column.addWidget(self.pages, 1)

        welcome = QWidget()
        inner = QVBoxLayout(welcome)
        inner.addWidget(label("Welcome to Mutterquill", "title"))
        inner.addWidget(label(
            "It listens to your table and shows rules cards. Audio and transcripts are never saved or sent anywhere."))
        inner.addWidget(label("Who is using this copy?", "heading"))
        self.mode = combo({"dm": "The DM: show everything", "player": "A player: hide DM details"}, mode)
        inner.addWidget(self.mode)
        inner.addStretch()
        self.model_page = _ModelPage(setup, model)
        self.audio_pages = [_AudioPage(source, setup) for source in (pipeline.MICROPHONE, pipeline.COMPUTER)]
        for page in (welcome, self.model_page, *self.audio_pages):
            self.pages.addWidget(page)

        row = QHBoxLayout()
        row.addWidget(button("Skip setup", self.accept))
        row.addStretch()
        self.back_button = button("Back", lambda: self.go(-1))
        self.next_button = button("Next", lambda: self.go(1))
        row.addWidget(self.back_button)
        row.addWidget(self.next_button)
        column.addLayout(row)
        for made in self.findChildren(QPushButton):
            made.setAutoDefault(False)
        self.go(0)

    def go(self, step):
        for page in self.audio_pages:
            page.stop()
        index = self.pages.currentIndex() + step
        if index >= self.pages.count():
            self.accept()
            return
        self.pages.setCurrentIndex(max(0, index))
        self.back_button.setEnabled(self.pages.currentIndex() > 0)
        self.next_button.setText("Finish" if self.pages.currentIndex() == self.pages.count() - 1 else "Next")

    def done(self, result):
        for page in self.audio_pages:
            page.stop()
        super().done(result)
