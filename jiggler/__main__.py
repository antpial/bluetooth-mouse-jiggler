"""Punkt wejścia: `sudo python3 -m jiggler [opcje]`.

Tu tylko składamy klocki:
    SleepInhibitor   -> master nie uśnie
    BluetoothMouse   -> master staje się myszą Bluetooth
    BluetoothSink    -> ruchy trafiają do połączenia ze slave'em
    Jiggler          -> pętla wykonująca wzorce ruchu
"""

import argparse
import logging
import os
import signal
import sys
from contextlib import ExitStack

from .bluetooth import BluetoothError, BluetoothMouse
from .jiggler import Jiggler, Timing
from .patterns import PATTERNS
from . import state
from .power import SleepInhibitor
from .sinks import BluetoothSink, LogSink, MouseSink

log = logging.getLogger("jiggler")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="jiggler", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-i", "--interval", type=float, default=30.0,
                   help="średnia przerwa między poruszeniami w sekundach (domyślnie 30)")
    p.add_argument("-j", "--jitter", type=float, default=10.0,
                   help="losowe odchylenie przerwy +/- w sekundach (domyślnie 10)")
    p.add_argument("-p", "--pattern", choices=sorted(PATTERNS), default="square",
                   help="wzorzec ruchu (domyślnie square: kwadrat 40x40 px)")
    p.add_argument("--step-delay", type=float, default=0.02,
                   help="przerwa między krokami wzorca w sekundach (domyślnie 0.02)")
    p.add_argument("--pair", action="store_true",
                   help="tryb parowania: master widoczny i akceptuje nowego slave'a")
    p.add_argument("--bt-host", metavar="ADRES",
                   help="adres slave'a, z którym master sam się łączy "
                        f"(domyślnie ostatni zapamiętany w {state.HOST_FILE})")
    p.add_argument("--bt-adapter", default="hci0", help="adapter Bluetooth (domyślnie hci0)")
    p.add_argument("--block-lid", action="store_true",
                   help="nie usypiaj mastera także po zamknięciu klapy")
    p.add_argument("--no-inhibit", action="store_true",
                   help="nie blokuj usypiania mastera")
    p.add_argument("--dry-run", action="store_true",
                   help="bez sprzętu: tylko loguj ruchy (nie wymaga roota)")
    p.add_argument("-v", "--verbose", action="store_true", help="więcej logów")
    return p.parse_args(argv)


def make_sink(args: argparse.Namespace, stack: ExitStack) -> MouseSink:
    """Tworzy ujście ruchu; stack posprząta połączenie przy wyjściu."""
    if args.dry_run:
        return LogSink()
    # Przy parowaniu nie łączymy się sami ze starym slave'em: czekamy na nowego.
    host = args.bt_host or (None if args.pair else state.load_host())
    if host and not args.bt_host:
        log.info("Zapamiętany slave: %s", host)
    link = stack.enter_context(BluetoothMouse(
        adapter=args.bt_adapter, host=host, pair=args.pair, on_connected=state.save_host))
    return BluetoothSink(link)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    if not args.dry_run and os.geteuid() != 0:
        log.error("Udawanie myszy Bluetooth wymaga roota: uruchom przez sudo")
        return 1

    try:
        with ExitStack() as stack:
            if not args.no_inhibit:
                stack.enter_context(SleepInhibitor(block_lid=args.block_lid))

            sink = make_sink(args, stack)
            jiggler = Jiggler(sink, PATTERNS[args.pattern],
                              Timing(args.interval, args.jitter, args.step_delay))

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
