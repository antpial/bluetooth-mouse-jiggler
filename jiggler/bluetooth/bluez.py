"""Rozmowa z demonem BlueZ (bluetoothd) przez D-Bus.

Gniazda L2CAP (hidp.py) obsługujemy sami, ale trzy rzeczy musi zrobić bluetoothd:
  1. ogłosić rekord SDP (sdp.py), żeby slave wiedział, że jesteśmy myszą,
  2. ustawić adapter: widoczność, możliwość parowania, nazwę i klasę urządzenia,
  3. obsłużyć parowanie: zarejestrowany tu "agent" akceptuje je automatycznie
     (tylko w trybie --pair).

Wszystko, co zmienimy w adapterze, przywracamy przy wyjściu.
"""

import logging
import subprocess
import threading

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from ..i18n import tr
from .hidp import BluetoothError
from .sdp import DEVICE_NAME, HID_SERVICE_UUID

log = logging.getLogger(__name__)

BLUEZ = "org.bluez"
ADAPTER_IFACE = "org.bluez.Adapter1"
DEVICE_IFACE = "org.bluez.Device1"
AGENT_IFACE = "org.bluez.Agent1"
PROFILE_IFACE = "org.bluez.Profile1"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

AGENT_PATH = "/jiggler/agent"
PROFILE_PATH = "/jiggler/hid_profile"

# Class of Device 0x002580: Peripheral (0x05), pointing device (0x80).
# Dzięki temu slave traktuje mastera jak mysz, a nie jak laptopa (np. Windows
# przestaje próbować łączyć się z nim jak ze słuchawkami).
MOUSE_DEVICE_CLASS = 0x002580
_MAJOR_MINOR_MASK = 0x001FFC  # bity klasy urządzenia; reszta to bity usług


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


class _PairingAgent(dbus.service.Object):
    """Agent bez klawiatury i ekranu ("NoInputNoOutput").

    W trybie parowania akceptuje każde parowanie (metoda "Just Works").
    Poza nim odrzuca nowe parowania. Zawsze zezwala tylko na usługę HID.
    """

    def __init__(self, bus, accept_pairing: bool):
        super().__init__(bus, AGENT_PATH)
        self._accept_pairing = accept_pairing

    def _pairing_request(self, device) -> None:
        if not self._accept_pairing:
            log.warning(tr("Rejected pairing with %s (run with --pair)",
                           "Odrzucono parowanie z %s (uruchom z --pair)"), device)
            raise Rejected(tr("Pairing is off", "Parowanie wyłączone"))
        log.info(tr("Accepting pairing with %s", "Akceptuję parowanie z %s"), device)

    @dbus.service.method(AGENT_IFACE, in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        log.info(tr("Pairing code: %06d (should match the slave's screen)",
                    "Kod parowania: %06d (powinien zgadzać się z ekranem slave'a)"), passkey)
        self._pairing_request(device)

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self._pairing_request(device)

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="s")
    def RequestPinCode(self, device):
        self._pairing_request(device)
        return "0000"

    @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="u")
    def RequestPasskey(self, device):
        self._pairing_request(device)
        return dbus.UInt32(0)

    @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        if uuid.lower() != HID_SERVICE_UUID:
            raise Rejected(tr(f"Only the HID service is allowed, not {uuid}",
                              f"Dozwolona jest tylko usługa HID, nie {uuid}"))

    @dbus.service.method(AGENT_IFACE, in_signature="ouq", out_signature="")
    def DisplayPasskey(self, device, passkey, entered):
        log.info(tr("Type this code on the slave: %06d", "Wpisz na slave'ie kod: %06d"), passkey)

    @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
    def DisplayPinCode(self, device, pincode):
        log.info(tr("Type this PIN on the slave: %s", "Wpisz na slave'ie PIN: %s"), pincode)

    @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
    def Cancel(self):
        log.info(tr("Pairing cancelled", "Parowanie przerwane"))

    @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
    def Release(self):
        pass


