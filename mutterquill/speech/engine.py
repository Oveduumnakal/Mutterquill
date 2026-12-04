"""The speech engine interface, and the choice of model and device for this computer.

The engine is whisper.cpp (mutterquill/speech/whispercpp.py). Another engine only has to provide transcribe().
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
    """The model and device to use on this machine. graphics names the graphics device, or "" for the processor."""

    model: str
    device: str
    threads: int
    graphics: str = ""


def choose_hardware(graphics, logical_cpus):
    """A separate graphics card runs small.en; graphics built into the processor run base.en, as does a processor
    with 8 or more threads. Smaller processors get tiny.en. Measured on a Steam Deck; drafts elsewhere.

    graphics is a list of whispercpp.Graphics.
    """
    threads = max(1, logical_cpus // 2)
    if graphics:
        best = next((device for device in graphics if not device.integrated), graphics[0])
        return Hardware("base.en" if best.integrated else "small.en", "gpu", threads, best.name)
    return Hardware("base.en" if logical_cpus >= 8 else "tiny.en", "cpu", threads)


def detect_hardware():
    from mutterquill.speech import whispercpp

    return choose_hardware(whispercpp.graphics(), os.cpu_count() or 2)


def create(models_dir, hardware):
    """The engine for this hardware. Raises FileNotFoundError when the model is not downloaded."""
    from mutterquill.speech import whispercpp

    return whispercpp.WhisperCppEngine(models_dir, hardware.model, hardware.threads, hardware.device == "gpu")
