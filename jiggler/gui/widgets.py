"""Własne widżety rysowane na tk.Canvas.

Standardowe widżety Tk są prostokątne i "biurowe". Tu wszystko jest
zaokrąglone i miękkie: karty jak kamienie, suwak jak łodyga z nasionkiem,
status jak oddychający kamyk, a w nagłówku gałązka z liśćmi.

Każdy widżet sam przerysowuje się przy zmianie rozmiaru (<Configure>).
"""

import math
import tkinter as tk
from tkinter import ttk
from typing import Callable

from . import theme


def mix(color_a: str, color_b: str, t: float) -> str:
    """Kolor pośredni: t=0 -> a, t=1 -> b."""
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw) -> int:
    """Prostokąt o zaokrąglonych rogach: wielokąt wygładzony przez Tk (smooth=True)."""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)


def leaf(canvas: tk.Canvas, x, y, length, width, angle_deg, color) -> None:
    """Liść od nasady (x, y) w kierunku angle_deg, z jaśniejszym nerwem."""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), -math.sin(a)      # wzdłuż liścia
    px, py = -uy, ux                        # w poprzek
    def at(along, across):
        return x + ux * along + px * across, y + uy * along + py * across
    outline = [*at(0, 0), *at(length * 0.45, width / 2), *at(length, 0),
               *at(length * 0.45, -width / 2)]
    canvas.create_polygon(outline, smooth=True, fill=color, outline="")
    canvas.create_line(*at(length * 0.08, 0), *at(length * 0.85, 0),
                       fill=mix(color, theme.PAPER, 0.35), width=1)


class ScrollArea(tk.Frame):
    """Przewijany obszar: treść wkładaj do `area.body`.

    Pasek przewijania leży nad prawym marginesem (place), więc pojawianie się
    i znikanie go nie zmienia szerokości treści, a układ nie "skacze".
    Kółko myszy przewija stronę, chyba że kursor jest nad polem tekstowym
    z własnym przewijaniem (log).
    """

    def __init__(self, parent):
        super().__init__(parent, bg=parent["bg"])
        self._canvas = tk.Canvas(self, bg=parent["bg"], highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)
        self._bar = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview,
                                  style=theme.SCROLLBAR_STYLE)
        self.body = tk.Frame(self._canvas, bg=parent["bg"])
        self._window = self._canvas.create_window(0, 0, anchor="nw", window=self.body)
        self._canvas.configure(yscrollcommand=self._on_scroll)
        self.body.bind("<Configure>", lambda e: self._canvas.configure(
            scrollregion=(0, 0, e.width, e.height)))
        self._canvas.bind("<Configure>", lambda e: self._canvas.itemconfig(
            self._window, width=e.width))
        for sequence, step in (("<Button-4>", -1), ("<Button-5>", 1)):  # kółko w X11
            self.bind_all(sequence, lambda e, s=step: self._wheel(e, s), add="+")
        self.bind_all("<MouseWheel>", lambda e: self._wheel(e, -1 if e.delta > 0 else 1), add="+")

    def content_height(self) -> int:
        return self.body.winfo_reqheight()

    def scroll_to(self, fraction: float) -> None:
        self._canvas.yview_moveto(fraction)

    def _on_scroll(self, first: str, last: str) -> None:
        self._bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self._bar.place_forget()  # wszystko się mieści: pasek niepotrzebny
        else:
            self._bar.place(relx=1, rely=0, relheight=1, anchor="ne", x=-4)

    def _wheel(self, event, step: int) -> None:
        if isinstance(event.widget, tk.Text) or not str(event.widget).startswith(str(self)):
            return
        self._canvas.yview_scroll(step * 3, "units")


