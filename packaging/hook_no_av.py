"""Stand in for PyAV in packaged builds.

faster-whisper imports "av" to decode audio files. Mutterquill only hands it raw samples, so the library and its
FFmpeg codecs are left out of the build.
"""

import sys
import types


def _missing(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise RuntimeError(f"audio file decoding is not part of this build (av.{name})")


stand_in = types.ModuleType("av")
stand_in.__getattr__ = _missing
sys.modules["av"] = stand_in
