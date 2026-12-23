"""Ujścia ruchu: gdzie trafia każdy Move.

Pętla jigglera nie wie, czy pisze do Bluetootha, czy tylko do logu.
Dzięki temu można ją testować bez sprzętu (tryb --dry-run).
"""

import logging
from typing import Protocol

from . import hid
from .i18n import tr
from .patterns import Move

log = logging.getLogger(__name__)


class MouseSink(Protocol):
    def send(self, move: Move) -> bool:
        """Wysyła ruch. Zwraca False, gdy slave go teraz nie odebrał."""
        ...


class ReportLink(Protocol):
    def send_report(self, report: bytes) -> bool: ...


class BluetoothSink:
    """Przekazuje raporty HID do połączenia Bluetooth (bluetooth/hidp.py)."""

    def __init__(self, link: ReportLink):
        self._link = link

    def send(self, move: Move) -> bool:
        return self._link.send_report(hid.encode_report(move.dx, move.dy))


class LogSink:
    """Udawane ujście: tylko loguje ruchy. Do testów bez Bluetootha i bez roota."""

    def send(self, move: Move) -> bool:
        log.info(tr("[dry-run] move dx=%+d dy=%+d  report=%s", "[dry-run] ruch dx=%+d dy=%+d  raport=%s"),
                 move.dx, move.dy, hid.encode_report(move.dx, move.dy).hex(" "))
        return True
