# CLAUDE.md

Mouse jiggler: laptop z Linuksem (master) udaje mysz Bluetooth Classic (HID)
przed innym komputerem (slave) i co jakiś czas rusza kursorem. Slave nie
potrzebuje żadnego oprogramowania. Opis dla użytkownika jest w README.md.

## Commity

- **Nie dodawaj siebie jako autora ani współautora.** Bez linii
  `Co-Authored-By: Claude ...`, bez "Generated with Claude Code" w commitach
  i opisach PR. Autorem jest wyłącznie właściciel repozytorium.
- Commituj i pushuj tylko na wyraźną prośbę.

## Polecenia

```bash
python3 -m unittest -v                          # testy (bez sprzętu i roota)
python3 -m jiggler --dry-run -i 3 -j 0          # pętla bez Bluetootha: ruchy w logu
python3 -m jiggler.gui                          # okienko (bez roota)
sudo ./install.sh                               # instalacja do /opt/jiggler + usługi
journalctl -u jiggler -u jiggler-pair -f        # logi usług (użytkownik jest w grupie adm)
```

Claude nie ma hasła do `sudo`: polecenia z rootem (install.sh, uruchomienie
jigglera, btmon) podaj użytkownikowi do wykonania i poproś o wklejenie logu.

## Architektura

Kolejność warstw (szczegółowa mapa plików: README.md, sekcja „Mapa kodu”):

- `hid.py`: deskryptor raportu HID i 4-bajtowy raport myszy.
- `patterns.py`: wzorce ruchu (domyślny `square`).
- `jiggler.py`: pętla.
- `sinks.py`: `BluetoothSink` albo `LogSink` (dry-run).
- `bluetooth/`: `BluetoothMouse` składa trzy moduły:
  - `hidp.py`: własne gniazda L2CAP 0x11/0x13, kanał control, ponowne łączenie, wątek `bt-hid`,
  - `bluez.py`: D-Bus do bluetoothd (adapter, agent parowania, rekord SDP, klasa urządzenia), wątek GLib,
  - `sdp.py`: rekord SDP i nazwa urządzenia.
- `power.py`: blokada usypiania przez `systemd-inhibit`.
- `state.py`: zapamiętany slave w `/var/lib/jiggler/host`.
- `__main__.py`: CLI, składa wszystko w `ExitStack`.
- `gui.py`: Tkinter. Działa bez roota i steruje usługami `jiggler.service`
  i `jiggler-pair.service` przez systemctl (bez hasła dzięki regule polkit).
  Stan połączenia czyta z journalctl.

## Zasady kodu

- Kod ma być czytelny do samodzielnej analizy. Każdy moduł zaczyna się
  docstringiem, który wyjaśnia, *dlaczego* działa tak, jak działa.
- Komentarze, docstringi i komunikaty logów piszemy po polsku, nazwy w kodzie po angielsku.
- Rdzeń używa tylko biblioteki standardowej. Wyjątki: `dbus` i `gi`, i to wyłącznie
  w `bluetooth/bluez.py`, importowane leniwie, żeby `--dry-run` i testy działały bez nich.
- Każdy wzorzec ruchu musi sumować się do (0, 0). Ruch „tam” i „z powrotem” musi
  mieć identyczne kroki, bo przyspieszenie wskaźnika na slave'ie wzmacnia szybkie
  ruchy mocniej. Przez to zrezygnowaliśmy z rysowania napisów.
- Pilnuje tego test: nowe wzorce trafiają do `PATTERNS`, a test sprawdza je automatycznie.
- Nie wpisuj do repozytorium prawdziwych adresów MAC ani nazw urządzeń użytkownika.
  W testach używaj zmyślonych, np. `11:22:33:44:55:66`.

## Pułapki, które już wystąpiły

- **Kod w /opt.** Usługi działają z kopii w `/opt/jiggler`, której właścicielem jest root
  (ze względów bezpieczeństwa). Po każdej zmianie kodu użytkownik musi uruchomić
  `sudo ./install.sh`, inaczej testuje starą wersję.
- **Znaczniki logów.** `gui.StatusTracker` rozpoznaje stan po treści komunikatów
  z `hidp.py` i `bluez.py`. Zmieniając te komunikaty, popraw znaczniki;
  test `test_markers_match_messages_logged_by_jiggler` to wychwyci.
- **Wtyczka `input` bluetoothd** zajmuje PSM 0x11/0x13. Musi być wyłączona
  (`systemd/bluetooth-noinput.conf`). Ten sam błąd „kanał zajęty” daje drugi
  działający jiggler.
- **Kolejność usług.** Same `Conflicts=` nie wystarczą: bez `After=` systemd startuje
  parowanie przed zatrzymaniem zwykłej usługi.
- **Klasa urządzenia.** Klasę ustawia `hciconfig`, a bluetoothd nadpisuje ją przy zmianie
  listy usług, więc `bluez.py` jej pilnuje przez PropertiesChanged.
  `btmgmt` zawiesza się w tym środowisku, nie używaj go.
- **Kto inicjuje połączenie.** Inicjuje je mysz, nie host: Windows nie łączy się sam
  z myszą BT. Master musi znać adres slave'a (z `state.py`); jeśli go nie zna,
  próbuje wszystkich sparowanych urządzeń.
- **Ponowne parowanie** po usunięciu urządzenia na slave'ie wymaga też usunięcia
  starego klucza na masterze (`bluetoothctl remove` albo „Zapomnij” w okienku).
- **USB nie wchodzi w grę.** Laptop użytkownika nie ma kontrolera USB device (UDC),
  a wariant USB gadget został celowo usunięty. Nie proponuj go ponownie.
- **Tylko Linux.** Windows nie pozwala programom udawać myszy Bluetooth.
  Okienko działa tylko na Linuksie, tak zdecydował użytkownik.
