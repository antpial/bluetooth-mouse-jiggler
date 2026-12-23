"""Główna pętla: co jakiś czas wykonaj wzorzec ruchu.

Ustawienia (kształt, przerwa, losowość, wielkość, prędkość) pobiera przy każdym
kroku od SettingsWatcher, więc zmiany z okienka działają od razu: także
w trakcie długiej przerwy, bo ta jest przeliczana, gdy ustawienia się zmienią.

Limit czasu (stop_at) sprawdza co sekundę w przerwach między ruchami, więc
zaczęty kształt zawsze zostaje dokończony i kursor wraca na miejsce. Limit
sprzed uruchomienia (np. pozostałość z poprzedniej sesji) jest pomijany.
"""

import logging
import random
import threading
import time

from .i18n import tr
from .patterns import PATTERNS, STEP_PX
from .settings import Settings, SettingsWatcher
from .timer import format_stop_at
from .sinks import MouseSink

log = logging.getLogger(__name__)

SETTINGS_POLL_S = 1.0


class Jiggler:
    def __init__(self, sink: MouseSink, settings: SettingsWatcher,
                 rng: random.Random | None = None, clock=time.time):
        self._sink = sink
        self._settings = settings
        self._clock = clock                  # zegar ścienny; w testach podmieniany
        self._started_at = clock()
        self._announced_stop: float | None = None
        self._rng = rng or random.Random()
        # Event zamiast time.sleep(): stop() przerywa czekanie natychmiast.
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        log.info(tr("Jiggler running: %s", "Jiggler działa: %s"), self._settings.current().describe())
        self._announce_limit()
        while self._wait_pause():
            self._jiggle_once(self._settings.current())

    def _stop_at(self) -> float | None:
        """Obowiązujący limit; ten sprzed uruchomienia to pozostałość, pomijamy go."""
        stop_at = self._settings.current().stop_at
        return stop_at if stop_at and stop_at > self._started_at else None

    def _time_is_up(self) -> bool:
        stop_at = self._stop_at()
        if stop_at is not None and self._clock() >= stop_at:
            log.info(tr("Time is up: stopping as the time limit says",
                        "Czas minął: wyłączam się zgodnie z ustawionym limitem"))
            return True
        return False

    def _announce_limit(self) -> None:
        stop_at = self._stop_at()
        if stop_at != self._announced_stop:
            self._announced_stop = stop_at
            if stop_at is None:
                log.info(tr("No time limit", "Bez limitu czasu"))
            else:
                log.info(tr("Stopping %s", "Wyłączę się %s"), format_stop_at(stop_at, self._clock()))

    def _wait_pause(self) -> bool:
        """Czeka losową przerwę. Zwraca False, gdy trzeba kończyć program."""
        started = time.monotonic()
        pause = self._draw_pause(self._settings.current())
        while True:
            if self._time_is_up():
                return False
            remaining = pause - (time.monotonic() - started)
            if remaining <= 0:
                return True
            if self._stop.wait(min(SETTINGS_POLL_S, remaining)):
                return False
            if self._settings.poll():
                # Nowa przerwa liczy się od początku obecnej, więc skrócenie
                # z 10 min do 10 s działa od razu.
                pause = self._draw_pause(self._settings.current())
                self._announce_limit()

    def _draw_pause(self, s: Settings) -> float:
        return max(0.1, s.interval + self._rng.uniform(-s.jitter, s.jitter))

    def _jiggle_once(self, s: Settings) -> None:
        step_delay = STEP_PX / s.speed  # prędkość [px/s] = krok [px] / przerwa [s]
        moves = PATTERNS[s.pattern](self._rng, s.size)
        delivered = 0
        for move in moves:
            if self._stop.is_set():
                return
            delivered += self._sink.send(move)
            self._stop.wait(step_delay)

        if delivered == len(moves):
            log.debug(tr("Moved the mouse (%d steps)", "Poruszono myszą (%d kroków)"), delivered)
        else:
            log.warning(tr("Slave received %d/%d steps (disconnected or asleep?)",
                           "Slave odebrał %d/%d kroków (odłączony albo śpi?)"),
                        delivered, len(moves))
