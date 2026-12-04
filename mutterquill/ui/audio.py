"""Run capture and speech-to-text off the window's thread and report back with signals."""

import dataclasses
import threading

from PySide6.QtCore import QObject, Signal

from mutterquill.speech import pipeline


class AudioController(QObject):
    """Nothing is recorded until start() is called. heard carries a list of words; failed carries a message."""

    heard = Signal(object)
    failed = Signal(str, str)
    status = Signal(str)

    def __init__(self, models_dir, download=False):
        super().__init__()
        self.model = ""
        self._models_dir = models_dir
        self._download = download
        self._captures = {}
        self._queue = None
        self._worker = None

    def start(self, source):
        try:
            from mutterquill.speech import capture
        except ImportError:
            self.failed.emit(source, "Speech libraries are not installed (see requirements.txt).")
            return
        if self._worker is None or not self._worker.is_alive():
            self._queue = pipeline.ChunkQueue()
            self._worker = threading.Thread(target=self._work, args=(self._queue,), daemon=True)
            self._worker.start()
        self._captures[source] = capture.Capture(source, self._queue)
        self._captures[source].start()

    def stop(self, source):
        recorder = self._captures.pop(source, None)
        if recorder:
            recorder.stop()

    def level(self, source):
        recorder = self._captures.get(source)
        if recorder is None:
            return 0.0
        if recorder.error:
            self.stop(source)
            self.failed.emit(source, f"Audio stopped: {recorder.error}")
            return 0.0
        return recorder.chunker.level

    def close(self):
        for source in list(self._captures):
            self.stop(source)
        if self._queue:
            self._queue.close()

    def _work(self, queue):
        try:
            from mutterquill.speech import engine, setup_checks

            hardware = engine.detect_hardware()

            def load(model):
                chosen = dataclasses.replace(hardware, model=model) if model else hardware
                if self._download and not setup_checks.SpeechSetup(self._models_dir).is_downloaded(chosen.model):
                    self.status.emit(f"Downloading the {chosen.model} speech model…")
                    setup_checks.download_model(self._models_dir, chosen.model)
                self.status.emit("Loading the speech model…")
                made = engine.create(self._models_dir, chosen)
                self.status.emit("Listening on the graphics chip." if chosen.device == "gpu" else "Listening.")
                return made

            speech = pipeline.ModelSwitch(load, lambda: self.model)
            speech.ensure()
            while pipeline.transcribe_next(queue, speech, lambda _, words: self.heard.emit(words)):
                pass
        except Exception as error:  # noqa: BLE001 - shown to the user, whatever the libraries raise
            hint = "" if self._download else " Open Settings and run setup to download the speech model."
            for source in list(self._captures):
                self.failed.emit(source, f"Speech engine failed: {error}.{hint}")
