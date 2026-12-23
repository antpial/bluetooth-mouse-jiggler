"""Główna pętla: co jakiś czas wykonaj wzorzec ruchu.

Ustawienia (przerwa, losowość, wielkość, prędkość) pobiera przy każdym
kroku od SettingsWatcher, więc zmiany z okienka działają od razu: także
w trakcie długiej przerwy, bo ta jest przeliczana, gdy ustawienia się zmienią.
"""

import logging
import random
import threading
import time

from .patterns import STEP_PX, Pattern
from .settings import Settings, SettingsWatcher
from .sinks import MouseSink

log = logging.getLogger(__name__)

SETTINGS_POLL_S = 1.0


class Jiggler:
    def __init__(self, sink: MouseSink, pattern: Pattern, settings: SettingsWatcher,
                 rng: random.Random | None = None):
        self._sink = sink
        self._pattern = pattern
        self._settings = settings
        self._rng = rng or random.Random()
        # Event zamiast time.sleep(): stop() przerywa czekanie natychmiast.
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        log.info("Jiggler działa: %s", self._settings.current().describe())
        while self._wait_pause():
            self._jiggle_once(self._settings.current())

    def _wait_pause(self) -> bool:
        """Czeka losową przerwę. Zwraca False, gdy trzeba kończyć program."""
        started = time.monotonic()
        pause = self._draw_pause(self._settings.current())
        while True:
            remaining = pause - (time.monotonic() - started)
            if remaining <= 0:
                return True
            if self._stop.wait(min(SETTINGS_POLL_S, remaining)):
                return False
            if self._settings.poll():
                # Nowa przerwa liczy się od początku obecnej, więc skrócenie
                # z 10 min do 10 s działa od razu.
                pause = self._draw_pause(self._settings.current())

    def _draw_pause(self, s: Settings) -> float:
        return max(0.1, s.interval + self._rng.uniform(-s.jitter, s.jitter))

    def _jiggle_once(self, s: Settings) -> None:
        step_delay = STEP_PX / s.speed  # prędkość [px/s] = krok [px] / przerwa [s]
        moves = self._pattern(self._rng, s.size)
        delivered = 0
        for move in moves:
            if self._stop.is_set():
                return
            delivered += self._sink.send(move)
            self._stop.wait(step_delay)

        if delivered == len(moves):
            log.debug("Poruszono myszą (%d kroków)", delivered)
        else:
            log.warning("Slave odebrał %d/%d kroków (odłączony albo śpi?)",
                        delivered, len(moves))
