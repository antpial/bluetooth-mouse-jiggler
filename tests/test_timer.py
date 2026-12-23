"""Testy limitu czasu: parsowanie, formatowanie i wyłączanie się pętli."""

import unittest
from datetime import datetime

from jiggler.jiggler import Jiggler
from jiggler.settings import Settings
from jiggler.timer import format_remaining, format_stop_at, next_clock_time, parse_duration

from . import in_language


class ParseDurationTest(unittest.TestCase):
    def test_accepted_forms(self):
        self.assertEqual(parse_duration("90m"), 5400)
        self.assertEqual(parse_duration("2h"), 7200)
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1 h 30 min"), 5400)
        self.assertEqual(parse_duration("45s"), 45)
        self.assertEqual(parse_duration("30"), 1800)  # sama liczba = minuty

    def test_rejects_nonsense_zero_and_too_long(self):
        for text in ("", "2x", "h", "0m", "8000h"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_duration(text)


class NextClockTimeTest(unittest.TestCase):
    NOW = datetime(2026, 12, 23, 15, 0)

    def test_later_today_or_tomorrow(self):
        self.assertEqual(next_clock_time("17:30", self.NOW), datetime(2026, 12, 23, 17, 30))
        self.assertEqual(next_clock_time("7.05", self.NOW), datetime(2026, 12, 24, 7, 5))
        self.assertEqual(next_clock_time("15", self.NOW), datetime(2026, 12, 24, 15, 0))

    def test_rejects_invalid_times(self):
        for text in ("25:00", "12:60", "wpół do", ""):
            with self.subTest(text=text), self.assertRaises(ValueError):
                next_clock_time(text, self.NOW)


class FormatTest(unittest.TestCase):
    def test_remaining(self):
        self.assertEqual(format_remaining(30), "30 s")
        self.assertEqual(format_remaining(2700), "45 min")
        self.assertEqual(format_remaining(4320), "1 h 12 min")
        self.assertEqual(format_remaining(7200), "2 h")

    def test_stop_at_mentions_tomorrow(self):
        now = datetime(2026, 12, 23, 22, 0).timestamp()
        self.assertEqual(format_stop_at(now + 3600, now), "at 23:00 (in 1 h)")
        self.assertEqual(format_stop_at(now + 9 * 3600, now), "tomorrow at 07:00 (in 9 h)")
        with in_language("pl"):
            self.assertEqual(format_stop_at(now + 3600, now), "o 23:00 (za 1 h)")
            self.assertEqual(format_stop_at(now + 9 * 3600, now), "jutro o 07:00 (za 9 h)")

    def test_errors_follow_language(self):
        with self.assertRaisesRegex(ValueError, "No such time"):
            next_clock_time("25:00", datetime(2026, 12, 23, 15, 0))
        with in_language("pl"), self.assertRaisesRegex(ValueError, "Nie ma takiej godziny"):
            next_clock_time("25:00", datetime(2026, 12, 23, 15, 0))


class FakeClock:
    def __init__(self, now: float):
        self.now = now

    def __call__(self) -> float:
        return self.now


class Watcher:
    def __init__(self, s: Settings):
        self.s = s

    def current(self) -> Settings:
        return self.s

    def poll(self) -> bool:
        return False


class NullSink:
    def send(self, move) -> bool:
        return True


class JigglerTimeLimitTest(unittest.TestCase):
    def test_stops_when_time_is_up(self):
        clock = FakeClock(1000.0)
        j = Jiggler(NullSink(), Watcher(Settings(interval=600, stop_at=1010.0)), clock=clock)
        clock.now = 1011.0
        self.assertFalse(j._wait_pause())  # False = koniec pracy

    def test_ignores_limit_left_over_from_before_start(self):
        clock = FakeClock(1000.0)
        j = Jiggler(NullSink(), Watcher(Settings(stop_at=900.0)), clock=clock)
        self.assertIsNone(j._stop_at())
        self.assertFalse(j._time_is_up())


if __name__ == "__main__":
    unittest.main()
