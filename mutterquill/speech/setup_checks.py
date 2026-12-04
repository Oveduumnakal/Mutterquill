"""What first-run setup needs to ask of the machine. Only download() uses the network."""

import dataclasses
import hashlib
import os
import pathlib
import time

from mutterquill.speech import engine

SOURCE = "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/"
MODELS = {
    "tiny.en": (77704715, "921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f"),
    "base.en": (147964211, "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002"),
    "small.en": (487614201, "c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d"),
}
SIZES_MB = {name: round(size / 1_000_000) for name, (size, _) in MODELS.items()}
SLOW_SECONDS = 3.0
BENCHMARK_AUDIO_SECONDS = 4


class Discard:
    """A queue that throws audio away, for level tests: nothing is kept or transcribed."""

    def put(self, source, chunk):
        pass


def model_file(models_dir, model):
    return pathlib.Path(models_dir) / f"ggml-{model}.bin"


def download_model(models_dir, model, opener=None):
    """Fetch a model, keeping it only if its size and SHA-256 match the list above."""
    from mutterquill import updates

    size, sha256 = MODELS[model]
    target = model_file(models_dir, model)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    digest, received = hashlib.sha256(), 0
    try:
        with (opener or updates.open_url)(SOURCE + target.name) as response, open(partial, "wb") as out:
            while block := response.read(1024 * 1024):
                received += len(block)
                if received > size:
                    break
                digest.update(block)
                out.write(block)
        if received != size or digest.hexdigest() != sha256:
            raise OSError(f"the download of {model} was incomplete or changed; try again")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


class SpeechSetup:
    """The real checks. The setup screen takes any object with these methods."""

    def __init__(self, models_dir):
        self.models_dir = models_dir

    def hardware(self):
        return engine.detect_hardware()

    def is_downloaded(self, model):
        path = model_file(self.models_dir, model)
        return path.is_file() and path.stat().st_size == MODELS[model][0]

    def download(self, model):
        download_model(self.models_dir, model)

    def benchmark(self, model):
        """Seconds to process a short stretch of noise: a stand-in for the delay after someone speaks."""
        import numpy

        speech = engine.create(self.models_dir, dataclasses.replace(self.hardware(), model=model))
        noise = numpy.random.default_rng(1).normal(0, 0.02, engine.SAMPLE_RATE * BENCHMARK_AUDIO_SECONDS)
        start = time.perf_counter()
        speech.transcribe(noise.astype(numpy.float32))
        return time.perf_counter() - start

    def level_monitor(self, source):
        """A started capture whose .chunker.level and .error can be read, and which has stop()."""
        from mutterquill.speech import capture

        monitor = capture.Capture(source, Discard())
        monitor.start()
        return monitor
