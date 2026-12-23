"""Jamnik na trawce w stopce okna. Niespodzianka: kliknij go.

Na co dzień leniwie merda ogonem. Po kliknięciu podskakuje dwa razy, merda
szybko, a nad nim wyskakuje serduszko z napisem "ADA", które unosi się
i powoli rozpływa w tle.

Cała animacja to jedna pętla `after()` co ANIMATION_MS: każda klatka jest
rysowana od zera na podstawie czasu od kliknięcia, więc nie ma stanu, który
mógłby się "rozjechać", a ponowne kliknięcie po prostu zaczyna od nowa.
"""

import math
import time
import tkinter as tk

from ..patterns import heart_points
from . import theme
from .widgets import mix, rounded_rect

ANIMATION_MS = 40
HOP_S, HOP_HEIGHT = 0.7, 10         # dwa podskoki w 0,7 s, do 10 px w górę
HEART_POP_S, HEART_LIFE_S = 0.3, 2.6  # serduszko rośnie 0,3 s, znika po 2,6 s
HEART_SIZE, HEART_RISE = 48, 14

FUR = "#a0673d"        # rudy jamnik
FUR_DARK = "#7b4a2a"   # ucho
NOSE = "#3a2a20"
ROSEHIP = "#c65f56"    # serduszko w kolorze dzikiej róży
GROUND_Y = 104


class Dachshund(tk.Canvas):
    WIDTH, HEIGHT = 190, 112
    DOG_X = 92  # lewa krawędź psa (ogon)

    def __init__(self, parent, fonts: theme.Fonts):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0,
                         width=self.WIDTH, height=self.HEIGHT, cursor="hand2")
        self._fonts = fonts
        self._clicked_at: float | None = None
        self._heart = self._heart_outline()
        # Wiązanie do znacznika "dog" działa też dla elementów rysowanych od nowa w każdej klatce.
        self.tag_bind("dog", "<Button-1>", lambda e: self._click())
        self._animate()

    def _click(self) -> None:
        self._clicked_at = time.monotonic()

    # --- pętla animacji ---------------------------------------------------

    def _animate(self) -> None:
        if not self.winfo_exists():  # okno przebudowane (np. zmiana języka): koniec pętli
            return
        now = time.monotonic()
        since = None if self._clicked_at is None else now - self._clicked_at
        if since is not None and since > HEART_LIFE_S:
            self._clicked_at = since = None

        if since is not None and since < HOP_S:
            hop = abs(math.sin(math.pi * 2 * since / HOP_S)) * HOP_HEIGHT
            tail = 35 + 30 * math.sin(now * 30)   # radosne merdanie
        else:
            hop = 0
            tail = 35 + 10 * math.sin(now * 3)    # leniwe merdanie

        self.delete("all")
        self._draw_ground()
        self._draw_dog(self.DOG_X, GROUND_Y - hop, tail)
        if since is not None:
            self._draw_heart(since)
        self.after(ANIMATION_MS, self._animate)

    # --- rysowanie --------------------------------------------------------

    def _draw_ground(self) -> None:
        self.create_line(8, GROUND_Y, self.WIDTH - 6, GROUND_Y, fill=theme.SAND,
                         width=2, capstyle="round")
        for x, color in ((24, theme.LEAF_LIGHT), (70, theme.LEAF_OLIVE),
                         (112, theme.LEAF_LIGHT), (176, theme.LEAF_OLIVE)):
            for dx, top in ((-3, 7), (0, 10), (3, 6)):   # kępka trawy: trzy źdźbła
                self.create_line(x, GROUND_Y, x + dx * 1.6, GROUND_Y - top,
                                 fill=color, width=2, capstyle="round")

    def _draw_dog(self, x: float, ground: float, tail_deg: float) -> None:
        """Jamnik patrzący w prawo; (x, ground) to ogon i poziom łap."""
        def p(dx, dy):  # punkt względem psa
            return x + dx, ground + dy

        # ogon: od zadu w górę i do tyłu, kąt zmienia się w czasie
        a = math.radians(tail_deg)
        self.create_line(*p(12, -22), *p(12 - 14 * math.cos(a), -22 - 14 * math.sin(a)),
                         fill=FUR, width=4, capstyle="round", tags="dog")
        # krótkie łapki (jamnik!)
        for leg_x in (16, 22, 52, 58):
            self.create_line(*p(leg_x, -10), *p(leg_x, -2), fill=FUR, width=5,
                             capstyle="round", tags="dog")
        # długi, nisko zawieszony tułów
        rounded_rect(self, *p(9, -28), *p(66, -9), 9, fill=FUR, outline="", tags="dog")
        # głowa z pyszczkiem i noskiem
        self.create_oval(*p(56, -44), *p(78, -26), fill=FUR, outline="", tags="dog")
        rounded_rect(self, *p(68, -38), *p(90, -27), 5, fill=FUR, outline="", tags="dog")
        self.create_oval(*p(86, -37), *p(92, -32), fill=NOSE, outline="", tags="dog")
        self.create_oval(*p(70, -40), *p(73, -37), fill=NOSE, outline="", tags="dog")
        # długie, opadające ucho
        self.create_polygon(*p(60, -42), *p(67, -41), *p(66, -26), *p(61, -24), *p(58, -32),
                            smooth=True, fill=FUR_DARK, outline="", tags="dog")
        # obroża w kolorze mchu
        self.create_line(*p(57, -32), *p(62, -20), fill=theme.MOSS, width=3,
                         capstyle="round", tags="dog")

    def _draw_heart(self, since: float) -> None:
        grow = min(1.0, since / HEART_POP_S)
        scale = 0.4 + 0.6 * (1 - (1 - grow) ** 3)            # szybki "pop" z wyhamowaniem
        fade = max(0.0, (since - 1.4) / (HEART_LIFE_S - 1.4))  # znika w drugiej połowie
        cx = self.DOG_X + 50
        cy = 34 - HEART_RISE * since / HEART_LIFE_S
        coords = [c for hx, hy in self._heart for c in (cx + hx * scale, cy + hy * scale)]
        self.create_polygon(coords, smooth=True, outline="",
                            fill=mix(ROSEHIP, self["bg"], fade))
        self.create_text(cx, cy - 2, text="ADA", font=self._fonts.label,
                         fill=mix("#ffffff", self["bg"], fade))

    @staticmethod
    def _heart_outline() -> list[tuple[float, float]]:
        """Kontur serca z patterns.py, wyśrodkowany i przeskalowany do HEART_SIZE."""
        points = heart_points()
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        extent = max(max(xs) - min(xs), max(ys) - min(ys))
        ox, oy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        return [((x - ox) / extent * HEART_SIZE, (y - oy) / extent * HEART_SIZE) for x, y in points]
