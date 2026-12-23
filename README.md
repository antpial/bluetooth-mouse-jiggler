# Mouse Jiggler (master → slave, Bluetooth)

Master udaje przed slave'em **zwykłą mysz Bluetooth** i co jakiś czas
porusza kursorem: domyślnie rysuje nim kwadrat 40×40 px i wraca na miejsce. Slave paruje się z masterem jak z każdą myszą BT. Nie potrzebuje
żadnego oprogramowania, sterowników ani uprawnień: widzi po prostu mysz.

```
┌──────────────────── MASTER (Linux) ────────────────────┐           ┌──── SLAVE ────┐
│ Jiggler ─► BluetoothSink ─► BluetoothHidLink           │           │ "Jiggler      │
│                             (L2CAP 0x11 / 0x13, HIDP)  │ ~~radio~► │  Mouse"       │
│ BluezSession (D-Bus: rekord SDP, adapter, agent)       │           │ kursor drga   │
│ SleepInhibitor (logind: nie usypiaj)                   │           └───────────────┘
└────────────────────────────────────────────────────────┘
```

## Wymagania

* Master: Linux z BlueZ (bluetoothd), systemd, `python3-dbus`, `python3-gi`, `python3-tk`.
* Slave: dowolny system z Bluetoothem (Windows, macOS, Linux).

## Instalacja i aplikacja okienkowa

```bash
sudo ./install.sh      # jednorazowo; po zmianach w kodzie uruchom ponownie
```

Instalator:
* kopiuje kod do `/opt/jiggler` (właściciel root: usługa działa jako root,
  więc jej kodu nie może zmieniać zwykły użytkownik),
* instaluje usługi [jiggler.service](systemd/jiggler.service) (praca) i
  [jiggler-pair.service](systemd/jiggler-pair.service) (parowanie),
* wyłącza wtyczkę `input` demona bluetoothd ([drop-in](systemd/bluetooth-noinput.conf)),
  bo zajmuje kanały, na których mysz musi nasłuchiwać. Skutek uboczny: do mastera
  nie podłączysz wtedy własnej myszy ani klawiatury BT,
* dodaje [regułę polkit](polkit/50-jiggler.rules): członkowie grupy `sudo`
  włączają i wyłączają te dwie usługi bez hasła,
* dodaje skrót „Jiggler” do menu aplikacji.

Odinstalowanie wszystkiego: `sudo ./uninstall.sh`.

Aplikacja ([jiggler/gui/](jiggler/gui/), Tkinter) działa bez roota. Na wierzchu:
status połączenia, przycisk **Włącz / Wyłącz**, **Sparuj nowe urządzenie** i
**Rytm ruchu**: wybór kształtu (kwadrat, koło, serce, gwiazda, ósemka, siusiak,
niewidoczne drgnięcie, losowe błądzenie) oraz suwaki częstotliwości, losowości
przerw, wielkości ruchu i prędkości.
Pod „Szczegółami” są lista sparowanych urządzeń z przyciskiem
**Zapomnij wybrane** i log na żywo. Zamknięcie okna wyłącza jigglera,
a zminimalizowanie nie.

Suwaki zapisują [ustawienia](jiggler/settings.py) do `/etc/jiggler/settings.json`
(zapis dla grupy `sudo`). Działający jiggler sprawdza ten plik co sekundę i zmienia
rytm w locie, bez restartu i bez zrywania połączenia. Opcje `-p`, `-i`, `-j`, `-s` i `--speed`
w linii poleceń mają pierwszeństwo przed plikiem. Parowanie kończy się samo po pierwszym połączeniu, a adres
slave'a zostaje zapamiętany w `/var/lib/jiggler/host`, więc potem wystarczy „Włącz”.

## Uruchomienie z terminala

```bash
sudo systemctl start jiggler          # to samo co „Włącz” w okienku
sudo systemctl start jiggler-pair     # to samo co „Sparuj”
journalctl -u jiggler -u jiggler-pair -f

# bez usług, prosto z katalogu projektu
sudo python3 -m jiggler --pair                    # parowanie
sudo python3 -m jiggler                           # ostatni zapamiętany slave
sudo python3 -m jiggler --bt-host AA:BB:CC:DD:EE:FF -p nudge -v   # niewidoczny ruch 1 px
sudo python3 -m jiggler --block-lid               # także po zamknięciu klapy

# test bez sprzętu i bez roota: ruchy trafiają tylko do logu
python3 -m jiggler --dry-run --interval 5 --variance 0

# testy jednostkowe
python3 -m unittest -v
```

Wszystkie opcje: `python3 -m jiggler --help`.

**Bezpieczeństwo:** parowanie jest akceptowane tylko z `--pair`. Gniazda
wymagają sparowanego i szyfrowanego połączenia, a agent zezwala wyłącznie na
usługę HID. Gdy slave się uśpi albo oddali, master co 10 s próbuje połączyć
się ponownie.

## Gdy coś nie działa

* **Slave: „nie można nawiązać połączenia” po ponownym parowaniu.** Slave
  usunął parowanie, a master nadal pamięta stary klucz. Usuń go na masterze:
  `bluetoothctl remove <adres slave'a>` i sparuj od nowa.
