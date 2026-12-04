"""whisper.cpp tokens become the same Words the card engine already takes."""

import unittest

from mutterquill.speech import whispercpp
from mutterquill.speech.engine import Word

END = 50256


class TokenTest(unittest.TestCase):
    def test_tokens_join_into_words_and_special_tokens_are_dropped(self):
        tokens = [
            (END + 1, "[_BEG_]", 1.0), (10, " I", 0.9), (11, " cast", 0.8), (12, " fire", 0.6), (13, "ball", 0.4),
            (14, ".", 0.9), (END + 300, "[_TT_150]", 0.5),
        ]
        self.assertEqual(
            [Word("I", 0.9), Word("cast", 0.8), Word("fireball.", (0.6 + 0.4 + 0.9) / 3)],
            whispercpp.words_from_tokens(tokens, END),
        )

    def test_nothing_heard_gives_no_words(self):
        self.assertEqual([], whispercpp.words_from_tokens([(END, "[_EOT_]", 1.0), (5, " ", 0.2)], END))


if __name__ == "__main__":
    unittest.main()
