<h1 align="center">🌿 Jiggler</h1>

<p align="center">
  <b>Laptop z Linuksem udaje mysz Bluetooth i spokojnie porusza kursorem na drugim komputerze,<br>
  żeby ten nie uśpił się, nie wygasił ekranu i nie pokazywał statusu „nieobecny”.</b>
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-5e7d47">
  <img alt="Linux" src="https://img.shields.io/badge/master-Linux%20%2B%20BlueZ-7a5c45">
  <img alt="Slave" src="https://img.shields.io/badge/slave-Windows%20%7C%20macOS%20%7C%20Linux-6c9fb5">
  <img alt="Bez zależności" src="https://img.shields.io/badge/zale%C5%BCno%C5%9Bci-tylko%20systemowe-a8a194">
  <a href="LICENSE"><img alt="Licencja MIT" src="https://img.shields.io/badge/licencja-MIT-d49d48"></a>
</p>

<p align="center">
  <img src="docs/screenshot.png" alt="Okno aplikacji Jiggler: po lewej status, przyciski i czas działania, po prawej kształt i suwaki rytmu ruchu" width="720">
</p>

Komputer docelowy (**slave**) widzi zwykłą mysz Bluetooth o nazwie
„Wireless Optical Mouse”. Nie trzeba na nim niczego instalować, nie są
potrzebne sterowniki ani uprawnienia administratora: wystarczy sparować
mysz jak każdą inną. Całą pracę wykonuje laptop z Linuksem (**master**).

## Spis treści

