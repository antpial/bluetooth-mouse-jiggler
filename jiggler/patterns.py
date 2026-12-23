"""Wzorce ruchu: co dokładnie "zrobi ręka" podczas jednego poruszenia.

Każdy wzorzec to funkcja (rng, size) -> lista ruchów względnych (Move),
gdzie size to "wielkość ruchu" z ustawień w pikselach.
Zasada: suma wszystkich ruchów = (0, 0), więc kursor wraca dokładnie
tam, skąd wyruszył, i nie "ucieka" po ekranie z upływem godzin.

Uwaga na przyspieszenie wskaźnika: slave mnoży szybsze ruchy mocniej niż
wolne, więc suma (0, 0) w raportach nie gwarantuje powrotu na ekranie.
Dlatego kształty (serce, gwiazda, ...) rysujemy wyłącznie krokami poziomymi
i pionowymi o identycznej długości STEP_PX: każdy krok jest "przyspieszony"
tak samo, więc zamknięta ścieżka na ekranie też się zamyka. Przy tej skali
schodki wyglądają jak gładka linia.
"""

import math
import random
from dataclasses import dataclass
from typing import Callable

from .i18n import tr

STEP_PX = 4  # długość jednego kroku; prędkość reguluje przerwa między krokami

Point = tuple[float, float]


@dataclass(frozen=True)
class Move:
    dx: int
    dy: int


Pattern = Callable[[random.Random, int], list[Move]]


# --- kształty jako łamane zamknięte (y rośnie w dół, jak na ekranie) --------

def _arc(cx: float, cy: float, r: float, start_deg: float, end_deg: float, n: int) -> list[Point]:
    """Punkty łuku od start_deg do end_deg (kąty matematyczne, przeciwnie do zegara)."""
    return [(cx + r * math.cos(math.radians(a)), cy - r * math.sin(math.radians(a)))
            for a in (start_deg + (end_deg - start_deg) * i / n for i in range(n + 1))]


def _circle_points() -> list[Point]:
    return _arc(0, 0, 1, 90, 450, 40)


def heart_points() -> list[Point]:
    """Klasyczna krzywa serca: x = 16 sin³t, y = 13 cos t - 5 cos 2t - 2 cos 3t - cos 4t."""
    points = []
    for i in range(49):
        t = 2 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        points.append((x, -y))
    return points


def _star_points() -> list[Point]:
    """Pięcioramienna gwiazda: na przemian wierzchołki zewnętrzne i wewnętrzne."""
    points = []
    for i in range(11):
        r = 1.0 if i % 2 == 0 else 0.42
        a = math.radians(90 + 36 * i)
        points.append((r * math.cos(a), -r * math.sin(a)))
    return points


def _infinity_points() -> list[Point]:
    """Ósemka na boku (lemniskata Bernoulliego)."""
    points = []
    for i in range(49):
        t = 2 * math.pi * i / 48
        d = 1 + math.sin(t) ** 2
        points.append((math.cos(t) / d, math.sin(t) * math.cos(t) / d))
    return points


def _penis_points() -> list[Point]:
    """Trzon z zaokrągloną główką i dwa jądra, jedną zamkniętą linią."""
    return [
        (0.58, 0.62), (0.58, 0.26),                 # prawa strona trzonu, w górę
        *_arc(0.50, 0.20, 0.12, -20, 200, 14),      # główka
        (0.42, 0.26), (0.42, 0.62),                 # lewa strona trzonu, w dół
        *_arc(0.36, 0.75, 0.15, 65, 340, 16),       # lewe jądro
        *_arc(0.64, 0.75, 0.15, 200, 475, 16),      # prawe jądro, z powrotem pod trzon
    ]


def _trace(points: list[Point], size: int) -> list[Move]:
    """Łamana -> kroki osiowe po STEP_PX, kształt dopasowany do size x size.

    Punkty zaokrąglamy do siatki co STEP_PX, a odcinki między nimi zamieniamy
    na schodki (krok w x albo w y, na przemian, w proporcji nachylenia).
    Ścieżka jest zamknięta na siatce, więc suma ruchów to dokładnie (0, 0).
    """
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    extent = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    cells = max(2, round(size / STEP_PX))
    grid = [(round((x - xs[0]) / extent * cells), round((y - ys[0]) / extent * cells))
            for x, y in points]
    grid.append(grid[0])

    moves: list[Move] = []
    for (x0, y0), (x1, y1) in zip(grid, grid[1:]):
        moves += _staircase(x1 - x0, y1 - y0)
    return moves


def _staircase(dx: int, dy: int) -> list[Move]:
    """Odcinek (dx, dy) w krokach siatki jako ciąg kroków poziomych/pionowych."""
    nx, ny = abs(dx), abs(dy)
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    moves, ix, iy = [], 0, 0
    while ix < nx or iy < ny:
        # krok w tę oś, która jest bardziej "spóźniona" względem prostej
        if iy >= ny or (ix < nx and (ix + 0.5) * ny < (iy + 0.5) * nx):
            moves.append(Move(sx * STEP_PX, 0))
            ix += 1
        else:
            moves.append(Move(0, sy * STEP_PX))
            iy += 1
    return moves


def _shape(points_factory: Callable[[], list[Point]]) -> Pattern:
    points = points_factory()
    return lambda rng, size: _trace(points, size)


# --- wzorce -----------------------------------------------------------------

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


# Kolejność = kolejność w okienku. Klucz trafia do pliku ustawień i do opcji -p.
PATTERNS: dict[str, Pattern] = {
    "square": square,
    "circle": _shape(_circle_points),
    "heart": _shape(heart_points),
    "star": _shape(_star_points),
    "infinity": _shape(_infinity_points),
    "penis": _shape(_penis_points),
    "nudge": nudge,
    "wander": wander,
}

# Nazwy w okienku i w logach: (angielska, polska), patrz i18n.py.
LABELS: dict[str, tuple[str, str]] = {
    "square": ("Square", "Kwadrat"),
    "circle": ("Circle", "Koło"),
    "heart": ("Heart", "Serce"),
    "star": ("Star", "Gwiazda"),
    "infinity": ("Figure eight", "Ósemka"),
    "penis": ("Willy", "Siusiak"),
    "nudge": ("Nudge", "Drgnięcie"),
    "wander": ("Wander", "Błądzenie"),
}

TRACED = ("circle", "heart", "star", "infinity", "penis")  # rysowane _trace(): tylko kroki osiowe


def label(name: str) -> str:
    """Nazwa kształtu w bieżącym języku."""
    return tr(*LABELS[name])


def preview(name: str, size: int = 400) -> list[Point]:
    """Kolejne pozycje kursora dla wzorca: do narysowania miniatury w okienku."""
    x = y = 0
    points = [(0.0, 0.0)]
    for move in PATTERNS[name](random.Random(7), size):
        x, y = x + move.dx, y + move.dy
        points.append((float(x), float(y)))
    return points
