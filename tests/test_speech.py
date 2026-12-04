"""Chunking, queue order and the hand-off to the card engine, with made-up audio and a fake engine."""

import unittest

try:
    import numpy
except ImportError:
    numpy = None

from mutterquill.engine import CardEngine
from mutterquill.matcher import Matcher


@unittest.skipIf(numpy is None, "numpy is not installed")
class SpeechTest(unittest.TestCase):
    def setUp(self):
        from mutterquill.speech import chunker, engine, pipeline

        self.chunker, self.engine, self.pipeline = chunker, engine, pipeline

    def tone(self, seconds, level=0.2):
        count = int(seconds * self.engine.SAMPLE_RATE)
        return (level * numpy.sin(numpy.arange(count) * 0.3)).astype(numpy.float32)

    def silence(self, seconds):
        return numpy.zeros(int(seconds * self.engine.SAMPLE_RATE), dtype=numpy.float32)

    def chunks(self, audio, block=1600):
        cutter = self.chunker.Chunker()
        return [chunk for start in range(0, len(audio), block) for chunk in cutter.feed(audio[start:start + block])]

    def test_one_phrase_gives_one_chunk(self):
        audio = numpy.concatenate([self.silence(1), self.tone(1), self.silence(1)])
        found = self.chunks(audio, block=1234)
        self.assertEqual(1, len(found))
        self.assertAlmostEqual(1.8, len(found[0]) / self.engine.SAMPLE_RATE, delta=0.2)

    def test_silence_and_short_clicks_give_nothing(self):
        audio = numpy.concatenate([self.silence(1), self.tone(0.05), self.silence(1)])
        self.assertEqual([], self.chunks(audio))

    def speech(self, seconds):
        """Syllables with the short gaps real speech has."""
        syllable = numpy.concatenate([self.tone(0.25), self.silence(0.1)])
        return numpy.tile(syllable, int(seconds / 0.35) + 1)[:int(seconds * self.engine.SAMPLE_RATE)]

    def test_long_speech_is_cut(self):
        found = self.chunks(numpy.concatenate([self.speech(20), self.silence(1)]))
        self.assertEqual(3, len(found))
        self.assertLessEqual(max(len(chunk) for chunk in found), 8 * self.engine.SAMPLE_RATE)

    def test_steady_sound_becomes_the_floor_and_speech_over_it_is_still_heard(self):
        music = self.tone(30, level=0.05)
        found = self.chunks(numpy.concatenate([self.silence(1), music]))
        self.assertEqual(1, len(found))
        self.assertLess(len(found[0]) / self.engine.SAMPLE_RATE, 5)
        talk = numpy.concatenate([music[:16000 * 5], music[:16000 * 2] + self.speech(2), music[:16000 * 2]])
        self.assertEqual(1, len(self.chunks(talk)))

    def test_a_new_model_is_loaded_when_the_choice_changes(self):
        loaded = []
        wanted = ["tiny.en"]

        class Fake:
            def __init__(self, model):
                loaded.append(model)
                self.model = model

            def transcribe(self, samples):
                return [self.model]

        switch = self.pipeline.ModelSwitch(Fake, lambda: wanted[0])
        self.assertEqual(["tiny.en"], switch.transcribe(None))
        wanted[0] = "base.en"
        self.assertEqual(["base.en"], switch.transcribe(None))
        switch.transcribe(None)
        self.assertEqual(["tiny.en", "base.en"], loaded)

    def test_microphone_goes_first_and_stale_chunks_are_dropped(self):
        now = [0.0]
        queue = self.pipeline.ChunkQueue(clock=lambda: now[0], maximum_age=10)
        queue.put(self.pipeline.COMPUTER, "old")
        now[0] = 15
        queue.put(self.pipeline.COMPUTER, "theirs")
        queue.put(self.pipeline.MICROPHONE, "mine")
        order = [queue.get(wait=False)[1], queue.get(wait=False)[1], queue.get(wait=False)]
        self.assertEqual((["mine", "theirs", None], 1), (order, queue.dropped))

    def test_heard_words_reach_the_card_engine_with_their_certainty(self):
        cards = [{"id": "spell:fireball", "name": "Fireball", "category": "spell"}]
        table = CardEngine(cards, Matcher(cards))
        word = self.engine.Word

        class Fake:
            def transcribe(self, samples):
                return [word("Fireball.", 0.2)]

        queue = self.pipeline.ChunkQueue()
        queue.put(self.pipeline.MICROPHONE, "chunk")
        self.pipeline.transcribe_next(
            queue, Fake(), lambda source, words: self.pipeline.hear_words(table, words, 0), wait=False
        )
        self.assertEqual(([], 1), (table.open, len(table.tray)))

    def test_loopback_is_found_by_either_platform_name(self):
        from mutterquill.speech.capture import find_loopback

        def device(identifier, loopback):
            return type("Device", (), {"id": identifier, "isloopback": loopback})()

        for name in ("speaker", "speaker.monitor"):
            devices = [device("speaker", False), device("other.monitor", True), device(name, True)]
            self.assertIs(devices[2], find_loopback("speaker", devices))
        with self.assertRaises(LookupError):
            find_loopback("speaker", [device("speaker", False)])

    def test_hardware_choice(self):
        self.assertEqual("cuda", self.engine.choose_hardware(1, 8).device)
        self.assertEqual(("base.en", "cpu"), (self.engine.choose_hardware(0, 8).model, "cpu"))
        self.assertEqual("tiny.en", self.engine.choose_hardware(0, 4).model)


if __name__ == "__main__":
    unittest.main()
