"""Cut a continuous audio stream into chunks of speech, using loudness against a moving noise floor."""

import numpy

from mutterquill.speech.engine import SAMPLE_RATE

FRAME = SAMPLE_RATE * 30 // 1000
MINIMUM_LEVEL = 0.008
ABOVE_FLOOR = 3.0
END_SILENCE_FRAMES = 20
MINIMUM_SPEECH_FRAMES = 8
MAXIMUM_FRAMES = 266
LEAD_IN_FRAMES = 7


class Chunker:
    """Feed it blocks of any size; it returns each finished chunk (about 8 seconds at most).

    level holds the loudness of the latest frame, for a level meter.
    """

    def __init__(self):
        self.level = 0.0
        self._floor = MINIMUM_LEVEL / ABOVE_FLOOR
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
        loud = self.level > max(MINIMUM_LEVEL, self._floor * ABOVE_FLOOR)
        if not self._chunk:
            if not loud:
                self._floor = 0.95 * self._floor + 0.05 * self.level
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
