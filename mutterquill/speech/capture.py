"""Record the microphone and the computer's own sound (loopback), without any virtual audio driver.

SoundCard uses PulseAudio (also provided by PipeWire) on Linux and WASAPI on Windows.
"""

import threading

from mutterquill.speech.chunker import Chunker
from mutterquill.speech.engine import SAMPLE_RATE
from mutterquill.speech.pipeline import COMPUTER, MICROPHONE

BLOCK = SAMPLE_RATE // 10


def find_loopback(speaker_id, devices):
    """The device that records what the speaker plays: same id on Windows, "<id>.monitor" on Linux."""
    wanted = (speaker_id, f"{speaker_id}.monitor")
    for device in devices:
        if device.isloopback and device.id in wanted:
            return device
    raise LookupError("no loopback device for the default speaker")


def open_device(source):
    """The default microphone, or the loopback of the default speaker."""
    import soundcard

    if source == MICROPHONE:
        return soundcard.default_microphone()
    if source == COMPUTER:
        speaker = str(soundcard.default_speaker().id)
        return find_loopback(speaker, soundcard.all_microphones(include_loopback=True))
    raise ValueError(f"unknown source {source!r}")


class Capture(threading.Thread):
    """Records one source into the queue until stop(). error holds what went wrong, if anything."""

    def __init__(self, source, queue):
        super().__init__(daemon=True, name=f"capture-{source}")
        self.source = source
        self.queue = queue
        self.chunker = Chunker()
        self.error = None
        self._stopping = threading.Event()

    def run(self):
        try:
            device = open_device(self.source)
            with device.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK) as recorder:
                while not self._stopping.is_set():
                    for chunk in self.chunker.feed(recorder.record(numframes=BLOCK)[:, 0]):
                        self.queue.put(self.source, chunk)
        except Exception as error:  # noqa: BLE001 - reported to the user, whatever the audio system raises
            self.error = error

    def stop(self):
        self._stopping.set()
