"""Logika okienka bez Tk: łatwa do testowania (tests/test_gui.py)."""

import re
from dataclasses import dataclass

from ..bluetooth.sdp import DEVICE_NAME


@dataclass(frozen=True)
class Status:
    title: str
    detail: str
    tone: str  # "off" | "waiting" | "connected" | "pairing" | "error" (kolor: theme.TONES)


class StatusTracker:
    """Śledzi stan połączenia na podstawie komunikatów jigglera z logu.

    Opiera się na treści komunikatów z hidp.py i bluez.py; jeśli je zmienisz,
    popraw też znaczniki poniżej (pilnuje tego test w tests/test_gui.py).
    """

    STARTED = "Czekam"                    # nowy proces jigglera
    CONNECTED = "Połączono ze slave'em"
    DISCONNECTED = "Rozłączono"
    PAIRING_ON = "Tryb parowania"
    PAIRING_OFF = "Parowanie zakończone"

    def __init__(self):
        self.connected_to: str | None = None
        self.pairing = False

    def feed(self, line: str) -> None:
        if self.STARTED in line:
            self.connected_to, self.pairing = None, False
        elif self.CONNECTED in line:
            self.connected_to = line.rsplit(" ", 1)[-1]
        elif self.DISCONNECTED in line:
            self.connected_to = None
        elif self.PAIRING_ON in line:
            self.pairing = True
        elif self.PAIRING_OFF in line:
            self.pairing = False

    def status(self, states: dict[str, str]) -> Status:
        if not any(is_running(s) for s in states.values()):
            if "failed" in states.values():
                return Status("Coś poszło nie tak", "Szczegóły znajdziesz w logu poniżej.", "error")
            return Status("Odpoczywa", "Jiggler jest wyłączony.", "off")
        if self.connected_to:
            return Status("Działa", f"Połączony z {self.connected_to}", "connected")
        if self.pairing:
            return Status("Parowanie",
                          f"Na drugim komputerze dodaj urządzenie Bluetooth „{DEVICE_NAME}”.",
                          "pairing")
        return Status("Szuka połączenia", "Czekam na drugi komputer…", "waiting")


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
    """12 -> "co 12 s", 150 -> "co 2 min 30 s", 300 -> "co 5 min"."""
    seconds = round(seconds)
    if seconds < 60:
        return f"co {seconds} s"
    minutes, rest = divmod(seconds, 60)
    return f"co {minutes} min" + (f" {rest} s" if rest else "")


def round_interval(seconds: float) -> float:
    """Wygodne wartości dla suwaka: do minuty co 1 s, potem co 5 s."""
    return float(round(seconds) if seconds < 60 else round(seconds / 5) * 5)
