"""What first-run setup needs to ask of the machine. Only download() uses the network."""

import os
import time

from mutterquill.speech import engine

SIZES_MB = {"tiny.en": 75, "base.en": 145, "small.en": 480}
SLOW_SECONDS = 3.0
BENCHMARK_AUDIO_SECONDS = 4


class Discard:
    """A queue that throws audio away, for level tests: nothing is kept or transcribed."""

    def put(self, source, chunk):
        pass


class SpeechSetup:
    """The real checks. The setup screen takes any object with these methods."""

    def __init__(self, models_dir):
        self.models_dir = models_dir

    def hardware(self):
        return engine.detect_hardware()

    def is_downloaded(self, model):
        from faster_whisper import download_model

        try:
            download_model(model, cache_dir=str(self.models_dir), local_files_only=True)
        except Exception:  # noqa: BLE001 - any failure means "not usable yet"
            return False
        return True

    def download(self, model):
        from faster_whisper import download_model

        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        download_model(model, cache_dir=str(self.models_dir))

    def benchmark(self, model):
        """Seconds to process a short stretch of noise: a stand-in for the delay after someone speaks."""
        import dataclasses

        import numpy

        hardware = dataclasses.replace(self.hardware(), model=model)
        speech = engine.FasterWhisperEngine(self.models_dir, hardware)
        noise = numpy.random.default_rng(1).normal(0, 0.02, engine.SAMPLE_RATE * BENCHMARK_AUDIO_SECONDS)
        start = time.perf_counter()
        speech.time_once(noise.astype(numpy.float32))
        return time.perf_counter() - start

    def level_monitor(self, source):
        """A started capture whose .chunker.level and .error can be read, and which has stop()."""
        from mutterquill.speech import capture

        monitor = capture.Capture(source, Discard())
        monitor.start()
        return monitor
