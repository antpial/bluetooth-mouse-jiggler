"""Pamięć między uruchomieniami: adres ostatnio połączonego slave'a.

Dzięki temu po jednym parowaniu wystarczy zwykłe uruchomienie, bez --bt-host:
master sam połączy się ze slave'em, którego zna.
"""

import logging
import re
from pathlib import Path

from .i18n import tr

log = logging.getLogger(__name__)

HOST_FILE = Path("/var/lib/jiggler/host")
_ADDRESS = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")


def load_host() -> str | None:
    try:
        host = HOST_FILE.read_text().strip().upper()
    except OSError:
        return None
    return host if _ADDRESS.match(host) else None


def save_host(host: str) -> None:
    if load_host() == host.upper():
        return
    try:
        HOST_FILE.parent.mkdir(parents=True, exist_ok=True)
        HOST_FILE.write_text(host.upper() + "\n")
        log.info(tr("Remembered slave %s", "Zapamiętano slave'a %s"), host)
    except OSError as e:
        log.warning(tr("Couldn't remember the slave's address: %s",
                       "Nie udało się zapamiętać adresu slave'a: %s"), e)
