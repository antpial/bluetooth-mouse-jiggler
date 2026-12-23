"""HIDP: protokół myszy Bluetooth na dwóch gniazdach L2CAP.

Mysz Bluetooth Classic utrzymuje z hostem (slave'em) dwa kanały:
  * control   (PSM 0x11): host pyta lub ustawia ("jaki protokół?", "SET_IDLE"),
                          urządzenie odpowiada,
  * interrupt (PSM 0x13): urządzenie wysyła raporty ruchu: 0xA1 + raport z hid.py.

Ten moduł nie zależy od D-Bus. Używa wyłącznie gniazd z biblioteki
standardowej (socket.AF_BLUETOOTH). Klasa BluetoothHidLink działa w osobnym
wątku: czeka na połączenie slave'a, odpowiada na kanale control i sama
łączy się ponownie, gdy połączenie padnie (np. slave się uśpił).
"""

import errno
import logging
import select
import socket
import struct
import threading
import time
from typing import Callable

from .. import hid
from ..i18n import tr
from .sdp import PSM_CONTROL, PSM_INTERRUPT

log = logging.getLogger(__name__)


class BluetoothError(RuntimeError):
    """Błąd konfiguracji Bluetooth, z czytelnym komunikatem dla użytkownika."""


# --- Nagłówek HIDP: (typ << 4) | parametr -------------------------------------

HANDSHAKE, HID_CONTROL = 0x0, 0x1
GET_REPORT, SET_REPORT = 0x4, 0x5
GET_PROTOCOL, SET_PROTOCOL = 0x6, 0x7
GET_IDLE, SET_IDLE = 0x8, 0x9
DATA = 0xA

HANDSHAKE_SUCCESSFUL = bytes([HANDSHAKE << 4 | 0x0])
HANDSHAKE_UNSUPPORTED = bytes([HANDSHAKE << 4 | 0x3])
VIRTUAL_CABLE_UNPLUG = 0x05     # parametr HID_CONTROL: "zapomnij o mnie"
DATA_INPUT = DATA << 4 | 0x1    # 0xA1: dane, typ raportu "Input"
DATA_OTHER = DATA << 4 | 0x0    # 0xA0: odpowiedź na GET_* bez typu raportu

# Gniazda L2CAP: poziom bezpieczeństwa "medium" = wymagane sparowanie
# i szyfrowanie. Obcy, niesparowany sprzęt się nie podłączy.
SOL_BLUETOOTH, BT_SECURITY, BT_SECURITY_MEDIUM = 274, 4, 2


class ControlChannel:
    """Odpowiedzi na zapytania hosta z kanału control (logika bez gniazd)."""

    def __init__(self):
        self.protocol = 1  # 0 = boot, 1 = report (nasz raport pasuje do obu)
        self.idle_rate = 0

    def handle(self, message: bytes) -> bytes | None:
        """Zwraca bajty odpowiedzi albo None, gdy nie trzeba odpowiadać."""
        if not message:
            return None
        kind, param = message[0] >> 4, message[0] & 0x0F

        if kind == HID_CONTROL:
            return None  # np. SUSPEND / EXIT_SUSPEND / UNPLUG: bez odpowiedzi
        if kind == GET_REPORT:
            return bytes([DATA_INPUT]) + hid.encode_report(0, 0)
        if kind == GET_PROTOCOL:
            return bytes([DATA_OTHER, self.protocol])
        if kind == SET_PROTOCOL:
            self.protocol = param & 0x01
            return HANDSHAKE_SUCCESSFUL
        if kind == GET_IDLE:
            return bytes([DATA_OTHER, self.idle_rate])
        if kind == SET_IDLE:
            self.idle_rate = message[1] if len(message) > 1 else 0
            return HANDSHAKE_SUCCESSFUL
        if kind == SET_REPORT:
            return HANDSHAKE_SUCCESSFUL  # mysz nie ma "wyjść" (np. LED-ów), ignorujemy
        return HANDSHAKE_UNSUPPORTED

    @staticmethod
    def is_unplug(message: bytes) -> bool:
        return bool(message) and message[0] == (HID_CONTROL << 4 | VIRTUAL_CABLE_UNPLUG)


