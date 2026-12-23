"""Testy logiki, która nie wymaga sprzętu. Uruchom: python3 -m unittest -v"""

import json
import os
import random
import tempfile
import time
import unittest
from pathlib import Path

from jiggler import hid, settings
from jiggler.jiggler import Jiggler
from jiggler.patterns import PATTERNS, STEP_PX, TRACED, Move
from jiggler.settings import Settings, SettingsWatcher


class HidReportTest(unittest.TestCase):
    def test_report_has_declared_length(self):
        self.assertEqual(len(hid.encode_report(1, -1)), hid.REPORT_LENGTH)

    def test_negative_values_are_twos_complement(self):
        self.assertEqual(hid.encode_report(-1, 2), bytes([0x00, 0xFF, 0x02, 0x00]))

    def test_values_are_clamped_to_int8_range(self):
        self.assertEqual(hid.encode_report(500, -500), bytes([0x00, 0x7F, 0x81, 0x00]))


class PatternTest(unittest.TestCase):
    def test_every_pattern_returns_cursor_home_for_every_size(self):
        rng = random.Random(0)
        low, high = settings.LIMITS["size"]
        for name, pattern in PATTERNS.items():
            for size in range(int(low), int(high) + 1, 7):
                moves = pattern(rng, size)
                with self.subTest(pattern=name, size=size):
                    self.assertEqual(sum(m.dx for m in moves), 0)
                    self.assertEqual(sum(m.dy for m in moves), 0)

    def test_shapes_use_only_equal_axis_steps(self):
        # Gwarancja powrotu kursora mimo przyspieszenia wskaźnika (patrz patterns.py).
        for name in ("square", *TRACED):
            for size in (8, 40, 200):
                with self.subTest(pattern=name, size=size):
                    moves = PATTERNS[name](random.Random(), size)
                    self.assertTrue(moves)
                    self.assertTrue(all(sorted((abs(m.dx), abs(m.dy))) == [0, STEP_PX]
                                        for m in moves))

    def test_square_side_matches_size(self):
        moves = PATTERNS["square"](random.Random(), 100)
        self.assertEqual(sum(m.dx for m in moves if m.dx > 0), 100)
        self.assertTrue(all(abs(m.dx) + abs(m.dy) == STEP_PX for m in moves))


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "settings.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_missing_or_broken_file_gives_defaults(self):
        self.assertEqual(settings.load(self.path), Settings())
        self.path.write_text("{ to nie jest json")
        self.assertEqual(settings.load(self.path), Settings())

    def test_values_are_clamped_and_junk_ignored(self):
        self.path.write_text(json.dumps({"interval": 1, "size": 10_000, "speed": "szybko",
                                         "variance": True, "pattern": "__import__",
                                         "os.system": "rm -rf /"}))
        s = settings.load(self.path)
        self.assertEqual(s.interval, settings.LIMITS["interval"][0])
        self.assertEqual(s.size, settings.LIMITS["size"][1])
        self.assertEqual(s.speed, Settings().speed)
        self.assertEqual(s.variance, Settings().variance)
        self.assertEqual(s.pattern, Settings().pattern)

    def test_save_and_load_round_trip(self):
        original = Settings(interval=12, variance=50, size=64, speed=300, pattern="heart")
        settings.save(original, self.path)
        self.assertEqual(settings.load(self.path), original)

    def test_watcher_notices_changes_and_respects_overrides(self):
        settings.save(Settings(interval=60), self.path)
        watcher = SettingsWatcher(self.path, overrides={"size": 20, "speed": None})
        self.assertEqual((watcher.current().interval, watcher.current().size), (60, 20))
        self.assertFalse(watcher.poll())

        settings.save(Settings(interval=15, size=100), self.path)
        future = time.time() + 5  # pewna zmiana mtime nawet na szybkim dysku
        os.utime(self.path, (future, future))
        self.assertTrue(watcher.poll())
        self.assertEqual((watcher.current().interval, watcher.current().size), (15, 20))


class FakeWatcher:
    """Ustawienia bez przycinania: zerowa przerwa, żeby test trwał ułamek sekundy."""

    def current(self) -> Settings:
        return Settings(interval=0, variance=0, size=40, speed=1e9)

    def poll(self) -> bool:
        return False


class RecordingSink:
    def __init__(self, expected: int):
        self.moves: list[Move] = []
        self.expected = expected
        self.jiggler: Jiggler | None = None

    def send(self, move: Move) -> bool:
        self.moves.append(move)
        if len(self.moves) >= self.expected:
            self.jiggler.stop()
        return True


class JigglerLoopTest(unittest.TestCase):
    def test_loop_sends_pattern_moves_and_stops(self):
        expected = PATTERNS["square"](random.Random(), 40)
        sink = RecordingSink(len(expected))
        sink.jiggler = Jiggler(sink, FakeWatcher())
        sink.jiggler.run()
        self.assertEqual(sink.moves, expected)


if __name__ == "__main__":
    unittest.main()
