"""Rozmowa z systemem: systemctl (usługi), bluetoothctl (urządzenia), journalctl (logi).

Wszystko tu działa bez roota. Wywołania mogą chwilę trwać (polkit, Bluetooth),
więc okno uruchamia je w osobnych wątkach.
"""

import queue
import subprocess
import threading
from pathlib import Path

from ..i18n import tr
from .model import Device, parse_paired

UNIT_RUN = "jiggler.service"
UNIT_PAIR = "jiggler-pair.service"
UNITS = (UNIT_RUN, UNIT_PAIR)
INSTALLED_MARKER = Path("/etc/systemd/system") / UNIT_RUN


class ServiceControl:
    @staticmethod
    def states() -> dict[str, str]:
        """Np. {"jiggler.service": "active", "jiggler-pair.service": "inactive"}."""
        try:
            result = subprocess.run(["systemctl", "is-active", *UNITS],
                                    capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return {}
        return dict(zip(UNITS, result.stdout.split()))

    @staticmethod
    def run(verb: str, *units: str) -> str | None:
        """Wykonuje `systemctl <verb> <units>`. Zwraca komunikat błędu albo None."""
        result = subprocess.run(["systemctl", verb, *units], capture_output=True, text=True)
        if result.returncode == 0:
            return None
        return result.stderr.strip() or tr(f"exit code {result.returncode}", f"kod wyjścia {result.returncode}")


class PairedDevices:
    """Urządzenia sparowane z masterem (to tu siedzą slave'y)."""

    @staticmethod
    def list() -> list[Device] | None:
        """Lista urządzeń albo None, gdy bluetoothctl nie odpowiedział."""
        try:
            result = subprocess.run(["bluetoothctl", "devices", "Paired"],
                                    capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return parse_paired(result.stdout)

    @staticmethod
    def forget(address: str) -> str | None:
        """Usuwa parowanie (klucze) z mastera. Zwraca komunikat błędu albo None."""
        try:
            result = subprocess.run(["bluetoothctl", "remove", address],
                                    capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        return None if result.returncode == 0 else (result.stdout + result.stderr).strip()


class LogFollower(threading.Thread):
    """Czyta na bieżąco logi obu usług i wrzuca linie do kolejki."""

    def __init__(self, lines: "queue.Queue[str]"):
        super().__init__(name="journal", daemon=True)
        self._lines = lines
        self._process: subprocess.Popen | None = None

    def run(self) -> None:
        units = [arg for unit in UNITS for arg in ("-u", unit)]
        self._process = subprocess.Popen(
            ["journalctl", "--follow", "--lines=40", "--output=cat", *units],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in self._process.stdout:
            self._lines.put(line.rstrip("\n"))

    def stop(self) -> None:
        if self._process:
            self._process.terminate()
