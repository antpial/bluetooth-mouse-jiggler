"""Testy modelu stanu okienka (bez wyświetlania okna)."""

import unittest
from pathlib import Path

from jiggler.gui.model import (Device, StatusTracker, compact_log_line, format_interval,
                               parse_paired)
from jiggler.gui.system import UNIT_PAIR, UNIT_RUN

from . import in_language

SOURCES = Path(__file__).parent.parent / "jiggler" / "bluetooth"
ON = {UNIT_RUN: "active", UNIT_PAIR: "inactive"}


class StatusTrackerTest(unittest.TestCase):
    def test_markers_match_messages_logged_by_jiggler(self):
        code = (SOURCES / "hidp.py").read_text() + (SOURCES / "bluez.py").read_text()
        for marker in (StatusTracker.STARTED, StatusTracker.CONNECTED, StatusTracker.DISCONNECTED,
                       StatusTracker.PAIRING_ON, StatusTracker.PAIRING_OFF):
            for text in marker:  # obie wersje językowe
                with self.subTest(marker=text):
                    self.assertIn(text, code)

    def test_connection_lifecycle_in_english(self):
        t = StatusTracker()
        t.feed("... INFO jiggler.bluetooth.hidp: Waiting for slave AA:BB:CC:DD:EE:FF (or dialing it myself)")
        self.assertEqual(t.status(ON).tone, "waiting")
        t.feed("... INFO jiggler.bluetooth.hidp: Connected to slave AA:BB:CC:DD:EE:FF")
        self.assertEqual(t.status(ON).tone, "connected")
        self.assertEqual(t.connected_to, "AA:BB:CC:DD:EE:FF")
        t.feed("... WARNING jiggler.bluetooth.hidp: Disconnected: slave disconnected")
        self.assertEqual(t.status(ON).tone, "waiting")

    def test_status_text_follows_language(self):
        t = StatusTracker()
        off = {UNIT_RUN: "inactive", UNIT_PAIR: "inactive"}
        self.assertEqual(t.status(off).title, "Resting")
        with in_language("pl"):
            self.assertEqual(t.status(off).title, "Odpoczywa")

    def test_connection_lifecycle_in_polish(self):
        t = StatusTracker()
        t.feed("... INFO jiggler.bluetooth.hidp: Czekam na slave'a AA:BB:CC:DD:EE:FF")
        self.assertEqual(t.status(ON).tone, "waiting")
        t.feed("... INFO jiggler.bluetooth.hidp: Połączono ze slave'em AA:BB:CC:DD:EE:FF")
        self.assertEqual(t.status(ON).tone, "connected")
        self.assertIn("AA:BB:CC:DD:EE:FF", t.status(ON).detail)
        t.feed("... WARNING jiggler.bluetooth.hidp: Rozłączono: slave się rozłączył")
        self.assertEqual(t.status(ON).tone, "waiting")

    def test_stopped_and_failed_services(self):
        t = StatusTracker()
        self.assertEqual(t.status({UNIT_RUN: "inactive", UNIT_PAIR: "inactive"}).tone, "off")
        self.assertEqual(t.status({UNIT_RUN: "failed", UNIT_PAIR: "inactive"}).tone, "error")


class ParsePairedTest(unittest.TestCase):
    def test_parses_devices_and_skips_noise(self):
        output = ("Device 11:22:33:44:55:66 Office-PC\n"
                  "Agent registered\n"
                  "Device AA:BB:CC:DD:EE:FF Laptop z spacjami\n")
        self.assertEqual(parse_paired(output), [
            Device("11:22:33:44:55:66", "Office-PC"),
            Device("AA:BB:CC:DD:EE:FF", "Laptop z spacjami"),
        ])


class FormatIntervalTest(unittest.TestCase):
    def test_human_readable_intervals(self):
        self.assertEqual(format_interval(12), "every 12 s")
        self.assertEqual(format_interval(150), "every 2 min 30 s")
        with in_language("pl"):
            self.assertEqual(format_interval(12), "co 12 s")
            self.assertEqual(format_interval(150), "co 2 min 30 s")
            self.assertEqual(format_interval(300), "co 5 min")


class CompactLogLineTest(unittest.TestCase):
    def test_shortens_jiggler_lines_and_marks_warnings(self):
        self.assertEqual(compact_log_line("2026-12-23 14:18:19,636 INFO    jiggler.power: Blokada"),
                         "14:18:19  Blokada")
        self.assertEqual(compact_log_line("2026-12-23 14:18:19,636 WARNING jiggler.jiggler: Slave"),
                         "14:18:19  ⚠ Slave")
        self.assertEqual(compact_log_line("Started jiggler.service"), "Started jiggler.service")


if __name__ == "__main__":
    unittest.main()