class RoundedCard(tk.Canvas):
    """Karta z zaokrąglonymi rogami. Treść wkładaj do `card.body` (zwykły Frame)."""

    def __init__(self, parent, pad: int = 16, radius: int = 18):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=40)
        self._pad, self._radius = pad, radius
        self.body = tk.Frame(self, bg=theme.PAPER)
        self._window = self.create_window(pad, pad, anchor="nw", window=self.body)
        self.bind("<Configure>", self._redraw)
        self.body.bind("<Configure>", self._fit_height)

    def _redraw(self, event=None) -> None:
        self.delete("card")
        w, h = self.winfo_width(), self.winfo_height()
        rounded_rect(self, 1, 1, w - 1, h - 1, self._radius,
                     fill=theme.PAPER, outline=theme.SAND, tags="card")
        self.tag_lower("card")
        self.itemconfig(self._window, width=max(1, w - 2 * self._pad))

    def _fit_height(self, event=None) -> None:
        self.config(height=self.body.winfo_reqheight() + 2 * self._pad)


class RoundedButton(tk.Canvas):
    """Miękki, zaokrąglony przycisk z podświetleniem po najechaniu."""

    def __init__(self, parent, text: str, command: Callable[[], None], font,
                 fill: str = theme.MOSS, hover: str = theme.MOSS_DARK,
                 fg: str = "white", height: int = 46, width: int | None = None):
        width = width or font.measure(text) + 56
        super().__init__(parent, bg=parent["bg"], highlightthickness=0,
                         height=height, width=width, cursor="hand2")
        self._text, self._command, self._font = text, command, font
        self._fill, self._hover, self._fg = fill, hover, fg
        self._enabled, self._inside = True, False
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", lambda e: self._set_inside(True))
        self.bind("<Leave>", lambda e: self._set_inside(False))
        self.bind("<ButtonRelease-1>", self._click)

    def configure_look(self, text: str | None = None, fill: str | None = None,
                       hover: str | None = None, fg: str | None = None) -> None:
        self._text = text if text is not None else self._text
        self._fill = fill or self._fill
        self._hover = hover or self._hover
        self._fg = fg or self._fg
        self._redraw()

    def set_enabled(self, enabled: bool) -> None:
        if enabled != self._enabled:
            self._enabled = enabled
            self.config(cursor="hand2" if enabled else "arrow")
            self._redraw()

    def _set_inside(self, inside: bool) -> None:
        self._inside = inside
        self._redraw()

    def _click(self, event) -> None:
        if self._enabled and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._command()

    def _redraw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if self._enabled:
            fill, fg = (self._hover if self._inside else self._fill), self._fg
        else:
            fill, fg = theme.SAND, theme.MUTED
        rounded_rect(self, 1, 1, w - 1, h - 1, h / 2, fill=fill, outline="")
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)


class LeafSlider(tk.Canvas):
    """Suwak: łodyga, która "rośnie" do wybranej wartości, z nasionkiem jako uchwytem.

    `log=True`: skala logarytmiczna, czyli więcej miejsca na małe wartości
    (przerwa 5–60 s zajmuje tyle samo co 1–10 min).
    `rounder`: zaokrąglanie wartości do wygodnych liczb.
    """

    PAD, KNOB = 14, 9

    def __init__(self, parent, low: float, high: float, value: float,
                 on_change: Callable[[float], None], log: bool = False,
                 rounder: Callable[[float], float] = round):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=30, cursor="hand2")
        self._low, self._high, self._log = low, high, log
        self._rounder, self._on_change = rounder, on_change
        self._value = value
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)

    @property
    def value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = value
        self._redraw()

    # pozycja t w [0, 1] <-> wartość
    def _to_t(self, value: float) -> float:
        if self._log:
            return math.log(value / self._low) / math.log(self._high / self._low)
        return (value - self._low) / (self._high - self._low)

    def _from_t(self, t: float) -> float:
        t = min(1.0, max(0.0, t))
        if self._log:
            return self._low * (self._high / self._low) ** t
        return self._low + t * (self._high - self._low)

    def _drag(self, event) -> None:
        width = self.winfo_width() - 2 * self.PAD
        value = self._rounder(self._from_t((event.x - self.PAD) / max(1, width)))
        value = min(self._high, max(self._low, value))
        if value != self._value:
            self._value = value
            self._redraw()
            self._on_change(value)

    def _redraw(self) -> None:
        self.delete("all")
        w, mid = self.winfo_width(), self.winfo_height() / 2
        x0, x1 = self.PAD, w - self.PAD
        x = x0 + (x1 - x0) * self._to_t(self._value)
        self.create_line(x0, mid, x1, mid, fill=theme.SAND, width=6, capstyle="round")
        self.create_line(x0, mid, x, mid, fill=theme.MOSS, width=6, capstyle="round")
        r = self.KNOB
        self.create_oval(x - r, mid - r, x + r, mid + r,
                         fill=theme.PAPER, outline=theme.MOSS, width=3)


