"""Testy modelu stanu okienka (bez wyświetlania okna)."""

import unittest
from pathlib import Path

from jiggler.gui import (GREEN, GREY, ORANGE, RED, Device, StatusTracker, UNIT_PAIR,
                         UNIT_RUN, parse_paired)

SOURCES = Path(__file__).parent.parent / "jiggler" / "bluetooth"
ON = {UNIT_RUN: "active", UNIT_PAIR: "inactive"}


class StatusTrackerTest(unittest.TestCase):
    def test_markers_match_messages_logged_by_jiggler(self):
        code = (SOURCES / "hidp.py").read_text() + (SOURCES / "bluez.py").read_text()
        for marker in (StatusTracker.STARTED, StatusTracker.CONNECTED, StatusTracker.DISCONNECTED,
                       StatusTracker.PAIRING_ON, StatusTracker.PAIRING_OFF):
            with self.subTest(marker=marker):
                self.assertIn(marker, code)

    def test_connection_lifecycle(self):
        t = StatusTracker()
        t.feed("... INFO jiggler.bluetooth.hidp: Czekam na slave'a AA:BB:CC:DD:EE:FF")
        self.assertEqual(t.status(ON).color, ORANGE)
        t.feed("... INFO jiggler.bluetooth.hidp: Połączono ze slave'em AA:BB:CC:DD:EE:FF")
        self.assertEqual(t.status(ON).color, GREEN)
        self.assertIn("AA:BB:CC:DD:EE:FF", t.status(ON).text)
        t.feed("... WARNING jiggler.bluetooth.hidp: Rozłączono: slave się rozłączył")
        self.assertEqual(t.status(ON).color, ORANGE)

    def test_stopped_and_failed_services(self):
        t = StatusTracker()
        self.assertEqual(t.status({UNIT_RUN: "inactive", UNIT_PAIR: "inactive"}).color, GREY)
        self.assertEqual(t.status({UNIT_RUN: "failed", UNIT_PAIR: "inactive"}).color, RED)


class ParsePairedTest(unittest.TestCase):
    def test_parses_devices_and_skips_noise(self):
        output = ("Device 11:22:33:44:55:66 Office-PC\n"
                  "Agent registered\n"
                  "Device AA:BB:CC:DD:EE:FF Laptop z spacjami\n")
        self.assertEqual(parse_paired(output), [
            Device("11:22:33:44:55:66", "Office-PC"),
            Device("AA:BB:CC:DD:EE:FF", "Laptop z spacjami"),
        ])


if __name__ == "__main__":
    unittest.main()
