"""Rekord SDP: wizytówka, którą master pokazuje slave'owi przez Bluetooth.

W Bluetooth Classic urządzenie opisuje się rekordem SDP (Service
Discovery Protocol). Slave przed
sparowaniem pyta "jakie usługi masz?" i dostaje ten rekord:
"jestem HID (UUID 0x1124), steruję na kanałach L2CAP 0x11 i 0x13,
a mój deskryptor raportu wygląda tak..." (z hid.py).

Format XML to wewnętrzny format BlueZ dla rekordów SDP.
"""

from .. import hid

HID_SERVICE_UUID = "00001124-0000-1000-8000-00805f9b34fb"

# Jak przedstawiamy się slave'owi: nazwa widoczna przy parowaniu i w SDP.
DEVICE_NAME = "Wireless Optical Mouse"
DEVICE_PROVIDER = "Generic"

PSM_CONTROL = 0x11    # kanał sterujący (handshake, SET_PROTOCOL, ...)
PSM_INTERRUPT = 0x13  # kanał przerwań (tu lecą raporty ruchu)

_RECORD_TEMPLATE = """<?xml version="1.0" encoding="UTF-8" ?>
<record>
  <!-- ServiceClassIDList: Human Interface Device -->
  <attribute id="0x0001"><sequence><uuid value="0x1124" /></sequence></attribute>

  <!-- ProtocolDescriptorList: L2CAP PSM {psm_control:#06x} -> HIDP -->
  <attribute id="0x0004"><sequence>
    <sequence><uuid value="0x0100" /><uint16 value="{psm_control:#06x}" /></sequence>
    <sequence><uuid value="0x0011" /></sequence>
  </sequence></attribute>

  <!-- BrowseGroupList: widoczny w publicznym katalogu usług -->
  <attribute id="0x0005"><sequence><uuid value="0x1002" /></sequence></attribute>

  <!-- LanguageBaseAttributeIDList: angielski, UTF-8 -->
  <attribute id="0x0006"><sequence>
    <uint16 value="0x656e" /><uint16 value="0x006a" /><uint16 value="0x0100" />
  </sequence></attribute>

  <!-- BluetoothProfileDescriptorList: HID 1.0 -->
  <attribute id="0x0009"><sequence>
    <sequence><uuid value="0x1124" /><uint16 value="0x0100" /></sequence>
  </sequence></attribute>

  <!-- AdditionalProtocolDescriptorLists: drugi kanał L2CAP {psm_interrupt:#06x} -->
  <attribute id="0x000d"><sequence><sequence>
    <sequence><uuid value="0x0100" /><uint16 value="{psm_interrupt:#06x}" /></sequence>
    <sequence><uuid value="0x0011" /></sequence>
  </sequence></sequence></attribute>

  <attribute id="0x0100"><text value="{name}" /></attribute>
  <attribute id="0x0101"><text value="Mouse" /></attribute>
  <attribute id="0x0102"><text value="{provider}" /></attribute>

  <attribute id="0x0200"><uint16 value="0x0100" /></attribute>   <!-- DeviceReleaseNumber -->
  <attribute id="0x0201"><uint16 value="0x0111" /></attribute>   <!-- ParserVersion 1.11 -->
  <attribute id="0x0202"><uint8 value="0x80" /></attribute>      <!-- Subclass: pointing device -->
  <attribute id="0x0203"><uint8 value="0x00" /></attribute>      <!-- CountryCode -->
  <attribute id="0x0204"><boolean value="true" /></attribute>    <!-- VirtualCable -->
  <attribute id="0x0205"><boolean value="true" /></attribute>    <!-- ReconnectInitiate -->

  <!-- HIDDescriptorList: 0x22 = deskryptor raportu, wartość hex z hid.py -->
  <attribute id="0x0206"><sequence><sequence>
    <uint8 value="0x22" />
    <text encoding="hex" value="{descriptor_hex}" />
  </sequence></sequence></attribute>

  <!-- HIDLANGIDBaseList: en-US -->
  <attribute id="0x0207"><sequence><sequence>
    <uint16 value="0x0409" /><uint16 value="0x0100" />
  </sequence></sequence></attribute>

  <attribute id="0x020b"><uint16 value="0x0100" /></attribute>   <!-- ProfileVersion -->
  <attribute id="0x020c"><uint16 value="0x0c80" /></attribute>   <!-- SupervisionTimeout -->
  <attribute id="0x020d"><boolean value="true" /></attribute>    <!-- NormallyConnectable -->
  <attribute id="0x020e"><boolean value="true" /></attribute>    <!-- BootDevice -->
</record>
"""


def build_service_record(name: str = DEVICE_NAME) -> str:
    return _RECORD_TEMPLATE.format(
        name=name,
        provider=DEVICE_PROVIDER,
        psm_control=PSM_CONTROL,
        psm_interrupt=PSM_INTERRUPT,
        descriptor_hex=hid.REPORT_DESCRIPTOR.hex(),
    )
