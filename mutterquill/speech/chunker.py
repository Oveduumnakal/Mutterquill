"""Cut a continuous audio stream into chunks of speech, using loudness against a moving noise floor.

The floor is the quietest frame of the last few seconds, so steady sound such as music or a fan becomes the floor
instead of one endless chunk, while the short gaps between words keep it low during speech.
"""

from collections import deque

import numpy

from mutterquill.speech.engine import SAMPLE_RATE

FRAME = SAMPLE_RATE * 30 // 1000
MINIMUM_LEVEL = 0.008
ABOVE_FLOOR = 3.0
END_SILENCE_FRAMES = 20
MINIMUM_SPEECH_FRAMES = 8
MAXIMUM_FRAMES = 266
LEAD_IN_FRAMES = 7
FLOOR_FRAMES = 100


class Chunker:
    """Feed it blocks of any size; it returns each finished chunk (about 8 seconds at most).

    level holds the loudness of the latest frame, for a level meter.
    """

    def __init__(self):
        self.level = 0.0
        self._recent = deque(maxlen=FLOOR_FRAMES)
        self._rest = numpy.zeros(0, dtype=numpy.float32)
        self._lead = []
        self._chunk = []
        self._speech = 0
        self._silence = 0

    def feed(self, block):
        data = numpy.concatenate([self._rest, numpy.asarray(block, dtype=numpy.float32)])
        usable = len(data) - len(data) % FRAME
        self._rest = data[usable:]
        finished = []
        for start in range(0, usable, FRAME):
            chunk = self._frame(data[start:start + FRAME])
            if chunk is not None:
                finished.append(chunk)
        return finished

    def _frame(self, frame):
        self.level = float(numpy.sqrt(numpy.mean(frame * frame)))
        self._recent.append(self.level)
        loud = self.level > max(MINIMUM_LEVEL, min(self._recent) * ABOVE_FLOOR)
        if not self._chunk:
            if not loud:
                self._lead = (self._lead + [frame])[-LEAD_IN_FRAMES:]
                return None
            self._chunk, self._lead = self._lead, []
        self._chunk.append(frame)
        self._speech += loud
        self._silence = 0 if loud else self._silence + 1
        if self._silence >= END_SILENCE_FRAMES or len(self._chunk) >= MAXIMUM_FRAMES:
            return self._finish()
        return None

    def _finish(self):
        chunk = numpy.concatenate(self._chunk) if self._speech >= MINIMUM_SPEECH_FRAMES else None
        self._chunk = []
        self._speech = 0
        self._silence = 0
        return chunk
