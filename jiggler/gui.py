"""Okienko do sterowania jigglerem:  python3 -m jiggler.gui

Okienko działa bez roota i samo nie rusza myszą. Steruje dwiema usługami
systemd zainstalowanymi przez install.sh:
    jiggler.service       zwykła praca (łączy się z zapamiętanym slave'em)
    jiggler-pair.service  parowanie nowego slave'a, potem zwykła praca

Zgodę na start/stop bez hasła daje reguła polkit (polkit/50-jiggler.rules),
a stan połączenia okienko odczytuje z logów tych usług (journalctl).
Listę sparowanych urządzeń i "zapominanie" ich obsługuje bluetoothctl,
który działa bez roota dla zalogowanego użytkownika.

Budowa (od dołu):
    StatusTracker   linie logu -> stan połączenia (czysta logika, testowalna)
    parse_paired    wynik bluetoothctl -> lista urządzeń (czysta logika)
    ServiceControl  systemctl: stan usług, start/stop
    PairedDevices   bluetoothctl: lista sparowanych, zapominanie
    LogFollower     wątek czytający `journalctl -f`
    JigglerWindow   widok Tk: status, przyciski, urządzenia, log
"""

import queue
import re
import subprocess
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

from . import state
from .bluetooth.sdp import DEVICE_NAME

UNIT_RUN = "jiggler.service"
UNIT_PAIR = "jiggler-pair.service"
UNITS = (UNIT_RUN, UNIT_PAIR)
INSTALLED_MARKER = Path("/etc/systemd/system") / UNIT_RUN

GREY, ORANGE, GREEN, BLUE, RED = "#9e9e9e", "#f0a020", "#2e9d4f", "#2f7fd6", "#d64541"
POLL_MS = 1000
DEVICES_REFRESH_S = 5.0


# --- model ----------------------------------------------------------------

@dataclass(frozen=True)
class Status:
    text: str
    color: str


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
        if not any(_running(s) for s in states.values()):
            if "failed" in states.values():
                return Status("Błąd: szczegóły w logu poniżej", RED)
            return Status("Wyłączony", GREY)
        if self.connected_to:
            return Status(f"Działa: połączony z {self.connected_to}", GREEN)
        if self.pairing:
            return Status(f"Parowanie: na slave'ie dodaj urządzenie Bluetooth „{DEVICE_NAME}”", BLUE)
        return Status("Włączony: czekam na połączenie ze slave'em", ORANGE)


def _running(unit_state: str) -> bool:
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


# --- systemd i logi -------------------------------------------------------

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
        return result.stderr.strip() or f"kod wyjścia {result.returncode}"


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


# --- widok ----------------------------------------------------------------

