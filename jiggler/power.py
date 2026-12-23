"""Zarządzanie energią mastera: żeby jiggler działał mimo bezczynności.

Dlaczego to jest potrzebne:
  Gdy master wejdzie w standby (suspend), procesor przestaje wykonywać
  programy, a Bluetooth przestaje odpowiadać. Żaden kod nie może
  "ruszać myszą" w trakcie uśpienia. Jedyne skuteczne rozwiązanie to
  NIE dopuścić do uśpienia z powodu bezczynności.

Jak:
  systemd-logind udostępnia "inhibitor locks". Proces trzymający blokadę
  "sleep" + "idle" sprawia, że system nie uśnie (ani przez timeout
  bezczynności, ani przez GNOME/KDE). Ekran może dalej się wygaszać
  i blokować, bo to nie przeszkadza w działaniu Bluetootha.

  Opcjonalnie blokujemy też reakcję na zamknięcie klapy (handle-lid-switch),
  bo zamknięcie laptopa to najczęstszy powód nieplanowanego uśpienia.
"""

import logging
import shutil
import subprocess

from .i18n import tr

log = logging.getLogger(__name__)


class SleepInhibitor:
    """Context manager: trzyma blokadę logind tak długo, jak działa blok `with`.

    Blokadę trzyma proces potomny `systemd-inhibit ... sleep infinity`.
    Gdy go zabijemy, logind automatycznie zdejmuje blokadę; tak samo, gdy
    jiggler padnie, więc nigdy nie zostanie "wisząca" blokada.
    """

    def __init__(self, block_lid: bool = False):
        what = ["sleep", "idle"]
        if block_lid:
            what.append("handle-lid-switch")
        self._what = ":".join(what)
        self._process: subprocess.Popen | None = None

    def __enter__(self) -> "SleepInhibitor":
        if shutil.which("systemd-inhibit") is None:
            log.warning(tr("systemd-inhibit is missing: can't keep the master from sleeping",
                           "Brak systemd-inhibit: nie mogę zablokować usypiania mastera"))
            return self
        self._process = subprocess.Popen([
            "systemd-inhibit",
            f"--what={self._what}",
            "--who=jiggler",
            "--why=" + tr("The mouse jiggler must keep working while the master is idle",
                          "Mouse jiggler musi działać, gdy master jest bezczynny"),
            "--mode=block",
            "sleep", "infinity",
        ])
        log.info(tr("Master sleep inhibitor active (%s)", "Blokada usypiania mastera aktywna (%s)"),
                 self._what)
        return self

    def __exit__(self, *exc) -> None:
        if self._process is None:
            return
        self._process.terminate()
        self._process.wait(timeout=5)
        log.info(tr("Sleep inhibitor released", "Blokada usypiania zdjęta"))
