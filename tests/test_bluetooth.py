"""Testy części Bluetooth, które nie wymagają adaptera ani D-Bus."""

import unittest
import xml.etree.ElementTree as ET

from jiggler import hid
from jiggler.bluetooth.hidp import ControlChannel
from jiggler.bluetooth.sdp import build_service_record


class ControlChannelTest(unittest.TestCase):
    def setUp(self):
        self.ch = ControlChannel()

    def test_set_protocol_is_acknowledged_and_remembered(self):
        self.assertEqual(self.ch.handle(bytes([0x70])), bytes([0x00]))  # SET_PROTOCOL boot
        self.assertEqual(self.ch.handle(bytes([0x60])), bytes([0xA0, 0x00]))

    def test_set_idle_is_acknowledged(self):
        self.assertEqual(self.ch.handle(bytes([0x90, 0x00])), bytes([0x00]))

    def test_get_report_returns_idle_mouse_report(self):
        self.assertEqual(self.ch.handle(bytes([0x41])), bytes([0xA1]) + hid.encode_report(0, 0))

    def test_unknown_request_is_rejected(self):
        self.assertEqual(self.ch.handle(bytes([0x30])), bytes([0x03]))

    def test_virtual_cable_unplug_is_detected(self):
        self.assertTrue(ControlChannel.is_unplug(bytes([0x15])))
        self.assertFalse(ControlChannel.is_unplug(bytes([0x14])))


class SdpRecordTest(unittest.TestCase):
    def test_record_is_valid_xml_with_report_descriptor(self):
        root = ET.fromstring(build_service_record())
        values = [e.get("value") for e in root.iter("text")]
        self.assertIn(hid.REPORT_DESCRIPTOR.hex(), values)


if __name__ == "__main__":
    unittest.main()
