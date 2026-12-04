"""whisper.cpp through Mutterquill's C layer (packaging/whispercpp/mq_whisper.c), loaded with ctypes.

It uses the graphics chip through Vulkan when the computer has one (AMD, Intel, NVIDIA or the Steam Deck), and the
processor otherwise. Audio stays in memory.
"""

import ctypes
import os
import pathlib
import sys
from dataclasses import dataclass

from mutterquill import paths
from mutterquill.speech.engine import Word

_LIBRARIES = ("mq_whisper.dll", "whisper.dll") if sys.platform == "win32" else ("libmq_whisper.so", "libwhisper.so")


def library_folder():
    """MUTTERQUILL_WHISPERCPP if set, else the bundled folder, else build/whispercpp-libs in the source folder."""
    if os.environ.get("MUTTERQUILL_WHISPERCPP"):
        return pathlib.Path(os.environ["MUTTERQUILL_WHISPERCPP"])
    bundled = paths.RESOURCES / "whispercpp"
    return bundled if bundled.is_dir() else paths.RESOURCES / "build" / "whispercpp-libs"


def model_path(models_dir, model):
    return pathlib.Path(models_dir) / f"ggml-{model}.bin"


class _Library:
    """The two libraries, loaded once, with the argument types declared."""

    def __init__(self, folder):
        if sys.platform == "win32":
            os.add_dll_directory(str(folder))
        self.layer = ctypes.CDLL(str(folder / _LIBRARIES[0]))
        self.whisper = ctypes.CDLL(str(folder / _LIBRARIES[1]))
        layer, whisper = self.layer, self.whisper
        layer.mq_load_backends.argtypes = [ctypes.c_char_p, ctypes.c_int]
        layer.mq_gpu_count.restype = ctypes.c_int
        layer.mq_gpu_name.argtypes = [ctypes.c_int]
        layer.mq_gpu_name.restype = ctypes.c_char_p
        layer.mq_gpu_integrated.argtypes = [ctypes.c_int]
        layer.mq_gpu_integrated.restype = ctypes.c_int
        layer.mq_open.argtypes = [ctypes.c_char_p, ctypes.c_int]
        layer.mq_open.restype = ctypes.c_void_p
        layer.mq_run.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_int]
        layer.mq_close.argtypes = [ctypes.c_void_p]
        whisper.whisper_full_n_segments.argtypes = [ctypes.c_void_p]
        whisper.whisper_full_n_tokens.argtypes = [ctypes.c_void_p, ctypes.c_int]
        whisper.whisper_full_get_token_id.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        whisper.whisper_full_get_token_text.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        whisper.whisper_full_get_token_text.restype = ctypes.c_char_p
        whisper.whisper_full_get_token_p.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        whisper.whisper_full_get_token_p.restype = ctypes.c_float
        whisper.whisper_token_eot.argtypes = [ctypes.c_void_p]
        layer.mq_load_backends(str(folder).encode(), int(bool(os.environ.get("MUTTERQUILL_WHISPERCPP_LOG"))))


_loaded = None


def library():
    global _loaded
    if _loaded is None:
        _loaded = _Library(library_folder())
    return _loaded


@dataclass(frozen=True)
class Graphics:
    """A graphics device whisper.cpp can use. integrated means built into the processor."""

    name: str
    integrated: bool


def graphics():
    """The graphics devices whisper.cpp can use. Empty means the processor only."""
    found = library().layer
    return [
        Graphics(found.mq_gpu_name(i).decode("utf-8", "replace"), bool(found.mq_gpu_integrated(i)))
        for i in range(found.mq_gpu_count())
    ]


def words_from_tokens(tokens, end_of_text):
    """(id, text, probability) tokens to Words. A token starting with a space starts a new word."""
    words = []
    for token, text, probability in tokens:
        if token >= end_of_text:
            continue
        if text.startswith(" ") or not words:
            words.append([text.strip(), [probability]])
        else:
            words[-1][0] += text
            words[-1][1].append(probability)
    return [Word(text, sum(values) / len(values)) for text, values in words if text]


class WhisperCppEngine:
    """Implements the SpeechEngine interface. use_gpu False forces the processor."""

    def __init__(self, models_dir, model, threads, use_gpu=True):
        self._lib = library()
        path = model_path(models_dir, model)
        if not path.is_file():
            raise FileNotFoundError(f"the speech model {path.name} is not downloaded")
        self._threads = threads
        self._context = self._lib.layer.mq_open(str(path).encode(), int(use_gpu))
        if not self._context:
            raise RuntimeError(f"whisper.cpp could not load {path.name}")

    def transcribe(self, samples):
        import numpy

        audio = numpy.ascontiguousarray(samples, dtype=numpy.float32)
        pointer = audio.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        if self._lib.layer.mq_run(self._context, pointer, len(audio), self._threads) != 0:
            raise RuntimeError("whisper.cpp failed to transcribe")
        whisper, context = self._lib.whisper, self._context
        tokens = [
            (whisper.whisper_full_get_token_id(context, i, j),
             whisper.whisper_full_get_token_text(context, i, j).decode("utf-8", "replace"),
             whisper.whisper_full_get_token_p(context, i, j))
            for i in range(whisper.whisper_full_n_segments(context))
            for j in range(whisper.whisper_full_n_tokens(context, i))
        ]
        return words_from_tokens(tokens, whisper.whisper_token_eot(context))

    def close(self):
        if self._context:
            self._lib.layer.mq_close(self._context)
            self._context = None

    def __del__(self):
        self.close()