class ShapePicker(tk.Frame):
    """Siatka kafelków z miniaturami kształtów. Wybrany kafelek "zarasta mchem".

    `options`: lista (klucz, podpis, punkty ścieżki). Miniatura to ta sama
    ścieżka, którą przejdzie kursor, przeskalowana do kafelka.
    """

    TILE_W, TILE_H, ICON = 92, 64, 30

    def __init__(self, parent, options: list[tuple[str, str, list[tuple[float, float]]]],
                 value: str, on_change: Callable[[str], None], font, columns: int = 4):
        super().__init__(parent, bg=parent["bg"])
        self._value, self._on_change, self._font = value, on_change, font
        self._tiles: dict[str, tk.Canvas] = {}
        self._choices = {key: (label, points) for key, label, points in options}
        for index, (key, _, _) in enumerate(options):
            tile = tk.Canvas(self, width=self.TILE_W, height=self.TILE_H, bg=parent["bg"],
                             highlightthickness=0, cursor="hand2")
            tile.grid(row=index // columns, column=index % columns, padx=3, pady=3)
            tile.bind("<Button-1>", lambda e, k=key: self._select(k))
            self._tiles[key] = tile
            self._draw(key)
        for column in range(columns):
            self.columnconfigure(column, weight=1)

    def set(self, value: str) -> None:
        old, self._value = self._value, value
        self._draw(old)
        self._draw(value)

    def _select(self, key: str) -> None:
        if key != self._value:
            self.set(key)
            self._on_change(key)

    def _draw(self, key: str) -> None:
        tile, (label, points) = self._tiles[key], self._choices[key]
        selected = key == self._value
        tile.delete("all")
        rounded_rect(tile, 1, 1, self.TILE_W - 1, self.TILE_H - 1, 14,
                     fill=mix(theme.SAGE, theme.PAPER, 0.45) if selected else theme.LINEN,
                     outline=theme.MOSS if selected else theme.SAND, width=2 if selected else 1)
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        extent = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
        cx, cy = self.TILE_W / 2, 24
        ox, oy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        coords = [c for x, y in points for c in (cx + (x - ox) / extent * self.ICON,
                                                  cy + (y - oy) / extent * self.ICON)]
        tile.create_line(*coords, fill=theme.MOSS if selected else theme.BARK, width=2,
                         smooth=True, capstyle="round", joinstyle="round")
        tile.create_text(cx, self.TILE_H - 12, text=label, font=self._font,
                         fill=theme.INK if selected else theme.MUTED)


class Pebble(tk.Canvas):
    """Kamyk statusu. Gdy coś się dzieje (połączony, parowanie), spokojnie "oddycha"."""

    SIZE = 58

    def __init__(self, parent):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0,
                         width=self.SIZE, height=self.SIZE)
        self._color, self._breathing, self._phase = theme.TONES["off"], False, 0.0
        self._animate()

    def set_tone(self, color: str, breathing: bool) -> None:
        self._color, self._breathing = color, breathing

    def _animate(self) -> None:
        if not self.winfo_exists():  # okno przebudowane (np. zmiana języka): koniec pętli
            return
        self._phase = (self._phase + 0.08) % (2 * math.pi) if self._breathing else 0.0
        c = self.SIZE / 2
        halo = 22 + (4 * (1 + math.sin(self._phase)) / 2 if self._breathing else 0)
        self.delete("all")
        self.create_oval(c - halo, c - halo, c + halo, c + halo,
                         fill=mix(self._color, theme.PAPER, 0.72), outline="")
        self.create_oval(c - 13, c - 12, c + 13, c + 13, fill=self._color, outline="")
        self.create_oval(c - 7, c - 8, c - 1, c - 3,   # odblask światła
                         fill=mix(self._color, "#ffffff", 0.45), outline="")
        self.after(60, self._animate)


