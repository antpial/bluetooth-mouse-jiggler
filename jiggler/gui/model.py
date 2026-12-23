"""Logika okienka bez Tk: łatwa do testowania (tests/test_gui.py)."""

import re
from dataclasses import dataclass

from ..bluetooth.sdp import DEVICE_NAME
from ..i18n import both, tr


@dataclass(frozen=True)
class Status:
    title: str
    detail: str
    tone: str  # "off" | "waiting" | "connected" | "pairing" | "error" (kolor: theme.TONES)


class StatusTracker:
    """Śledzi stan połączenia na podstawie komunikatów jigglera z logu.

    Opiera się na treści komunikatów z hidp.py i bluez.py; jeśli je zmienisz,
    popraw też znaczniki poniżej (pilnuje tego test w tests/test_gui.py).
    Każdy znacznik ma obie wersje językowe: log mógł powstać przed zmianą języka.
    """

    STARTED = both("Waiting for", "Czekam")          # nowy proces jigglera
    CONNECTED = both("Connected to slave", "Połączono ze slave'em")
    DISCONNECTED = both("Disconnected", "Rozłączono")
    PAIRING_ON = both("Pairing mode", "Tryb parowania")
    PAIRING_OFF = both("Pairing finished", "Parowanie zakończone")

    def __init__(self):
        self.connected_to: str | None = None
        self.pairing = False

    def feed(self, line: str) -> None:
        def has(marker: tuple[str, ...]) -> bool:
            return any(text in line for text in marker)

        if has(self.STARTED):
            self.connected_to, self.pairing = None, False
        elif has(self.CONNECTED):
            self.connected_to = line.rsplit(" ", 1)[-1]
        elif has(self.DISCONNECTED):
            self.connected_to = None
        elif has(self.PAIRING_ON):
            self.pairing = True
        elif has(self.PAIRING_OFF):
            self.pairing = False

    def status(self, states: dict[str, str]) -> Status:
        if not any(is_running(s) for s in states.values()):
            if "failed" in states.values():
                return Status(tr("Something went wrong", "Coś poszło nie tak"),
                              tr("See the log under Details.", "Szczegóły znajdziesz w logu."),
                              "error")
            return Status(tr("Resting", "Odpoczywa"),
                          tr("The jiggler is off.", "Jiggler jest wyłączony."), "off")
        if self.connected_to:
            return Status(tr("Working", "Działa"),
                          tr(f"Connected to {self.connected_to}", f"Połączony z {self.connected_to}"),
                          "connected")
        if self.pairing:
            return Status(tr("Pairing", "Parowanie"),
                          tr(f"On the other computer, add the Bluetooth device “{DEVICE_NAME}”.",
                             f"Na drugim komputerze dodaj urządzenie Bluetooth „{DEVICE_NAME}”."),
                          "pairing")
        return Status(tr("Looking for a connection", "Szuka połączenia"),
                      tr("Waiting for the other computer…", "Czekam na drugi komputer…"), "waiting")


def is_running(unit_state: str) -> bool:
    return unit_state in ("active", "activating", "reloading")


@dataclass(frozen=True)
class Device:
    address: str
    name: str


_DEVICE_LINE = re.compile(r"^Device ([0-9A-F]{2}(?::[0-9A-F]{2}){5}) (.*)$")


def parse_paired(output: str) -> list[Device]:
    """Zamienia wynik `bluetoothctl devices Paired` na listę urządzeń."""
    devices = []
    for line in output.splitlines():
        match = _DEVICE_LINE.match(line.strip())
        if match:
            devices.append(Device(match.group(1), match.group(2)))
    return devices


_LOG_LINE = re.compile(r"^\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d),\d+ (\w+)\s+[\w.]+: (.*)$")


def compact_log_line(line: str) -> str:
    """"2026-12-23 14:18:19,636 INFO    jiggler.power: Blokada…" -> "14:18:19  Blokada…".

    Ostrzeżenia i błędy dostają znak ⚠. Inne linie (np. od systemd) zostają bez zmian.
    """
    match = _LOG_LINE.match(line)
    if not match:
        return line
    time, level, message = match.groups()
    mark = "⚠ " if level in ("WARNING", "ERROR", "CRITICAL") else ""
    return f"{time}  {mark}{message}"


def format_interval(seconds: float) -> str:
    """12 -> "every 12 s", 150 -> "every 2 min 30 s"; po polsku "co 12 s"."""
    seconds = round(seconds)
    if seconds < 60:
        amount = f"{seconds} s"
    else:
        minutes, rest = divmod(seconds, 60)
        amount = f"{minutes} min" + (f" {rest} s" if rest else "")
    return tr(f"every {amount}", f"co {amount}")


def round_interval(seconds: float) -> float:
    """Wygodne wartości dla suwaka: do minuty co 1 s, potem co 5 s."""
    return float(round(seconds) if seconds < 60 else round(seconds / 5) * 5)