- [Funkcje](#funkcje)
- [Jak to działa](#jak-to-działa)
- [Wymagania](#wymagania)
- [Instalacja](#instalacja)
- [Użycie](#użycie)
- [Uśpienie mastera](#uśpienie-mastera)
- [Bezpieczeństwo](#bezpieczeństwo)
- [Rozwiązywanie problemów](#rozwiązywanie-problemów)
- [Budowa projektu](#budowa-projektu)
- [Rozwój](#rozwój)
- [Licencja](#licencja)

## Funkcje

- **Prawdziwa mysz Bluetooth.** Master przedstawia się jako urządzenie HID
  z własnym rekordem SDP i klasą „mysz”, więc slave nie potrzebuje żadnego oprogramowania.
- **Kształty ruchu:** kwadrat, koło, serce, gwiazda, ósemka, siusiak,
  niewidoczne drgnięcie o 1 px i losowe błądzenie.
- **Kursor zawsze wraca na miejsce.** Kształty są rysowane wyłącznie równymi
  krokami poziomymi i pionowymi, więc przyspieszenie wskaźnika na slave'ie
  nie przesuwa kursora z czasem.
- **Regulowany rytm:** częstotliwość (od 5 s do 10 min), losowość przerw,
  wielkość ruchu i prędkość. Zmiany działają od razu, bez zrywania połączenia.
- **Czas działania:** na 30 min, 1 h, 2 h, 4 h albo do wybranej godziny.
  Potem jiggler sam się wyłącza, nawet przy zamkniętym okienku.
- **Okienko** w spokojnym, leśnym stylu, z dwiema kolumnami, mieści się na
  ekranie laptopa bez przewijania. Zawiera włączanie i wyłączanie, czas działania,
  kształt i rytm ruchu, parowanie nowych urządzeń, listę sparowanych urządzeń
  i log na żywo. Pod czasem działania czeka jamnik 🐕, którego warto kliknąć.
- **Samo się łączy.** Master pamięta slave'a i po jego uśpieniu albo
  oddaleniu się wznawia połączenie.
- **Master nie zaśnie** z powodu bezczynności, ale ekran może się wygaszać.
- **Tryb `--dry-run`** do testów bez Bluetootha i bez roota.

## Jak to działa

```mermaid
flowchart LR
    subgraph master ["Master (Linux)"]
        gui["Okienko<br/>(użytkownik)"] -- "systemctl + polkit" --> svc["Usługa jiggler<br/>(root)"]
        gui -- "/etc/jiggler/settings.json" --> svc
        svc -- "D-Bus: SDP, adapter, agent" --> bluez["bluetoothd"]
        svc -- "L2CAP 0x11 / 0x13 (HIDP)" --> radio(("Bluetooth"))
    end
    radio -- "raporty myszy" --> slave["Slave<br/>widzi „Wireless Optical Mouse”"]
```

1. Usługa rejestruje w BlueZ **rekord SDP** urządzenia HID z deskryptorem
   zwykłej myszy i ustawia klasę adaptera na „urządzenie wskazujące”.
2. Sama obsługuje oba kanały **L2CAP** protokołu HIDP: control i interrupt.
   Odpowiada na zapytania hosta i wysyła 4-bajtowe raporty ruchu.
3. Mysz Bluetooth sama inicjuje połączenie, dlatego master pamięta adres
   slave'a i ponawia połączenie co 10 s.
4. Okienko działa jako zwykły użytkownik. Usługą steruje przez `systemctl`,
   a rytm ruchu i limit czasu przekazuje przez plik ustawień, który usługa
   śledzi w locie.
5. Limitu czasu pilnuje sama usługa: o ustalonej godzinie kończy pracę,
   więc działa to także wtedy, gdy okienko jest zamknięte.

## Wymagania

| | |
|---|---|
| **Master** | Linux z systemd i BlueZ 5 (testowane na Ubuntu 24.04, BlueZ 5.72), adapter Bluetooth Classic |
| **Pakiety** | `python3` (3.10+), `python3-dbus`, `python3-gi`, `python3-tk`, `bluez` (z `hciconfig`) |
| **Slave** | Dowolny system z Bluetoothem: Windows, macOS, Linux |

```bash
sudo apt install python3-dbus python3-gi python3-tk bluez
```

> [!IMPORTANT]
> Instalator wyłącza w bluetoothd wtyczkę `input`, bo zajmuje kanały HID,
> na których musi nasłuchiwać jiggler. **Dopóki jiggler jest zainstalowany,
> do mastera nie podłączysz własnej myszy ani klawiatury Bluetooth.**
> `sudo ./uninstall.sh` przywraca zwykłe działanie.

## Instalacja

```bash
git clone <adres-tego-repozytorium> jiggler
cd jiggler
sudo ./install.sh
```

Instalator:

- kopiuje kod do `/opt/jiggler`, którego właścicielem jest root. Usługa działa
  jako root, więc jej kodu nie może zmieniać zwykły użytkownik,
- instaluje usługi `jiggler.service` (praca) i `jiggler-pair.service` (parowanie),
- wyłącza wtyczkę `input` w bluetoothd,
- dodaje regułę polkit: członkowie grupy `sudo` włączają i wyłączają te dwie
  usługi bez podawania hasła,
- tworzy `/etc/jiggler/settings.json`, zapisywalny dla grupy `sudo`,
- dodaje „Jiggler” do menu aplikacji.

Po zmianach w kodzie uruchom `sudo ./install.sh` ponownie. Wszystko usuniesz
poleceniem `sudo ./uninstall.sh`.

## Użycie

### Okienko

Uruchom **Jiggler** z menu aplikacji albo poleceniem `python3 -m jiggler.gui`
w katalogu `/opt/jiggler`.

1. Kliknij **Sparuj nowe urządzenie**.
2. Na slave'ie otwórz ustawienia Bluetooth, wybierz „Dodaj urządzenie”
   i kliknij **Wireless Optical Mouse**.
3. Po połączeniu master sam wyłącza widoczność i zapamiętuje slave'a.
   Od tej pory wystarczy **Włącz**.

Okno ma dwie kolumny:

| Lewa: co i kiedy | Prawa: jak |
|---|---|
| Status połączenia, **Włącz / Wyłącz**, **Sparuj nowe urządzenie** | Kształt ruchu: osiem kafelków z podglądem |
| **Czas działania:** bez limitu, 30 min, 1 h, 2 h, 4 h albo „do godziny” (np. `17:30`) | Suwaki: częstotliwość, losowość przerw, wielkość i prędkość |

- Wybór czasu od razu włącza jigglera. Pod przyciskami widać, kiedy się
  wyłączy, np. „Wyłączy się o 17:30 (za 1 h 12 min)”. Ręczne **Wyłącz** kasuje limit.
- Zmiany kształtu i rytmu działają od razu, bez zrywania połączenia.
  „Przywróć domyślne” nie rusza ustawionego czasu.
- Lista sparowanych urządzeń i log są pod „Szczegóły”, pod obiema kolumnami.
- **Zamknięcie okna wyłącza jigglera** i kasuje limit, a zminimalizowanie nie.

### Terminal

```bash
sudo systemctl start jiggler          # to samo co „Włącz”
sudo systemctl start jiggler-pair     # to samo co „Sparuj”
journalctl -u jiggler -u jiggler-pair -f
```

Program można też uruchomić bezpośrednio, bez usług:

```bash
sudo python3 -m jiggler --pair                 # parowanie
sudo python3 -m jiggler                        # ostatni zapamiętany slave
sudo python3 -m jiggler -p heart -s 80 -i 60   # serce 80 px co minutę
sudo python3 -m jiggler --until 17:30          # do 17:30, potem koniec
python3 -m jiggler --dry-run -i 5 -j 0         # bez Bluetootha i roota: ruchy w logu
```

| Opcja | Znaczenie | Domyślnie |
|---|---|---|
| `-p`, `--pattern` | kształt: `square`, `circle`, `heart`, `star`, `infinity`, `penis`, `nudge`, `wander` | `square` |
| `-i`, `--interval` | średnia przerwa między ruchami [s] | 30 |
| `-j`, `--variance` | losowe odchylenie przerwy [%] | 30 |
| `-s`, `--size` | wielkość ruchu [px] | 40 |
| `--speed` | prędkość kursora [px/s] | 200 |
| `--for CZAS` | działaj przez podany czas: `90m`, `2h`, `1h30m` (sama liczba = minuty) | bez limitu |
| `--until GODZINA` | działaj do podanej godziny, np. `17:30` (jutro, jeśli już minęła) | bez limitu |
| `--pair` | tryb parowania (master widoczny dla nowych urządzeń) | |
| `--bt-host ADRES` | z którym slave'em się łączyć | ostatni zapamiętany |
| `--block-lid` | nie usypiaj mastera także po zamknięciu klapy | |
| `--dry-run` | bez sprzętu: tylko loguj ruchy | |

Opcje ruchu podane w terminalu mają pierwszeństwo przed ustawieniami z okienka.
Pełna lista: `python3 -m jiggler --help`.

## Uśpienie mastera

Uśpiony komputer nie wykonuje kodu, a jego Bluetooth milknie, więc w trakcie
uśpienia nie da się ruszać myszą. Dlatego jiggler w ogóle nie dopuszcza do
uśpienia mastera z powodu bezczynności:

- trzyma blokadę systemd-logind `sleep:idle`, którą respektują GNOME, KDE i logind;
  ekran nadal może się wygasić i zablokować,
- z `--block-lid` blokuje też usypianie po zamknięciu klapy,
- blokada znika razem z procesem, także po awarii.

Wymuszone uśpienie (`systemctl suspend -i`, rozładowana bateria) nadal zadziała.
Po wybudzeniu master sam połączy się ponownie ze slave'em.

## Bezpieczeństwo

- Nowe parowania są akceptowane **tylko w trybie parowania**, który wyłącza się
  sam po pierwszym połączeniu.
- Kanały HID wymagają sparowanego i szyfrowanego połączenia.
- Agent parowania zezwala sparowanym urządzeniom wyłącznie na usługę HID.
  Odrzuca np. próby połączenia jak ze słuchawkami.
- Plik ustawień jest zapisywalny dla grupy `sudo`, więc usługa traktuje go
  jak niezaufane dane: czyta wyłącznie liczby, nazwę kształtu i godzinę końca,
  przycinając je do bezpiecznych zakresów.
- Reguła polkit obejmuje tylko `start`, `stop` i `restart` dwóch usług jigglera,
  wyłącznie dla zalogowanych lokalnie członków grupy `sudo`.

## Rozwiązywanie problemów

<details>
<summary><b>Slave: „Nie można nawiązać połączenia”</b></summary>

- **Po ponownym parowaniu:** slave usunął parowanie, a master nadal pamięta
  stary klucz. W okienku pod „Szczegóły” zaznacz urządzenie i kliknij
  **Zapomnij wybrane** (albo `bluetoothctl remove <adres>`), potem sparuj od nowa.
- **Przy klikaniu „Połącz” na slave'ie:** nie trzeba tego robić. Połączenie
  inicjuje mysz, więc master sam połączy się w ciągu około 10 s od włączenia.
</details>

<details>
<summary><b>„Kanał L2CAP 0x11 jest zajęty”</b></summary>

Działa już inny jiggler albo bluetoothd ma włączoną wtyczkę `input`.
`sudo ./install.sh` instaluje odpowiednią konfigurację i restartuje bluetoothd.
</details>

<details>
<summary><b>Kursor nie wraca dokładnie na miejsce</b></summary>

Wbudowane kształty są odporne na przyspieszenie wskaźnika. Jeśli dopisujesz
własny wzorzec, ruch „tam” i „z powrotem” musi składać się z kroków o tej
samej długości (patrz `jiggler/patterns.py`).
</details>

<details>
<summary><b>Jiggler sam się wyłączył</b></summary>

Najpewniej minął ustawiony czas działania. W logu (`journalctl -u jiggler`)
pojawi się wtedy „Czas minął: wyłączam się zgodnie z ustawionym limitem”.
Ponowne **Włącz** uruchamia go już bez limitu.
</details>

<details>
<summary><b>Skrót na pulpicie się nie uruchamia</b></summary>

Kliknij go prawym przyciskiem i wybierz „Zezwól na uruchamianie”.
</details>

Cały ruch radiowy podejrzysz poleceniem `sudo btmon`.

## Budowa projektu

```
jiggler/
├── hid.py            deskryptor HID myszy i 4-bajtowy raport
├── patterns.py       kształty ruchu → równe kroki osiowe
├── settings.py       ustawienia wspólne dla okienka i usługi, odczyt w locie
├── jiggler.py        pętla: przerwa z losowym odchyleniem, potem kształt
├── timer.py          czas działania: „na 2 h” albo „do 17:30”
├── sinks.py          dokąd trafia ruch: Bluetooth albo log (--dry-run)
├── power.py          blokada usypiania mastera
├── state.py          zapamiętany adres slave'a
├── __main__.py       CLI, składa całość w ExitStack
├── bluetooth/
│   ├── sdp.py        rekord SDP: „wizytówka” myszy
│   ├── hidp.py       gniazda L2CAP, kanał control, ponowne łączenie
│   └── bluez.py      D-Bus: adapter, agent parowania, klasa urządzenia
└── gui/
    ├── model.py      stan z logów, formatowanie (bez Tk)
    ├── system.py     systemctl, bluetoothctl, journalctl
    ├── theme.py      leśna paleta i czcionki
    ├── widgets.py    zaokrąglone karty, suwaki, kafelki kształtów
    ├── dachshund.py  jamnik 🐕
    └── window.py     układ okna: dwie kolumny i szczegóły
install.sh, uninstall.sh   instalacja systemowa
systemd/, polkit/, desktop/   usługi, uprawnienia, skrót
tests/                testy (bez sprzętu)
```

Kod jest pisany tak, żeby dało się go czytać: każdy moduł zaczyna się
opisem, **dlaczego** działa tak, jak działa. Komentarze i komunikaty są
po polsku. Dobra kolejność czytania to kolejność z listy powyżej.

## Rozwój

```bash
python3 -m unittest -v                  # testy: raporty HID, kształty, ustawienia, limit czasu, HIDP, SDP, okienko
python3 -m jiggler --dry-run -i 5 -j 0  # pętla bez Bluetootha
python3 -m jiggler.gui                  # okienko z katalogu projektu
```

Ciekawostki do własnej analizy:

- `sudo btmon` pokazuje zapytania SDP slave'a, parowanie i raporty myszy.
  Raport `a1 00 fc 00 00` to „przesuń o 4 piksele w lewo”: `a1` to nagłówek HIDP,
  a `0xfc` to −4 w kodzie U2.
- Na slave'ie z Linuksem `sudo evtest` pokaże zdarzenia od „Wireless Optical Mouse”.
- Nowy kształt to funkcja zwracająca punkty łamanej oraz wpis w `PATTERNS`,
  `LABELS` i `TRACED` w `jiggler/patterns.py`. Kafelek w okienku i testy
  pojawią się same.

## Licencja

Projekt jest udostępniony na licencji [MIT](LICENSE): możesz go używać,
zmieniać i rozpowszechniać, także komercyjnie, pod warunkiem zachowania
informacji o prawach autorskich i treści licencji.
