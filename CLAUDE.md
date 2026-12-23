# CLAUDE.md

Mouse jiggler: laptop z Linuksem (master) udaje mysz Bluetooth Classic (HID)
przed innym komputerem (slave) i co jakiś czas rusza kursorem. Slave nie
potrzebuje żadnego oprogramowania. Opis dla użytkownika jest w README.md (po angielsku). Aplikacja mówi po angielsku
(domyślnie) albo po polsku: wybór EN/PL w okienku.

## Commity

- **Nie dodawaj siebie jako autora ani współautora.** Bez linii
  `Co-Authored-By: Claude ...`, bez "Generated with Claude Code" w commitach
  i opisach PR. Autorem jest wyłącznie właściciel repozytorium.
- Commituj i pushuj tylko na wyraźną prośbę.

## Polecenia

```bash
python3 -m unittest -v                          # testy (bez sprzętu i roota)
python3 -m jiggler --dry-run -i 5 -j 0          # pętla bez Bluetootha: ruchy w logu
python3 -m jiggler.gui                          # okienko (bez roota)
sudo ./install.sh                               # instalacja do /opt/jiggler + usługi
journalctl -u jiggler -u jiggler-pair -f        # logi usług (użytkownik jest w grupie adm)
```

Claude nie ma hasła do `sudo`: polecenia z rootem (install.sh, uruchomienie
jigglera, btmon) podaj użytkownikowi do wykonania i poproś o wklejenie logu.

## Architektura

Kolejność warstw (drzewo plików: README.md, sekcja „Project layout”):

- `hid.py`: deskryptor raportu HID i 4-bajtowy raport myszy.
- `patterns.py`: wzorce ruchu `(rng, size) -> [Move]`. Kształty (serce, gwiazda, …) to
  łamane, które `_trace()` zamienia na kroki wyłącznie poziome i pionowe po `STEP_PX`.
  Nowy kształt: funkcja z punktami, wpis w `PATTERNS`, `LABELS` i `TRACED`.
  Kafelek w okienku i testy pojawią się same.
- `settings.py`: interval, variance, size, speed, pattern, stop_at. Plik `/etc/jiggler/settings.json`
  zapisuje okienko, a `SettingsWatcher` w usłudze czyta go w locie (mtime co 1 s).
  Plik jest zapisywalny dla grupy sudo, więc root tylko przycina z niego liczby do `LIMITS`.
- `i18n.py`: język komunikatów. Każdy tekst dla użytkownika to `tr("English", "Polski")`
  w miejscu użycia, bez katalogu kluczy. Język jest polem `language` w ustawieniach;
  `SettingsWatcher` przełącza go w usłudze w locie, okienko po zmianie przebudowuje się (`_rebuild`).
- `jiggler.py`: pętla; prędkość = `STEP_PX / przerwa między krokami`.
- `timer.py`: limit czasu (`--for`, `--until`, karta „Czas działania”). Limit to `stop_at`
  (time.time()) w ustawieniach. Pilnuje go usługa, nie okienko: po czasie kończy się z kodem 0,
  więc `Restart=on-failure` jej nie wznawia. `stop_at` sprzed startu usługi jest ignorowany,
  a ręczne „Wyłącz” i zamknięcie okna go kasują.
- `sinks.py`: `BluetoothSink` albo `LogSink` (dry-run).
- `bluetooth/`: `BluetoothMouse` składa trzy moduły:
  - `hidp.py`: własne gniazda L2CAP 0x11/0x13, kanał control, ponowne łączenie, wątek `bt-hid`,
  - `bluez.py`: D-Bus do bluetoothd (adapter, agent parowania, rekord SDP, klasa urządzenia), wątek GLib,
  - `sdp.py`: rekord SDP i nazwa urządzenia.
- `power.py`: blokada usypiania przez `systemd-inhibit`.
- `state.py`: zapamiętany slave w `/var/lib/jiggler/host`.
- `__main__.py`: CLI, składa wszystko w `ExitStack`.
- `gui/`: Tkinter, działa bez roota. Usługami `jiggler.service` i `jiggler-pair.service`
  steruje przez systemctl (bez hasła dzięki regule polkit), stan czyta z journalctl.
  Moduły:
  - `model` (logika bez Tk, testowana),
  - `system`,
  - `theme`: leśna paleta (len, mech, kora, woda), trzymaj się jej przy zmianach wyglądu,
  - `widgets`: własne zaokrąglone widżety na Canvas,
  - `dachshund`: jamnik w stopce; po kliknięciu podskakuje i pokazuje serduszko „ADA”,
  - `window`.

  Dwie kolumny: po lewej „co i kiedy” (status, przyciski, czas działania), po prawej „jak”
  (kształt, suwaki). Urządzenia i log są pod „Szczegóły”. Okno ma mieścić się bez przewijania.

## Zasady kodu

- Kod ma być czytelny do samodzielnej analizy. Każdy moduł zaczyna się
  docstringiem, który wyjaśnia, *dlaczego* działa tak, jak działa.
- Komentarze i docstringi piszemy po polsku, nazwy w kodzie po angielsku.
- Komunikaty dla użytkownika (okienko, logi, `--help`, błędy) zawsze w obu językach przez
  `tr(en, pl)`; angielski jest domyślny. Opisy usług systemd i komunikaty `install.sh`
  są tylko po angielsku (nie mają skąd wziąć języka).
- Rdzeń używa tylko biblioteki standardowej. Wyjątki: `dbus` i `gi`, i to wyłącznie
  w `bluetooth/bluez.py`, importowane leniwie, żeby `--dry-run` i testy działały bez nich.
- Każdy wzorzec ruchu musi sumować się do (0, 0) i składać się z kroków tej samej długości.
  Przyspieszenie wskaźnika na slave'ie wzmacnia szybkie ruchy mocniej, więc przy różnych
  krokach kursor nie wraca na miejsce. Przez to napisy z szybkimi skokami nie zadziałały.
  Kształty są bezpieczne, bo `_trace()` daje same kroki osiowe po `STEP_PX`.
- Pilnują tego testy: nowe wzorce trafiają do `PATTERNS`, a testy sprawdzają je automatycznie.
- Nie wpisuj do repozytorium prawdziwych adresów MAC ani nazw urządzeń użytkownika.
  W testach używaj zmyślonych, np. `11:22:33:44:55:66`.

## Podgląd okienka bez pulpitu

Okienko da się obejrzeć bez dostępu do ekranu użytkownika: uruchom je pod
`xvfb-run`, zrób zrzut przez `xwd -root` i przekonwertuj do PNG przez PIL.
PIL nie czyta XWD, więc potrzebny jest krótki parser nagłówka: 25 pól uint32 big-endian, piksele BGRX.
Zrzut przez XWayland na prawdziwym ekranie nie działa.

## Pułapki, które już wystąpiły

- **Kod w /opt.** Usługi działają z kopii w `/opt/jiggler`, której właścicielem jest root
  (ze względów bezpieczeństwa). Po każdej zmianie kodu użytkownik musi uruchomić
  `sudo ./install.sh`, inaczej testuje starą wersję.
- **Znaczniki logów.** `gui.StatusTracker` rozpoznaje stan po treści komunikatów
  z `hidp.py` i `bluez.py`, w obu językach (`both(en, pl)`). Zmieniając te komunikaty, popraw znaczniki;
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