class _HidProfile(dbus.service.Object):
    """Profil zarejestrowany tylko po to, żeby BlueZ ogłosił nasz rekord SDP.

    Połączeniami zajmuje się hidp.py, więc metody są puste.
    """

    @dbus.service.method(PROFILE_IFACE, in_signature="oha{sv}", out_signature="")
    def NewConnection(self, device, fd, properties):
        fd.take()  # nie korzystamy: zamykamy deskryptor przez GC

    @dbus.service.method(PROFILE_IFACE, in_signature="o", out_signature="")
    def RequestDisconnection(self, device):
        pass

    @dbus.service.method(PROFILE_IFACE, in_signature="", out_signature="")
    def Release(self):
        pass


class BluezSession:
    """Context manager: konfiguruje bluetoothd na czas działania jigglera."""

    def __init__(self, adapter: str, service_record: str, pair: bool,
                 alias: str = DEVICE_NAME):
        self._adapter_name = adapter
        self._record = service_record
        self._pair = pair
        self._alias = alias
        self._saved_props: dict[str, object] = {}
        self._saved_class: int | None = None

    # --- cykl życia -------------------------------------------------------

    def __enter__(self) -> "BluezSession":
        # dbus-python obsługuje przychodzące wywołania (agent, profil)
        # w pętli zdarzeń GLib, która kręci się w osobnym wątku.
        DBusGMainLoop(set_as_default=True)
        self._bus = dbus.SystemBus()
        self._loop = GLib.MainLoop()
        threading.Thread(target=self._loop.run, name="dbus", daemon=True).start()

        try:
            self._adapter = dbus.Interface(
                self._bus.get_object(BLUEZ, f"/org/bluez/{self._adapter_name}"), PROPS_IFACE)
            self._adapter.Get(ADAPTER_IFACE, "Address")
        except dbus.DBusException as e:
            self._loop.quit()
            raise BluetoothError(tr(
                f"Adapter {self._adapter_name} not found. Is bluetoothd running? ({e})",
                f"Nie znaleziono adaptera {self._adapter_name}. Czy bluetoothd działa? ({e})")) from e

        self._configure_adapter()
        self._register_agent()
        self._register_profile()
        # Klasę ustawiamy na końcu: rejestracja profilu zmienia listę usług,
        # a wtedy jądro przelicza klasę i nadpisałoby naszą.
        self._set_device_class()
        return self

    def paired_addresses(self) -> list[str]:
        """Adresy urządzeń sparowanych z tym adapterem."""
        manager = dbus.Interface(self._bus.get_object(BLUEZ, "/"),
                                 "org.freedesktop.DBus.ObjectManager")
        prefix = f"/org/bluez/{self._adapter_name}/"
        return [str(ifaces[DEVICE_IFACE]["Address"])
                for path, ifaces in manager.GetManagedObjects().items()
                if path.startswith(prefix) and DEVICE_IFACE in ifaces
                and ifaces[DEVICE_IFACE].get("Paired")]

    def __exit__(self, *exc) -> None:
        for step in (self._unregister_profile, self._unregister_agent,
                     self._restore_device_class, self._restore_adapter):
            try:
                step()
            except Exception as e:  # sprzątanie: jeden błąd nie przerywa reszty
                log.debug(tr("Cleanup %s: %s", "Sprzątanie %s: %s"), step.__name__, e)
        self._loop.quit()

    def end_pairing(self) -> None:
        """Wyłącza tryb parowania: master znika z listy urządzeń w okolicy.

        Bezpieczne z dowolnego wątku: właściwa zmiana wykona się w wątku D-Bus.
        """
        GLib.idle_add(self._end_pairing_now)

    def _end_pairing_now(self) -> bool:
        if self._pair:
            self._pair = self._agent._accept_pairing = False
            self._adapter.Set(ADAPTER_IFACE, "Discoverable", dbus.Boolean(False))
            self._adapter.Set(ADAPTER_IFACE, "Pairable", dbus.Boolean(False))
            log.info(tr("Pairing finished: the master is no longer visible to others",
                        "Parowanie zakończone: master nie jest już widoczny dla innych"))
        return False  # GLib: wykonaj tylko raz

    # --- adapter ----------------------------------------------------------

    def _set_prop(self, name: str, value) -> None:
        if name not in self._saved_props:
            self._saved_props[name] = self._adapter.Get(ADAPTER_IFACE, name)
        self._adapter.Set(ADAPTER_IFACE, name, value)

    def _configure_adapter(self) -> None:
        self._set_prop("Powered", dbus.Boolean(True))
        if self._pair:
            self._set_prop("Alias", dbus.String(self._alias))
            self._set_prop("DiscoverableTimeout", dbus.UInt32(0))
            self._set_prop("Pairable", dbus.Boolean(True))
            self._set_prop("Discoverable", dbus.Boolean(True))
            log.info(tr("Pairing mode: on the slave, look for the Bluetooth device '%s'",
                        "Tryb parowania: na slave'ie wyszukaj urządzenie Bluetooth '%s'"), self._alias)

    def _restore_adapter(self) -> None:
        for name, value in reversed(self._saved_props.items()):
            if name != "Powered":  # nie wyłączamy Bluetootha, który sam włączyliśmy
                self._adapter.Set(ADAPTER_IFACE, name, value)

    def _set_device_class(self) -> None:
        """Ustawia klasę "mysz" i pilnuje jej do końca działania.

        BlueZ pozwala klasę tylko odczytać (właściwość Class), więc zapisujemy
        ją przez hciconfig. Gdy coś ją potem nadpisze (np. bluetoothd przy zmianie
        listy usług), sygnał PropertiesChanged pozwala od razu ją przywrócić.
        """
        self._saved_class = int(self._adapter.Get(ADAPTER_IFACE, "Class"))
        self._bus.add_signal_receiver(
            self._on_adapter_changed, signal_name="PropertiesChanged",
            dbus_interface=PROPS_IFACE, bus_name=BLUEZ,
            path=f"/org/bluez/{self._adapter_name}")
        self._write_class(MOUSE_DEVICE_CLASS)

    def _on_adapter_changed(self, interface, changed, invalidated) -> None:
        if interface != ADAPTER_IFACE or "Class" not in changed or self._saved_class is None:
            return
        if int(changed["Class"]) & _MAJOR_MINOR_MASK != MOUSE_DEVICE_CLASS & _MAJOR_MINOR_MASK:
            log.debug(tr("Adapter class changed to %#08x, restoring the mouse class",
                         "Klasa adaptera zmieniona na %#08x, przywracam mysz"), int(changed["Class"]))
            self._write_class(MOUSE_DEVICE_CLASS)

    def _restore_device_class(self) -> None:
        if self._saved_class is not None:
            saved, self._saved_class = self._saved_class, None  # wyłącza pilnowanie
            self._write_class(saved)

    def _write_class(self, device_class: int) -> None:
        try:
            result = subprocess.run(["hciconfig", self._adapter_name, "class", f"{device_class:#08x}"],
                                    capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired) as e:
            log.warning(tr("Couldn't set the device class: %s",
                           "Nie udało się ustawić klasy urządzenia: %s"), e)
            return
        if result.returncode != 0:
            log.warning("hciconfig: %s", (result.stderr or result.stdout).strip())

    # --- agent i profil ---------------------------------------------------

    def _manager(self, iface: str):
        return dbus.Interface(self._bus.get_object(BLUEZ, "/org/bluez"), iface)

    def _register_agent(self) -> None:
        self._agent = _PairingAgent(self._bus, accept_pairing=self._pair)
        manager = self._manager("org.bluez.AgentManager1")
        manager.RegisterAgent(AGENT_PATH, "NoInputNoOutput")
        manager.RequestDefaultAgent(AGENT_PATH)

    def _unregister_agent(self) -> None:
        self._manager("org.bluez.AgentManager1").UnregisterAgent(AGENT_PATH)

    def _register_profile(self) -> None:
        self._profile = _HidProfile(self._bus, PROFILE_PATH)
        self._manager("org.bluez.ProfileManager1").RegisterProfile(
            PROFILE_PATH, HID_SERVICE_UUID, {
                "ServiceRecord": dbus.String(self._record),
                "Role": dbus.String("server"),
                "RequireAuthentication": dbus.Boolean(True),
                "RequireAuthorization": dbus.Boolean(False),
            })
        log.info(tr("Mouse SDP record registered in BlueZ", "Rekord SDP myszy zarejestrowany w BlueZ"))

    def _unregister_profile(self) -> None:
        self._manager("org.bluez.ProfileManager1").UnregisterProfile(PROFILE_PATH)
