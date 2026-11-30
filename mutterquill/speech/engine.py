"""The speech engine interface and its faster-whisper implementation.

Another engine (sherpa-onnx, whisper.cpp) only has to provide transcribe().
"""

import os
from dataclasses import dataclass
from typing import Protocol

SAMPLE_RATE = 16000


@dataclass(frozen=True)
class Word:
    """One heard word and how sure the engine is of it, from 0 to 1."""

    text: str
    probability: float


class SpeechEngine(Protocol):
    """Anything that turns one chunk of speech into words."""

    def transcribe(self, samples):
        """samples is mono float32 audio at SAMPLE_RATE. Returns a list of Word."""


@dataclass(frozen=True)
class Hardware:
    """The model and device to use on this machine."""

    model: str
    device: str
    compute_type: str
    threads: int


def choose_hardware(cuda_devices, logical_cpus):
    """CUDA on an NVIDIA GPU, otherwise the CPU. Model names are drafts until measured on real speech."""
    threads = max(1, logical_cpus // 2)
    if cuda_devices:
        return Hardware("small.en", "cuda", "float16", threads)
    return Hardware("base.en" if logical_cpus >= 8 else "tiny.en", "cpu", "int8", threads)


def detect_hardware():
    import ctranslate2

    return choose_hardware(ctranslate2.get_cuda_device_count(), os.cpu_count() or 2)


class FasterWhisperEngine:
    """faster-whisper running locally.

    The network is used only when download is true (the first-run model download); otherwise the model must
    already be in models_dir.
    """

    def __init__(self, models_dir, hardware=None, download=False):
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        from faster_whisper import WhisperModel

        self.hardware = hardware or detect_hardware()
        self._model = WhisperModel(
            self.hardware.model,
            device=self.hardware.device,
            compute_type=self.hardware.compute_type,
            cpu_threads=self.hardware.threads,
            download_root=str(models_dir),
            local_files_only=not download,
        )

    def time_once(self, samples):
        """Run the model over audio without skipping silence, for a speed check. The result is discarded."""
        segments, _ = self._model.transcribe(samples, language="en", beam_size=1, condition_on_previous_text=False)
        list(segments)

    def transcribe(self, samples):
        segments, _ = self._model.transcribe(
            samples,
            language="en",
            beam_size=1,
            word_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=True,
        )
        return [Word(word.word.strip(), word.probability) for segment in segments for word in segment.words or []]