def _l2cap_socket() -> socket.socket:
    s = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
    s.setsockopt(SOL_BLUETOOTH, BT_SECURITY, struct.pack("BB", BT_SECURITY_MEDIUM, 0))
    return s


def _listen(psm: int, wait: float = 5.0) -> socket.socket:
    """Nasłuchuje na kanale PSM. Gdy jest zajęty, czeka do `wait` sekund:
    poprzedni jiggler (np. przy przełączaniu na parowanie) może go właśnie zwalniać."""
    deadline = time.monotonic() + wait
    while True:
        s = _l2cap_socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((socket.BDADDR_ANY, psm))
            s.listen(1)
            return s
        except OSError as e:
            s.close()
            if e.errno == errno.EADDRINUSE and time.monotonic() < deadline:
                time.sleep(0.25)
                continue
            if e.errno == errno.EADDRINUSE:
                raise BluetoothError(tr(
                    f"L2CAP channel {psm:#x} is busy. Usually another jiggler is already\n"
                    "running (the jiggler or jiggler-pair service) or bluetoothd has the\n"
                    "'input' plugin enabled (sudo ./install.sh fixes that).",
                    f"Kanał L2CAP {psm:#x} jest zajęty. Zwykle oznacza to, że działa już inny\n"
                    "jiggler (usługa jiggler albo jiggler-pair) albo bluetoothd ma włączoną\n"
                    "wtyczkę 'input' (naprawia to sudo ./install.sh).")) from e
            if e.errno == errno.EACCES:
                raise BluetoothError(tr("No permission for the L2CAP channels: run with sudo",
                                        "Brak uprawnień do kanałów L2CAP: uruchom przez sudo")) from e
            raise


class _Connection:
    """Jedno aktywne połączenie z hostem: para gniazd control + interrupt."""

    def __init__(self, host: str, control: socket.socket, interrupt: socket.socket):
        self.host, self.control, self.interrupt = host, control, interrupt
        for s in (control, interrupt):
            s.settimeout(1.0)

    def close(self) -> None:
        for s in (self.interrupt, self.control):
            try:
                s.close()
            except OSError:
                pass


