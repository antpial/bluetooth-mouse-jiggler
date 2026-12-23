"""Warstwa protokołu HID: jak wygląda "mysz" z punktu widzenia slave'a.

Slave nie wie nic o Pythonie ani o laptopie. Widzi tylko urządzenie HID,
które w deskryptorze raportu (REPORT_DESCRIPTOR) zadeklarowało:
"jestem myszą z 3 przyciskami, osiami X/Y i kółkiem, wszystko względne".
Potem co jakiś czas dostaje 4-bajtowe raporty z przesunięciem.
"""

import struct

# Deskryptor raportu HID. Kodowanie: (prefiks elementu, wartość).
# Ten sam układ ma praktycznie każda zwykła mysz (USB i Bluetooth, boot protocol).
REPORT_DESCRIPTOR = bytes([
    0x05, 0x01,  # Usage Page (Generic Desktop)
    0x09, 0x02,  # Usage (Mouse)
    0xA1, 0x01,  # Collection (Application)
    0x09, 0x01,  #   Usage (Pointer)
    0xA1, 0x00,  #   Collection (Physical)
    # --- bajt 0: przyciski (3 bity) + 5 bitów wypełnienia ---
    0x05, 0x09,  #     Usage Page (Button)
    0x19, 0x01,  #     Usage Minimum (Button 1)
    0x29, 0x03,  #     Usage Maximum (Button 3)
    0x15, 0x00,  #     Logical Minimum (0)
    0x25, 0x01,  #     Logical Maximum (1)
    0x95, 0x03,  #     Report Count (3)
    0x75, 0x01,  #     Report Size (1 bit)
    0x81, 0x02,  #     Input (Data, Variable, Absolute)
    0x95, 0x01,  #     Report Count (1)
    0x75, 0x05,  #     Report Size (5 bitów)
    0x81, 0x03,  #     Input (Constant) - wypełnienie
    # --- bajty 1..3: X, Y, kółko jako int8 ze znakiem ---
    0x05, 0x01,  #     Usage Page (Generic Desktop)
    0x09, 0x30,  #     Usage (X)
    0x09, 0x31,  #     Usage (Y)
    0x09, 0x38,  #     Usage (Wheel)
    0x15, 0x81,  #     Logical Minimum (-127)
    0x25, 0x7F,  #     Logical Maximum (127)
    0x75, 0x08,  #     Report Size (8 bitów)
    0x95, 0x03,  #     Report Count (3)
    0x81, 0x06,  #     Input (Data, Variable, Relative)
    0xC0,        #   End Collection
    0xC0,        # End Collection
])

REPORT_LENGTH = 4   # bajty: [przyciski, dx, dy, kółko]

_AXIS_MIN, _AXIS_MAX = -127, 127


def _clamp(value: int) -> int:
    return max(_AXIS_MIN, min(_AXIS_MAX, value))


def encode_report(dx: int, dy: int, buttons: int = 0, wheel: int = 0) -> bytes:
    """Zamienia ruch na surowy raport HID (dokładnie REPORT_LENGTH bajtów)."""
    return struct.pack("<Bbbb", buttons & 0x07, _clamp(dx), _clamp(dy), _clamp(wheel))
