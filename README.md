<h1 align="center">🌿 Jiggler</h1>

<p align="center">
  <b>A Linux laptop pretends to be a Bluetooth mouse and gently moves the cursor on another computer,<br>
  so that it doesn't go to sleep, blank its screen or show an "away" status.</b>
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-5e7d47">
  <img alt="Linux" src="https://img.shields.io/badge/master-Linux%20%2B%20BlueZ-7a5c45">
  <img alt="Slave" src="https://img.shields.io/badge/slave-Windows%20%7C%20macOS%20%7C%20Linux-6c9fb5">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-system%20only-a8a194">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-d49d48"></a>
</p>

<p align="center">
  <img src="docs/screenshot-en.png" alt="Jiggler window: status, buttons and run time on the left, shape and movement sliders on the right" width="720">
</p>

The target computer (**slave**) sees an ordinary Bluetooth mouse called
"Wireless Optical Mouse". Nothing needs to be installed on it: no drivers,
no admin rights. You pair the mouse like any other. All the work is done
by the Linux laptop (**master**).

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Master sleep](#master-sleep)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [Development](#development)
- [License](#license)

## Features

- **A real Bluetooth mouse.** The master presents itself as a HID device
  with its own SDP record and the "mouse" device class, so the slave needs no software.
- **Movement shapes:** square, circle, heart, star, figure eight, penis,
  an invisible 1 px nudge and a random wander.
- **The cursor always returns to its starting point.** Shapes are drawn only
  with equal horizontal and vertical steps, so pointer acceleration on the
  slave doesn't make the cursor drift over time.
- **Adjustable rhythm:** frequency (from 5 s to 10 min), randomness of the
  pauses, size and speed of the movement. Changes apply immediately, without
  dropping the connection.
- **Run time:** for 30 min, 1 h, 2 h, 4 h or until a chosen time of day.
  After that the jiggler turns itself off, even with the window closed.
- **A window** in a calm, forest style, laid out in two columns, that fits a
  laptop screen without scrolling. It has on/off, run time, shape and rhythm,
  pairing of new devices, a list of paired devices and a live log.
  Below the run time card sits a dachshund 🐕 that is worth clicking.
- **English or Polish.** The window, the logs and `--help` are in English by
  default; one click on **EN / PL** in the window's header switches everything,
  including the logs of the running service.
- **Reconnects by itself.** The master remembers the slave and reconnects
  after the slave sleeps or goes out of range.
- **The master won't fall asleep** from inactivity, although its screen may still blank.
- **`--dry-run` mode** for testing without Bluetooth and without root.

## How it works

```mermaid
flowchart LR
    subgraph master ["Master (Linux)"]
        gui["Window<br/>(user)"] -- "systemctl + polkit" --> svc["jiggler service<br/>(root)"]
        gui -- "/etc/jiggler/settings.json" --> svc
        svc -- "D-Bus: SDP, adapter, agent" --> bluez["bluetoothd"]
        svc -- "L2CAP 0x11 / 0x13 (HIDP)" --> radio(("Bluetooth"))
    end
    radio -- "mouse reports" --> slave["Slave<br/>sees “Wireless Optical Mouse”"]
```

1. The service registers a HID **SDP record** in BlueZ with an ordinary mouse
   descriptor and sets the adapter class to "pointing device".
2. It handles both HIDP **L2CAP** channels itself: control and interrupt.
   It answers host requests and sends 4-byte movement reports.
3. A Bluetooth mouse initiates the connection itself, so the master remembers
   the slave's address and retries the connection every 10 s.
4. The window runs as a normal user. It controls the service through
   `systemctl` and passes the movement rhythm and the time limit through a
   settings file that the service watches live.
5. The time limit is enforced by the service itself: it stops at the set time,
   so this works even when the window is closed.

## Requirements

| | |
|---|---|
| **Master** | Linux with systemd and BlueZ 5 (tested on Ubuntu 24.04, BlueZ 5.72), a Bluetooth Classic adapter |
| **Packages** | `python3` (3.10+), `python3-dbus`, `python3-gi`, `python3-tk`, `bluez` (with `hciconfig`) |
| **Slave** | Any system with Bluetooth: Windows, macOS, Linux |

```bash
sudo apt install python3-dbus python3-gi python3-tk bluez
```

> [!IMPORTANT]
> The installer disables the `input` plugin in bluetoothd, because it occupies
> the HID channels the jiggler must listen on. **While the jiggler is installed,
> you can't connect your own Bluetooth mouse or keyboard to the master.**
> `sudo ./uninstall.sh` restores normal behavior.

## Installation

```bash
git clone https://github.com/antpial/bluetooth-mouse-jiggler.git jiggler
cd jiggler
sudo ./install.sh
```

The installer:

- copies the code to `/opt/jiggler`, owned by root. The service runs as root,
  so a normal user must not be able to change its code,
- installs the services `jiggler.service` (running) and `jiggler-pair.service` (pairing),
- disables the `input` plugin in bluetoothd,
- adds a polkit rule: members of the `sudo` group can start and stop these two
  services without a password,
- creates `/etc/jiggler/settings.json`, writable by the `sudo` group,
- adds "Jiggler" to the application menu.

Run `sudo ./install.sh` again after changing the code. Remove everything with
`sudo ./uninstall.sh`.

## Usage

### Window

Start **Jiggler** from the application menu, or run `python3 -m jiggler.gui`
in `/opt/jiggler`.

1. Click **Pair a new device**.
2. On the slave, open the Bluetooth settings, choose "Add device"
   and click **Wireless Optical Mouse**.
3. Once connected, the master turns off its visibility and remembers the slave.
   From then on, **Turn on** is all you need.

The window has two columns:

| Left: what and when | Right: how |
|---|---|
| Connection status, **Turn on / Turn off**, **Pair a new device** | Movement shape: eight tiles with a preview |
| **Run time:** no limit, 30 min, 1 h, 2 h, 4 h or **Until** a time of day (e.g. `17:30`) | Sliders: frequency, pause randomness, size and speed |

- Choosing a run time turns the jiggler on right away. Below the buttons you
  can see when it will stop, e.g. "Will stop at 17:30 (in 1 h 12 min)".
  Turning it off manually clears the limit.
- Shape and rhythm changes apply immediately, without dropping the connection.
  "Restore defaults" doesn't touch the run time or the language.
- The list of paired devices and the log are under "Details", below both columns.
- **EN / PL** in the header switches the language. The choice is saved, and the
  running service switches its log messages within a second.
- **Closing the window turns the jiggler off** and clears the limit;
  minimizing it does not.

### Terminal

```bash
sudo systemctl start jiggler          # same as "Turn on"
sudo systemctl start jiggler-pair     # same as "Pair a new device"
journalctl -u jiggler -u jiggler-pair -f
```

You can also run the program directly, without the services:

```bash
sudo python3 -m jiggler --pair                 # pairing
sudo python3 -m jiggler                        # last remembered slave
sudo python3 -m jiggler -p heart -s 80 -i 60   # an 80 px heart every minute
sudo python3 -m jiggler --until 17:30          # until 17:30, then stop
python3 -m jiggler --dry-run -i 5 -j 0         # no Bluetooth, no root: moves go to the log
```

| Option | Meaning | Default |
|---|---|---|
| `-p`, `--pattern` | shape: `square`, `circle`, `heart`, `star`, `infinity`, `penis`, `nudge`, `wander` | `square` |
| `-i`, `--interval` | average pause between moves [s] | 30 |
| `-j`, `--variance` | random deviation of the pause [%] | 30 |
| `-s`, `--size` | movement size [px] | 40 |
| `--speed` | cursor speed [px/s] | 200 |
| `--for TIME` | run for the given time: `90m`, `2h`, `1h30m` (a plain number means minutes) | no limit |
| `--until TIME` | run until the given time of day, e.g. `17:30` (tomorrow if it has already passed) | no limit |
| `--pair` | pairing mode (master visible to new devices) | |
| `--bt-host ADDRESS` | which slave to connect to | last remembered |
| `--block-lid` | don't let the master sleep when the lid is closed either | |
| `--dry-run` | no hardware: only log the moves | |

Movement options given in the terminal take precedence over the window's settings.
The terminal uses the language chosen in the window (English until you pick Polish).
Full list: `python3 -m jiggler --help`.

## Master sleep

A sleeping computer doesn't run code and its Bluetooth goes quiet, so the
mouse can't move during sleep. That's why the jiggler doesn't let the master
sleep because of inactivity at all:

- it holds a systemd-logind `sleep:idle` inhibitor, which GNOME, KDE and logind
  respect; the screen can still blank and lock,
- with `--block-lid` it also blocks sleeping when the lid is closed,
- the inhibitor goes away with the process, even after a crash.

A forced sleep (`systemctl suspend -i`, a drained battery) still works.
After waking up, the master reconnects to the slave by itself.

## Security

- New pairings are accepted **only in pairing mode**, which turns itself off
  after the first connection.
- The HID channels require a paired, encrypted connection.
- The pairing agent allows paired devices only the HID service. It rejects,
  for example, attempts to connect as headphones.
- The settings file is writable by the `sudo` group, so the service treats it
  as untrusted data: it reads only numbers, the shape name and the end time,
  clamping them to safe ranges.
- The polkit rule covers only `start`, `stop` and `restart` of the two jiggler
  services, and only for locally logged-in members of the `sudo` group.

## Troubleshooting

<details>
<summary><b>Slave: "Can't connect"</b></summary>

- **After pairing again:** the slave removed the pairing but the master still
  remembers the old key. In the window, under "Details", select the
  device and click **Forget selected**, or run
  `bluetoothctl remove <address>`, then pair again.
- **When clicking "Connect" on the slave:** you don't need to. The mouse
  initiates the connection, so the master connects by itself within about 10 s
  of being turned on.
</details>

<details>
<summary><b>"L2CAP channel 0x11 is busy"</b></summary>

Another jiggler is already running, or bluetoothd has the `input` plugin enabled.
`sudo ./install.sh` installs the right configuration and restarts bluetoothd.
</details>

<details>
<summary><b>The cursor doesn't return exactly to its place</b></summary>

The built-in shapes are immune to pointer acceleration. If you write your own
pattern, the movement "there" and "back" must consist of steps of the same
length (see `jiggler/patterns.py`).
</details>

<details>
<summary><b>The jiggler turned itself off</b></summary>

Most likely the run time is up. The log (`journalctl -u jiggler`) then shows
"Time is up: stopping as the time limit says". Turning it on again starts it
without a limit.
</details>

<details>
<summary><b>The desktop shortcut doesn't start</b></summary>

Right-click it and choose "Allow Launching".
</details>

You can watch all radio traffic with `sudo btmon`.

## Project layout

```
jiggler/
├── hid.py            HID mouse descriptor and the 4-byte report
├── patterns.py       movement shapes → equal axis-aligned steps
├── settings.py       settings shared by the window and the service, live reload
├── i18n.py           English / Polish messages: tr("Connected", "Połączono")
├── jiggler.py        loop: a pause with random deviation, then a shape
├── timer.py          run time: "for 2 h" or "until 17:30"
├── sinks.py          where moves go: Bluetooth or the log (--dry-run)
├── power.py          master sleep inhibitor
├── state.py          remembered slave address
├── __main__.py       CLI, puts everything together in an ExitStack
├── bluetooth/
│   ├── sdp.py        SDP record: the mouse's "business card"
│   ├── hidp.py       L2CAP sockets, control channel, reconnecting
│   └── bluez.py      D-Bus: adapter, pairing agent, device class
└── gui/
    ├── model.py      state from the logs, formatting (no Tk)
    ├── system.py     systemctl, bluetoothctl, journalctl
    ├── theme.py      forest palette and fonts
    ├── widgets.py    rounded cards, sliders, shape tiles
    ├── dachshund.py  the dachshund 🐕
    ├── icon.png      app icon (also installed to the application menu)
    └── window.py     window layout: two columns and details
install.sh, uninstall.sh   system installation
systemd/, polkit/, desktop/   services, permissions, shortcut
tests/                tests (no hardware needed)
```

The code is written to be read: every module starts with an explanation of
**why** it works the way it does. Code comments are in Polish; every message
the user sees has an English and a Polish version side by side, in `tr(en, pl)`.
A good reading order is the order of the list above.

## Development

```bash
python3 -m unittest -v                  # tests: HID reports, shapes, settings, time limit, languages, HIDP, SDP, window
python3 -m jiggler --dry-run -i 5 -j 0  # the loop without Bluetooth
python3 -m jiggler.gui                  # the window from the project directory
```

Things to explore on your own:

- `sudo btmon` shows the slave's SDP queries, pairing and the mouse reports.
  The report `a1 00 fc 00 00` means "move 4 pixels left": `a1` is the HIDP
  header and `0xfc` is −4 in two's complement.
- On a Linux slave, `sudo evtest` shows events from "Wireless Optical Mouse".
- A new shape is a function returning the points of a polyline, plus an entry
  in `PATTERNS`, `LABELS` and `TRACED` in `jiggler/patterns.py`. The tile in the
  window and the tests appear automatically.

## License

The project is available under the [MIT](LICENSE) license: you may use, modify
and distribute it, including commercially, as long as you keep the copyright
notice and the license text.
