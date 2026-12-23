"""Transport Bluetooth: master udaje mysz Bluetooth Classic (HID).

Składa dwa klocki:
    BluezSession     (bluez.py): rekord SDP, adapter, agent parowania; przez D-Bus
    BluetoothHidLink (hidp.py):  własne gniazda L2CAP i protokół HIDP

    with BluetoothMouse(pair=True) as link:
        link.send_report(...)
"""

import logging
from contextlib import ExitStack
from typing import Callable

from ..i18n import tr
from .hidp import BluetoothError, BluetoothHidLink

__all__ = ["BluetoothError", "BluetoothMouse"]

log = logging.getLogger(__name__)


class BluetoothMouse:
    def __init__(self, adapter: str = "hci0", host: str | None = None, pair: bool = False,
                 on_connected: Callable[[str], None] | None = None):
        self._adapter = adapter
        self._host = host
        self._pair = pair
        self._on_connected = on_connected
        self._session = None

    def __enter__(self) -> BluetoothHidLink:
        try:
            # Import dopiero tutaj: tryb --dry-run nie potrzebuje D-Bus.
            from .bluez import BluezSession
        except ImportError as e:
            raise BluetoothError(tr(
                f"D-Bus libraries are missing ({e.name}): sudo apt install python3-dbus python3-gi",
                f"Brak bibliotek D-Bus ({e.name}): sudo apt install python3-dbus python3-gi")) from e
        from .sdp import build_service_record

        # Gniazda L2CAP otwieramy przed rejestracją w BlueZ, żeby od razu
        # wykryć konflikt z wtyczką 'input' i nie zmieniać niepotrzebnie adaptera.
        # pop_all(): jeśli któryś krok się wywali, poprzednie zostaną posprzątane.
        with ExitStack() as stack:
            link = stack.enter_context(BluetoothHidLink(host=self._host, on_connected=self._connected))
            self._session = stack.enter_context(
                BluezSession(self._adapter, build_service_record(), self._pair))
            if not self._host and not self._pair:
                self._use_paired_as_fallback(link)
            self._stack = stack.pop_all()
        return link

    def _use_paired_as_fallback(self, link: BluetoothHidLink) -> None:
        """Nie pamiętamy slave'a: próbujemy po kolei każdego sparowanego."""
        paired = self._session.paired_addresses()
        if paired:
            log.info(tr("No remembered slave, trying the paired ones: %s",
                        "Nie pamiętam slave'a, próbuję sparowanych: %s"), ", ".join(paired))
            link.set_fallback_hosts(paired)
        else:
            log.warning(tr("No paired devices: pair a slave first",
                           "Brak sparowanych urządzeń: najpierw sparuj slave'a"))

    def _connected(self, host: str) -> None:
        # Pierwsze połączenie kończy parowanie: nikt więcej nie powinien się sparować.
        if self._session:
            self._session.end_pairing()
        if self._on_connected:
            self._on_connected(host)

    def __exit__(self, *exc) -> None:
        self._stack.close()
