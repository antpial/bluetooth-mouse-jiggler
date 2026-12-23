"""Główna pętla: co jakiś czas wykonaj wzorzec ruchu."""

import logging
import random
import threading
from dataclasses import dataclass

from .patterns import Pattern
from .sinks import MouseSink

log = logging.getLogger(__name__)


@dataclass
class Timing:
    interval: float    # średnia przerwa między poruszeniami [s]
    jitter: float      # losowe odchylenie przerwy +/- [s], żeby ruch nie był "zegarowy"
    step_delay: float  # przerwa między krokami jednego wzorca [s]


class Jiggler:
    def __init__(self, sink: MouseSink, pattern: Pattern, timing: Timing,
                 rng: random.Random | None = None):
        self._sink = sink
        self._pattern = pattern
        self._timing = timing
        self._rng = rng or random.Random()
        # Event zamiast time.sleep(): stop() przerywa czekanie natychmiast.
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        log.info("Jiggler działa: co ~%.0f s (+/- %.0f s)",
                 self._timing.interval, self._timing.jitter)
        while not self._stop.wait(self._next_pause()):
            self._jiggle_once()

    def _next_pause(self) -> float:
        t = self._timing
        return max(0.1, t.interval + self._rng.uniform(-t.jitter, t.jitter))

    def _jiggle_once(self) -> None:
        delivered = 0
        moves = self._pattern(self._rng)
        for move in moves:
            if self._stop.is_set():
                return
            delivered += self._sink.send(move)
            self._stop.wait(self._timing.step_delay)

        if delivered == len(moves):
            log.debug("Poruszono myszą (%d kroków)", delivered)
        else:
            log.warning("Slave odebrał %d/%d kroków (odłączony albo śpi?)",
                        delivered, len(moves))
