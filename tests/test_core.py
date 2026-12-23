"""Testy logiki, która nie wymaga sprzętu. Uruchom: python3 -m unittest -v"""

import random
import unittest

from jiggler import hid
from jiggler.jiggler import Jiggler, Timing
from jiggler.patterns import PATTERNS, Move


class HidReportTest(unittest.TestCase):
    def test_report_has_declared_length(self):
        self.assertEqual(len(hid.encode_report(1, -1)), hid.REPORT_LENGTH)

    def test_negative_values_are_twos_complement(self):
        self.assertEqual(hid.encode_report(-1, 2), bytes([0x00, 0xFF, 0x02, 0x00]))

    def test_values_are_clamped_to_int8_range(self):
        self.assertEqual(hid.encode_report(500, -500), bytes([0x00, 0x7F, 0x81, 0x00]))


class PatternTest(unittest.TestCase):
    def test_every_pattern_returns_cursor_home(self):
        rng = random.Random(0)
        for name, pattern in PATTERNS.items():
            for _ in range(50):
                moves = pattern(rng)
                with self.subTest(pattern=name):
                    self.assertEqual(sum(m.dx for m in moves), 0)
                    self.assertEqual(sum(m.dy for m in moves), 0)


class RecordingSink:
    def __init__(self, jiggler_ref):
        self.moves: list[Move] = []
        self._ref = jiggler_ref

    def send(self, move: Move) -> bool:
        self.moves.append(move)
        if len(self.moves) >= len(PATTERNS["square"](random.Random())):
            self._ref[0].stop()
        return True


class JigglerLoopTest(unittest.TestCase):
    def test_loop_sends_pattern_moves_and_stops(self):
        ref = []
        sink = RecordingSink(ref)
        j = Jiggler(sink, PATTERNS["square"], Timing(interval=0, jitter=0, step_delay=0))
        ref.append(j)
        j.run()
        self.assertEqual(sink.moves, PATTERNS["square"](random.Random()))


if __name__ == "__main__":
    unittest.main()