* **„Kanał L2CAP 0x11 jest zajęty”.** Drop-in `bluetooth-noinput.conf` nie jest
  zainstalowany albo bluetoothd nie został zrestartowany (`sudo ./install.sh` robi oba).
* **Skrót na pulpicie się nie uruchamia.** Kliknij go prawym przyciskiem i wybierz
  „Zezwól na uruchamianie” (GNOME wymaga tego dla każdego nowego skrótu).
* Cały ruch radiowy podejrzysz przez `sudo btmon`.

## Standby mastera

Uśpiony komputer (suspend) nie wykonuje żadnego kodu, a jego Bluetooth milknie,
więc **nie da się ruszać myszą w trakcie standby**. Program rozwiązuje
to od drugiej strony: master w ogóle nie zaśnie z bezczynności.

* `SleepInhibitor` ([jiggler/power.py](jiggler/power.py)) trzyma blokadę
  systemd-logind `sleep:idle`. GNOME, KDE i logind respektują ją i nie usypiają
  systemu. Ekran nadal może się wygasić i zablokować, co nie przeszkadza Bluetoothowi.
* `--block-lid` dokłada `handle-lid-switch`: zamknięcie klapy też nie usypia.
* Blokadę trzyma proces potomny. Gdy jiggler kończy działanie (także przez
  awarię), logind sam ją zdejmuje.
* Wymuszone uśpienie (`systemctl suspend -i`, rozładowana bateria) nadal
  zadziała. Po wybudzeniu master sam połączy się ponownie ze slave'em.

## Mapa kodu (kolejność do czytania)

| Plik | Odpowiada za |
|------|--------------|
| [jiggler/hid.py](jiggler/hid.py) | Jak wygląda „mysz” dla slave'a: deskryptor raportu HID i 4-bajtowy raport |
| [jiggler/patterns.py](jiggler/patterns.py) | Kształty ruchu: łamane zamieniane na równe kroki osiowe, zawsze z powrotem do punktu startu |
| [jiggler/bluetooth/sdp.py](jiggler/bluetooth/sdp.py) | Rekord SDP: „wizytówka” myszy BT z deskryptorem HID |
| [jiggler/bluetooth/hidp.py](jiggler/bluetooth/hidp.py) | Protokół HIDP na gniazdach L2CAP: połączenie, kanał control, ponowne łączenie |
| [jiggler/bluetooth/bluez.py](jiggler/bluetooth/bluez.py) | D-Bus do bluetoothd: adapter, agent parowania, rejestracja SDP |
| [jiggler/bluetooth/\_\_init\_\_.py](jiggler/bluetooth/__init__.py) | `BluetoothMouse`: składa powyższe w jeden context manager |
| [jiggler/sinks.py](jiggler/sinks.py) | Dokąd trafia ruch: Bluetooth albo log (dry-run) |
| [jiggler/settings.py](jiggler/settings.py) | Ustawienia ruchu: plik wspólny dla okienka i usługi, walidacja, odczyt w locie |
| [jiggler/state.py](jiggler/state.py) | Zapamiętany adres slave'a (`/var/lib/jiggler/host`) |
| [jiggler/power.py](jiggler/power.py) | Blokada usypiania mastera |
| [jiggler/jiggler.py](jiggler/jiggler.py) | Pętla: przerwa z losowym odchyleniem, potem wzorzec |
| [jiggler/\_\_main\_\_.py](jiggler/__main__.py) | CLI i złożenie wszystkiego w `ExitStack` (sprzątanie w odwrotnej kolejności) |
| [jiggler/gui/](jiggler/gui/) | Okienko: `model` (stan, bez Tk), `system` (systemctl, bluetoothctl, journalctl), `theme` (leśna paleta), `widgets` (karty, suwaki, kamyk statusu, gałązka na Canvas), `window` (układ) |
| [install.sh](install.sh), [systemd/](systemd/), [polkit/](polkit/), [desktop/](desktop/) | Instalacja: usługi, bluetoothd, uprawnienia, skrót |
| [tests/](tests/) | Testy raportów, wzorców, pętli, kanału control HIDP, rekordu SDP i stanu okienka |

Ciekawostki do własnej analizy:

* `sudo btmon` na masterze pokaże cały ruch radiowy: zapytania SDP slave'a,
  parowanie i raporty myszy.
* Raport leci z nagłówkiem HIDP `a1` (dane, raport wejściowy), np.
  `a1 00 ff 00 00` to „przesuń o 1 piksel w lewo”: bajt `0xff` to −1 w kodzie U2.
* Na slave'ie (Linux) `sudo evtest` pokaże zdarzenia ruchu od „Wireless Optical Mouse”.
* Kształt, wielkość i prędkość ruchu ustawisz w okienku albo opcjami `-p`, `-s` i `--speed`.
  Nowy kształt to funkcja zwracająca punkty łamanej plus wpis w `PATTERNS` i `LABELS`
  w [jiggler/patterns.py](jiggler/patterns.py).
  Zakresy suwaków są w `LIMITS` w [jiggler/settings.py](jiggler/settings.py).
* Nazwę urządzenia zmienisz w stałej `DEVICE_NAME` w [jiggler/bluetooth/sdp.py](jiggler/bluetooth/sdp.py).
