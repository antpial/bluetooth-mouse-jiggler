"""Wzorce ruchu: co dokładnie "zrobi ręka" podczas jednego poruszenia.

Każdy wzorzec to funkcja zwracająca listę ruchów względnych (Move).
Zasada: suma wszystkich ruchów = (0, 0), więc kursor wraca dokładnie
tam, skąd wyruszył, i nie "ucieka" po ekranie z upływem godzin.

Uwaga na przyspieszenie wskaźnika: slave mnoży szybkie ruchy mocniej niż
wolne. Ruch "tam" i ruch "z powrotem" muszą więc mieć tę samą prędkość
(te same kroki), inaczej kursor nie wróci na miejsce mimo sumy (0, 0).
"""

import random
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Move:
    dx: int
    dy: int


Pattern = Callable[[random.Random], list[Move]]


def nudge(rng: random.Random) -> list[Move]:
    """1 piksel w bok i z powrotem: praktycznie niewidoczne."""
    direction = rng.choice((-1, 1))
    return [Move(direction, 0), Move(-direction, 0)]


def square(rng: random.Random, size: int = 40, step: int = 4) -> list[Move]:
    """Kwadrat size x size px: prawo, dół, lewo, góra.

    Każdy bok to size // step jednakowych kroków, więc ruch jest płynny,
    a przeciwległe boki mają identyczną prędkość (patrz uwaga wyżej).
    """
    per_side = size // step
    sides = [(step, 0), (0, step), (-step, 0), (0, -step)]
    return [Move(dx, dy) for dx, dy in sides for _ in range(per_side)]


def wander(rng: random.Random, steps: int = 6, max_step: int = 5) -> list[Move]:
    """Losowe drgania, a potem te same kroki wstecz (powrót do punktu startu)."""
    outbound = [
        Move(rng.randint(-max_step, max_step), rng.randint(-max_step, max_step))
        for _ in range(steps)
    ]
    inbound = [Move(-m.dx, -m.dy) for m in reversed(outbound)]
    return outbound + inbound


PATTERNS: dict[str, Pattern] = {
    "nudge": nudge,
    "square": square,
    "wander": wander,
}
