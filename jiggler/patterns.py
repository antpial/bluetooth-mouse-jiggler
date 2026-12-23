"""Wzorce ruchu: co dokładnie "zrobi ręka" podczas jednego poruszenia.

Każdy wzorzec to funkcja (rng, size) -> lista ruchów względnych (Move),
gdzie size to "wielkość ruchu" z ustawień w pikselach.
Zasada: suma wszystkich ruchów = (0, 0), więc kursor wraca dokładnie
tam, skąd wyruszył, i nie "ucieka" po ekranie z upływem godzin.

Uwaga na przyspieszenie wskaźnika: slave mnoży szybkie ruchy mocniej niż
wolne. Ruch "tam" i ruch "z powrotem" muszą więc mieć tę samą prędkość
(te same kroki), inaczej kursor nie wróci na miejsce mimo sumy (0, 0).
"""

import random
from dataclasses import dataclass
from typing import Callable

STEP_PX = 4  # długość jednego kroku; prędkość reguluje przerwa między krokami


@dataclass(frozen=True)
class Move:
    dx: int
    dy: int


Pattern = Callable[[random.Random, int], list[Move]]


def square(rng: random.Random, size: int) -> list[Move]:
    """Kwadrat size x size px: prawo, dół, lewo, góra, krokami po STEP_PX."""
    per_side = max(1, round(size / STEP_PX))
    sides = [(STEP_PX, 0), (0, STEP_PX), (-STEP_PX, 0), (0, -STEP_PX)]
    return [Move(dx, dy) for dx, dy in sides for _ in range(per_side)]


def nudge(rng: random.Random, size: int) -> list[Move]:
    """1 piksel w bok i z powrotem: praktycznie niewidoczne (ignoruje size)."""
    direction = rng.choice((-1, 1))
    return [Move(direction, 0), Move(-direction, 0)]


def wander(rng: random.Random, size: int) -> list[Move]:
    """Losowe drgania w obrębie ~size px, a potem te same kroki wstecz."""
    max_step = max(1, size // 8)
    outbound = [
        Move(rng.randint(-max_step, max_step), rng.randint(-max_step, max_step))
        for _ in range(6)
    ]
    inbound = [Move(-m.dx, -m.dy) for m in reversed(outbound)]
    return outbound + inbound


PATTERNS: dict[str, Pattern] = {
    "square": square,
    "nudge": nudge,
    "wander": wander,
}