class JigglerWindow:
    def __init__(self, root: tk.Tk):
        self._root = root
        self._tracker = StatusTracker()
        self._lines: "queue.Queue[str]" = queue.Queue()
        self._busy = False  # trwa start/stop, przyciski zablokowane
        self._installed = INSTALLED_MARKER.exists()
        self._devices: list[Device] = []
        self._device_updates: "queue.Queue[list[Device]]" = queue.Queue()
        self._shown_rows: list[str] = []

        root.title("Jiggler")
        root.minsize(640, 520)
        self._build_widgets()
        root.protocol("WM_DELETE_WINDOW", self._close)

        self._follower = LogFollower(self._lines)
        if self._installed:
            self._follower.start()
        threading.Thread(target=self._watch_devices, name="devices", daemon=True).start()
        self._poll()

    def _build_widgets(self) -> None:
        frame = ttk.Frame(self._root, padding=12)
        frame.pack(fill="both", expand=True)

        status_row = ttk.Frame(frame)
        status_row.pack(fill="x")
        self._dot = tk.Canvas(status_row, width=18, height=18, highlightthickness=0)
        self._dot_id = self._dot.create_oval(2, 2, 16, 16, fill=GREY, outline="")
        self._dot.pack(side="left")
        self._status = ttk.Label(status_row, font=("TkDefaultFont", 12, "bold"))
        self._status.pack(side="left", padx=8)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=12)
        self._btn_start = ttk.Button(buttons, text="Włącz",
                                     command=lambda: self._action("start", UNIT_RUN))
        self._btn_stop = ttk.Button(buttons, text="Wyłącz",
                                    command=lambda: self._action("stop", *UNITS))
        self._btn_pair = ttk.Button(buttons, text="Sparuj nowego slave'a",
                                    command=lambda: self._action("start", UNIT_PAIR))
        for button in (self._btn_start, self._btn_stop, self._btn_pair):
            button.pack(side="left", padx=(0, 8))

        devices = ttk.LabelFrame(frame, text="Sparowane urządzenia (slave'y)", padding=8)
        devices.pack(fill="x", pady=(0, 12))
        self._device_list = tk.Listbox(devices, height=4, activestyle="none",
                                       font=("TkFixedFont", 10))
        self._device_list.pack(side="left", fill="x", expand=True)
        self._device_list.bind("<<ListboxSelect>>", lambda _: self._refresh_forget_button())
        side = ttk.Frame(devices)
        side.pack(side="left", fill="y", padx=(8, 0))
        self._btn_forget = ttk.Button(side, text="Zapomnij wybrane", command=self._forget_selected)
        self._btn_forget.pack(anchor="n")
        ttk.Label(devices, foreground=GREY, wraplength=220, justify="left",
                  text="Ponowne parowanie tego samego urządzenia: zapomnij je tutaj "
                       "i na slave'ie, potem kliknij „Sparuj”.").pack(side="left", padx=(8, 0))

        self._log = scrolledtext.ScrolledText(frame, height=14, state="disabled",
                                              font=("TkFixedFont", 9), wrap="none")
        self._log.pack(fill="both", expand=True)
        ttk.Label(frame, foreground=GREY,
                  text="Zamknięcie okna nie wyłącza jigglera.").pack(anchor="w", pady=(6, 0))

    # --- pętla odświeżania ------------------------------------------------

    def _poll(self) -> None:
        while not self._lines.empty():
            line = self._lines.get_nowait()
            self._tracker.feed(line)
            self._append_log(line)

        while not self._device_updates.empty():
            self._devices = self._device_updates.get_nowait()

        states = ServiceControl.states() if self._installed else {}
        self._show_status(states)
        self._show_devices()
        self._root.after(POLL_MS, self._poll)

    def _watch_devices(self) -> None:
        """Wątek: co kilka sekund odświeża listę sparowanych (bluetoothctl bywa wolny)."""
        while True:
            devices = PairedDevices.list()
            if devices is not None:
                self._device_updates.put(devices)
            threading.Event().wait(DEVICES_REFRESH_S)

    def _show_devices(self) -> None:
        remembered = state.load_host()
        rows = []
        for device in self._devices:
            notes = []
            if device.address == self._tracker.connected_to:
                notes.append("połączony")
            if device.address == remembered:
                notes.append("zapamiętany")
            suffix = f"  ({', '.join(notes)})" if notes else ""
            rows.append(f"{device.address}  {device.name}{suffix}")
        if not rows:
            rows = ["(brak: kliknij „Sparuj nowego slave'a”)"]
        if rows != self._shown_rows:  # nie przerysowuj bez potrzeby: zgubiłoby zaznaczenie
            selected = self._selected_device()
            self._device_list.delete(0, "end")
            for row in rows:
                self._device_list.insert("end", row)
            if selected in self._devices:
                self._device_list.selection_set(self._devices.index(selected))
            self._shown_rows = rows
        self._refresh_forget_button()

    def _selected_device(self) -> Device | None:
        selection = self._device_list.curselection()
        if selection and selection[0] < len(self._devices):
            return self._devices[selection[0]]
        return None

    def _refresh_forget_button(self) -> None:
        self._enable(self._btn_forget, self._selected_device() is not None)

    def _show_status(self, states: dict[str, str]) -> None:
        if not self._installed:
            status = Status("Nie zainstalowano: uruchom w terminalu  sudo ./install.sh", RED)
        else:
            status = self._tracker.status(states)
        self._status.config(text=status.text)
        self._dot.itemconfig(self._dot_id, fill=status.color)

        run_on = _running(states.get(UNIT_RUN, ""))
        pair_on = _running(states.get(UNIT_PAIR, ""))
        ready = self._installed and not self._busy
        self._enable(self._btn_start, ready and not run_on)
        self._enable(self._btn_pair, ready and not pair_on)
        self._enable(self._btn_stop, ready and (run_on or pair_on))

    # --- akcje ------------------------------------------------------------

    def _action(self, verb: str, *units: str) -> None:
        """systemctl w osobnym wątku: okno nie zamarza, nawet gdy polkit pyta o hasło."""
        self._busy = True

        def worker() -> None:
            error = ServiceControl.run(verb, *units)
            if error:
                self._lines.put(f"» Nie udało się ({verb}): {error}")
            self._busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _forget_selected(self) -> None:
        device = self._selected_device()
        if device is None:
            return
        if not messagebox.askyesno(
                "Zapomnij urządzenie",
                f"Usunąć parowanie z {device.name} ({device.address})?\n\n"
                "Master przestanie się z nim łączyć. Żeby sparować je ponownie, "
                "usuń też „" + DEVICE_NAME + "” w ustawieniach Bluetooth slave'a.",
                parent=self._root):
            return

        def worker() -> None:
            error = PairedDevices.forget(device.address)
            self._lines.put(f"» Zapomniano {device.name} ({device.address})" if error is None
                            else f"» Nie udało się zapomnieć {device.address}: {error}")
            devices = PairedDevices.list()
            if devices is not None:
                self._device_updates.put(devices)

        threading.Thread(target=worker, daemon=True).start()

    def _close(self) -> None:
        self._follower.stop()
        self._root.destroy()

    # --- pomocnicze -------------------------------------------------------

    def _append_log(self, line: str) -> None:
        self._log.config(state="normal")
        self._log.insert("end", line + "\n")
        self._log.see("end")
        self._log.config(state="disabled")

    @staticmethod
    def _enable(button: ttk.Button, enabled: bool) -> None:
        button.state(["!disabled"] if enabled else ["disabled"])


def main() -> None:
    root = tk.Tk()
    JigglerWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
