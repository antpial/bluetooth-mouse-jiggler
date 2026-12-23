"""Punkt wejścia: `sudo python3 -m jiggler [opcje]`.

Tu tylko składamy klocki:
    SleepInhibitor   -> master nie uśnie
    BluetoothMouse   -> master staje się myszą Bluetooth
    BluetoothSink    -> ruchy trafiają do połączenia ze slave'em
    Jiggler          -> pętla wykonująca wzorce ruchu

Język komunikatów i `--help` (en/pl) pochodzi z pliku ustawień, patrz i18n.py.
"""

import argparse
import logging
import time
from datetime import datetime
from pathlib import Path
import os
import signal
import sys
from contextlib import ExitStack

from .bluetooth import BluetoothError, BluetoothMouse
from . import i18n, settings, state, timer
from .i18n import tr
from .jiggler import Jiggler
from .patterns import PATTERNS
from .power import SleepInhibitor
from .sinks import BluetoothSink, LogSink, MouseSink

log = logging.getLogger("jiggler")


def _settings_path(argv: list[str] | None) -> Path:
    """Wstępnie tylko --settings: z tego pliku bierzemy język, zanim powstanie --help."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--settings", type=Path, default=settings.SETTINGS_FILE)
    return pre.parse_known_args(argv)[0].settings


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    i18n.set_language(settings.load(_settings_path(argv)).language)
    p = argparse.ArgumentParser(prog="jiggler", description=tr(
        "Pretends to be a Bluetooth mouse and moves the cursor on another computer now and then.",
        "Udaje mysz Bluetooth i co jakiś czas rusza kursorem na innym komputerze."))
    # Parametry ruchu: bez podania obowiązuje plik ustawień (okienko), zmieniany w locie.
    d = settings.Settings()
    p.add_argument("-i", "--interval", type=float,
                   help=tr(f"average pause between moves in seconds (default {d.interval:.0f})",
                           f"średnia przerwa między ruchami w sekundach (domyślnie {d.interval:.0f})"))
    p.add_argument("-j", "--variance", type=float,
                   help=tr(f"random deviation of the pause in %% (default {d.variance:.0f})",
                           f"losowe odchylenie przerwy w %% (domyślnie {d.variance:.0f})"))
    p.add_argument("-s", "--size", type=int,
                   help=tr(f"movement size in pixels (default {d.size})",
                           f"wielkość ruchu w pikselach (domyślnie {d.size})"))
    p.add_argument("--speed", type=float,
                   help=tr(f"cursor speed in px/s (default {d.speed:.0f})",
                           f"prędkość kursora w px/s (domyślnie {d.speed:.0f})"))
    limit = p.add_mutually_exclusive_group()
    limit.add_argument("--for", dest="run_for", metavar=tr("TIME", "CZAS"),
                       help=tr("run only for the given time, e.g. 90m, 2h, 1h30m",
                               "działaj tylko przez podany czas, np. 90m, 2h, 1h30m"))
    limit.add_argument("--until", metavar=tr("HH:MM", "GODZINA"),
                       help=tr("run until the given time of day, e.g. 17:30 (today or tomorrow)",
                               "działaj do podanej godziny, np. 17:30 (dziś albo jutro)"))
    p.add_argument("--settings", type=Path, default=settings.SETTINGS_FILE,
                   help=tr(f"settings file (default {settings.SETTINGS_FILE})",
                           f"plik ustawień (domyślnie {settings.SETTINGS_FILE})"))
    p.add_argument("-p", "--pattern", choices=list(PATTERNS),
                   help=tr(f"movement shape (default {d.pattern})", f"kształt ruchu (domyślnie {d.pattern})"))
    p.add_argument("--pair", action="store_true",
                   help=tr("pairing mode: the master is visible and accepts a new slave",
                           "tryb parowania: master widoczny i akceptuje nowego slave'a"))
    p.add_argument("--bt-host", metavar=tr("ADDRESS", "ADRES"),
                   help=tr(f"address of the slave the master dials itself "
                           f"(default: last remembered in {state.HOST_FILE})",
                           f"adres slave'a, z którym master sam się łączy "
                           f"(domyślnie ostatni zapamiętany w {state.HOST_FILE})"))
    p.add_argument("--bt-adapter", default="hci0",
                   help=tr("Bluetooth adapter (default hci0)", "adapter Bluetooth (domyślnie hci0)"))
    p.add_argument("--block-lid", action="store_true",
                   help=tr("don't let the master sleep when the lid is closed either",
                           "nie usypiaj mastera także po zamknięciu klapy"))
    p.add_argument("--no-inhibit", action="store_true",
                   help=tr("don't block master sleep", "nie blokuj usypiania mastera"))
    p.add_argument("--dry-run", action="store_true",
                   help=tr("no hardware: only log the moves (no root needed)",
                           "bez sprzętu: tylko loguj ruchy (nie wymaga roota)"))
    p.add_argument("-v", "--verbose", action="store_true", help=tr("more logs", "więcej logów"))
    args = p.parse_args(argv)
    try:
        args.stop_at = _stop_at(args)
    except ValueError as e:
        p.error(str(e))
    return args


def _stop_at(args: argparse.Namespace) -> float | None:
    """--for / --until -> chwila końca (time.time()) albo None."""
    if args.run_for:
        return time.time() + timer.parse_duration(args.run_for)
    if args.until:
        return timer.next_clock_time(args.until, datetime.now()).timestamp()
    return None


def make_sink(args: argparse.Namespace, stack: ExitStack) -> MouseSink:
    """Tworzy ujście ruchu; stack posprząta połączenie przy wyjściu."""
    if args.dry_run:
        return LogSink()
    # Przy parowaniu nie łączymy się sami ze starym slave'em: czekamy na nowego.
    host = args.bt_host or (None if args.pair else state.load_host())
    if host and not args.bt_host:
        log.info(tr("Remembered slave: %s", "Zapamiętany slave: %s"), host)
    link = stack.enter_context(BluetoothMouse(
        adapter=args.bt_adapter, host=host, pair=args.pair, on_connected=state.save_host))
    return BluetoothSink(link)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    if not args.dry_run and os.geteuid() != 0:
        log.error(tr("Pretending to be a Bluetooth mouse needs root: run with sudo",
                     "Udawanie myszy Bluetooth wymaga roota: uruchom przez sudo"))
        return 1

    try:
        with ExitStack() as stack:
            if not args.no_inhibit:
                stack.enter_context(SleepInhibitor(block_lid=args.block_lid))

            sink = make_sink(args, stack)
            watcher = settings.SettingsWatcher(args.settings, overrides={
                "interval": args.interval, "variance": args.variance,
                "size": args.size, "speed": args.speed, "pattern": args.pattern,
                "stop_at": args.stop_at})
            jiggler = Jiggler(sink, watcher)

            # Ctrl+C i `systemctl stop` kończą pętlę łagodnie, a ExitStack sprząta
            # wszystko w odwrotnej kolejności: połączenie Bluetooth, blokada usypiania.
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: jiggler.stop())

            jiggler.run()
    except BluetoothError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
