"""Load the built speech engine libraries from Python and transcribe whisper.cpp's sample clip (build check).

Usage: python packaging/whispercpp/check.py <library folder> <models folder> <jfk.wav> [--want-gpu]
Fails unless the words come out right; with --want-gpu, also unless a graphics device was found.
"""

import os
import pathlib
import sys
import time
import wave

import numpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
os.environ["MUTTERQUILL_WHISPERCPP"] = str(pathlib.Path(sys.argv[1]).resolve())

from mutterquill.speech import whispercpp  # noqa: E402

with wave.open(sys.argv[3]) as sound:
    audio = numpy.frombuffer(sound.readframes(sound.getnframes()), dtype=numpy.int16).astype(numpy.float32) / 32768
found = whispercpp.graphics()
print("graphics:", ", ".join(device.name for device in found) or "none, using the processor")
for use_gpu in (1, 0):
    speech = whispercpp.WhisperCppEngine(sys.argv[2], "tiny.en", 4, use_gpu)
    speech.transcribe(audio)
    start = time.perf_counter()
    words = speech.transcribe(audio)
    took = time.perf_counter() - start
    text = " ".join(word.text for word in words)
    print(f"use_gpu={use_gpu}: {took:.2f} s: {text}")
    speech.close()
    if "Americans" not in text or "country" not in text:
        sys.exit("the transcript is wrong")
if "--want-gpu" in sys.argv and not found:
    sys.exit("no graphics device was found")