class LeafHeader(tk.Canvas):
    """Nagłówek: tytuł i podtytuł, a po prawej gałązka z liśćmi.

    `corner`: opcjonalny widżet (dziecko nagłówka) stawiany na lewo od gałązki.
    """

    def __init__(self, parent, title: str, subtitle: str, fonts: theme.Fonts):
        super().__init__(parent, bg=parent["bg"], highlightthickness=0, height=96)
        self._title, self._subtitle, self._fonts = title, subtitle, fonts
        self.corner: tk.Widget | None = None
        self.bind("<Configure>", lambda e: self._redraw())

    def _redraw(self) -> None:
        self.delete("all")
        w = self.winfo_width()
        if self.corner is not None:
            self.create_window(w - 150, 50, anchor="e", window=self.corner)
        self.create_text(24, 40, text=self._title, anchor="w",
                         fill=theme.INK, font=self._fonts.title)
        self.create_text(24, 70, text=self._subtitle, anchor="w",
                         fill=theme.MUTED, font=self._fonts.body)

        # gałązka w prawym górnym rogu: wygładzona łamana, liście na przemian
        stem = [(w - 130, 50), (w - 100, 40), (w - 64, 24), (w - 26, 12)]
        self.create_line(*[c for p in stem for c in p], smooth=True,
                         fill=theme.BARK, width=3, capstyle="round")
        leaves = [((w - 112, 44), 130, theme.LEAF_LIGHT), ((w - 96, 38), 290, theme.MOSS),
                  ((w - 76, 29), 105, theme.LEAF_OLIVE), ((w - 58, 22), 275, theme.LEAF_LIGHT),
                  ((w - 40, 16), 85, theme.MOSS), ((w - 26, 12), 25, theme.LEAF_OLIVE)]
        for (x, y), angle, color in leaves:
            leaf(self, x, y, 26, 13, angle, color)


class LanguageSwitch(tk.Canvas):
    """Dwa kamyki obok siebie: wybrany język "zarasta mchem", drugi jest szałwiowy."""

    PAD_X, HEIGHT, GAP = 12, 28, 4

    def __init__(self, parent, languages: dict[str, str], current: str,
                 on_change: Callable[[str], None], font):
        self._codes = list(languages)
        self._current, self._on_change, self._font = current, on_change, font
        self._width = max(font.measure(code.upper()) for code in self._codes) + 2 * self.PAD_X
        total = len(self._codes) * (self._width + self.GAP) - self.GAP
        super().__init__(parent, bg=parent["bg"], highlightthickness=0,
                         width=total, height=self.HEIGHT, cursor="hand2")
        self.bind("<ButtonRelease-1>", self._click)
        self._redraw()

    def _click(self, event) -> None:
        index = int(event.x // (self._width + self.GAP))
        if 0 <= index < len(self._codes) and self._codes[index] != self._current:
            self._current = self._codes[index]
            self._redraw()
            self._on_change(self._current)

    def _redraw(self) -> None:
        self.delete("all")
        for i, code in enumerate(self._codes):
            x0 = i * (self._width + self.GAP)
            selected = code == self._current
            rounded_rect(self, x0, 1, x0 + self._width, self.HEIGHT - 1, 12,
                         fill=theme.MOSS if selected else theme.SAGE, outline="")
            self.create_text(x0 + self._width / 2, self.HEIGHT / 2, text=code.upper(),
                             font=self._font, fill="white" if selected else theme.INK)