class BluetoothHidLink:
    """Utrzymuje połączenie HIDP ze slave'em w wątku w tle.

        with BluetoothHidLink(host="AA:BB:CC:DD:EE:FF") as link:
            link.send_report(hid.encode_report(1, 0))
    """

    def __init__(self, host: str | None = None, reconnect_interval: float = 10.0,
                 on_connected: Callable[[str], None] | None = None):
        self._host = host  # znany slave: można się do niego łączyć samemu
        self._fallback_hosts: list[str] = []  # gdy nie znamy slave'a: wszyscy sparowani
        self._on_connected = on_connected  # wywoływane z wątku bt-hid
        self._reconnect_interval = reconnect_interval
        self._last_attempt = 0.0
        self._conn: _Connection | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._control = ControlChannel()
        self._thread = threading.Thread(target=self._run, name="bt-hid", daemon=True)

    # --- cykl życia -------------------------------------------------------

    def __enter__(self) -> "BluetoothHidLink":
        self._control_server = _listen(PSM_CONTROL)
        self._interrupt_server = _listen(PSM_INTERRUPT)
        self._thread.start()
        if self._host:
            log.info(tr("Waiting for slave %s (or dialing it myself)",
                        "Czekam na slave'a %s (albo łączę się z nim sam)"), self._host)
        else:
            log.info(tr("Waiting for a slave to connect to the Bluetooth mouse",
                        "Czekam, aż slave połączy się z myszą Bluetooth"))
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
        self._drop(tr("program is closing", "zamykanie programu"))
        self._control_server.close()
        self._interrupt_server.close()

    def set_fallback_hosts(self, hosts: list[str]) -> None:
        """Do kogo dzwonić, gdy nie wiadomo, który slave jest "nasz"."""
        self._fallback_hosts = list(hosts)

    # --- API dla sinka ----------------------------------------------------

    def send_report(self, report: bytes) -> bool:
        with self._lock:
            conn = self._conn
        if conn is None:
            return False
        try:
            conn.interrupt.send(bytes([DATA_INPUT]) + report)
            return True
        except OSError as e:
            self._drop(tr(f"send error: {e}", f"błąd wysyłania: {e}"))
            return False

    # --- wątek w tle ------------------------------------------------------

    def _run(self) -> None:
        pending: tuple[str, socket.socket] | None = None  # control czeka na interrupt
        while not self._stop.is_set():
            conn = self._conn
            watched = [self._control_server, self._interrupt_server]
            if conn:
                watched += [conn.control, conn.interrupt]
            try:
                readable, _, _ = select.select(watched, [], [], 1.0)
            except (OSError, ValueError):
                continue  # gniazdo zamknięte w międzyczasie przez send_report()

            for sock in readable:
                if sock is self._control_server:
                    if pending:
                        pending[1].close()
                    s, (addr, _) = sock.accept()
                    pending = (addr, s)
                elif sock is self._interrupt_server:
                    s, (addr, _) = sock.accept()
                    if pending and pending[0] == addr:
                        self._connected(_Connection(addr, pending[1], s))
                        pending = None
                    else:
                        s.close()
                elif conn and sock is conn.control:
                    self._serve_control(conn)
                elif conn and sock is conn.interrupt:
                    # Host może tu przysłać raport wyjściowy (mysz go ignoruje);
                    # ważne jest tylko wykrycie rozłączenia.
                    if self._recv(conn.interrupt) == b"":
                        self._drop(tr("slave closed the interrupt channel",
                                      "slave rozłączył kanał interrupt"))

            if self._conn is None and pending is None:
                self._maybe_reconnect()

    def _serve_control(self, conn: _Connection) -> None:
        message = self._recv(conn.control)
        if message is None:
            return
        if message == b"":
            self._drop(tr("slave disconnected", "slave się rozłączył"))
            return
        if ControlChannel.is_unplug(message):
            self._drop(tr("slave removed the pairing (virtual cable unplug)",
                          "slave usunął parowanie (virtual cable unplug)"))
            return
        reply = self._control.handle(message)
        log.debug("control <- %s  -> %s", message.hex(), reply.hex() if reply else "-")
        if reply:
            try:
                conn.control.send(reply)
            except OSError as e:
                self._drop(tr(f"control channel error: {e}", f"błąd kanału control: {e}"))

    def _maybe_reconnect(self) -> None:
        """Mysz BT sama inicjuje połączenie: host (np. Windows) zwykle tylko na nie czeka."""
        now = time.monotonic()
        candidates = [self._host] if self._host else self._fallback_hosts
        if not candidates or now - self._last_attempt < self._reconnect_interval:
            return
        self._last_attempt = now
        for host in candidates:
            if self._stop.is_set():
                return
            conn = self._dial(host)
            if conn:
                self._connected(conn)
                return

    @staticmethod
    def _dial(host: str) -> "_Connection | None":
        control = interrupt = None
        try:
            control = _l2cap_socket()
            control.settimeout(5.0)
            control.connect((host, PSM_CONTROL))
            interrupt = _l2cap_socket()
            interrupt.settimeout(5.0)
            interrupt.connect((host, PSM_INTERRUPT))
        except OSError as e:
            log.debug(tr("Connecting to %s failed: %s", "Połączenie z %s nieudane: %s"), host, e)
            for s in (interrupt, control):
                if s:
                    s.close()
            return None
        return _Connection(host, control, interrupt)

    # --- pomocnicze -------------------------------------------------------

    def _connected(self, conn: _Connection) -> None:
        with self._lock:
            self._conn = conn
        self._host = conn.host
        log.info(tr("Connected to slave %s", "Połączono ze slave'em %s"), conn.host)
        if self._on_connected:
            try:
                self._on_connected(conn.host)
            except Exception:
                log.exception(tr("Error while handling a new connection",
                                 "Błąd w obsłudze nowego połączenia"))

    def _drop(self, reason: str) -> None:
        with self._lock:
            conn, self._conn = self._conn, None
        if conn:
            conn.close()
            log.warning(tr("Disconnected: %s", "Rozłączono: %s"), reason)

    @staticmethod
    def _recv(sock: socket.socket) -> bytes | None:
        """Bajty wiadomości; b"" = połączenie zamknięte; None = nic nie przyszło."""
        try:
            return sock.recv(1024)
        except socket.timeout:
            return None
        except OSError:
            return b""
