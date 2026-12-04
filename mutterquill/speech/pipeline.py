"""Queue speech chunks from both streams and transcribe them one at a time, microphone first."""

import heapq
import itertools
import threading
import time

MICROPHONE = "microphone"
COMPUTER = "computer"
PRIORITY = {MICROPHONE: 0, COMPUTER: 1}
MAXIMUM_AGE = 12.0


class ChunkQueue:
    """Microphone chunks leave first. Chunks that waited too long are dropped, so the app never falls far behind."""

    def __init__(self, clock=time.monotonic, maximum_age=MAXIMUM_AGE):
        self.dropped = 0
        self._clock = clock
        self._maximum_age = maximum_age
        self._items = []
        self._order = itertools.count()
        self._ready = threading.Condition()
        self._closed = False

    def put(self, source, chunk):
        with self._ready:
            heapq.heappush(self._items, (PRIORITY[source], next(self._order), self._clock(), source, chunk))
            self._ready.notify()

    def get(self, wait=True):
        """(source, chunk), or None when closed or, without waiting, empty."""
        with self._ready:
            while True:
                while self._items:
                    _, _, queued, source, chunk = heapq.heappop(self._items)
                    if self._clock() - queued <= self._maximum_age:
                        return source, chunk
                    self.dropped += 1
                if self._closed or not wait:
                    return None
                self._ready.wait()

    def close(self):
        with self._ready:
            self._closed = True
            self._items = []
            self._ready.notify_all()


class ModelSwitch:
    """A speech engine that loads its model on first use, and again when the wanted model changes.

    load(model) returns an engine; wanted() returns the model to use now.
    """

    def __init__(self, load, wanted):
        self._load = load
        self._wanted = wanted
        self._engine = None
        self._model = None

    def ensure(self):
        model = self._wanted()
        if self._engine is None or model != self._model:
            self._engine = None
            self._engine = self._load(model)
            self._model = model

    def transcribe(self, samples):
        self.ensure()
        return self._engine.transcribe(samples)


def transcribe_next(queue, engine, on_words, wait=True):
    """Transcribe one queued chunk and pass (source, words) on. Returns False when there is nothing left."""
    item = queue.get(wait)
    if item is None:
        return False
    source, chunk = item
    words = engine.transcribe(chunk)
    if words:
        on_words(source, words)
    return True


def hear_words(card_engine, words, now):
    """Hand heard words and their certainty to the card engine."""
    text = " ".join(word.text for word in words)
    certainties = [word.probability for word in words for _ in word.text.split()]
    card_engine.hear(text, now, certainties)
