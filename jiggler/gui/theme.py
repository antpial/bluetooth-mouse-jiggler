"""Wygląd: spokojna, leśna paleta i czcionki.

Kolory pochodzą z natury: tło jak len, karty jak papier czerpany, akcent
jak mech, tekst jak kora. Stany połączenia też mają "naturalne" kolory:
kamień (wyłączony), ochra (szuka), mech (działa), woda (parowanie), glina (błąd).
"""

import tkinter.font as tkfont

LINEN = "#f3eee4"       # tło okna
PAPER = "#fbf8f1"       # karty
SAND = "#e6dccb"        # tory suwaków, obramowania
SAGE = "#b7c4a4"        # delikatny akcent, zaznaczenia
SAGE_DARK = "#a3b48d"   # szałwia po najechaniu
MOSS = "#5e7d47"        # główny akcent
MOSS_DARK = "#4b6638"
BARK = "#7a5c45"        # drugi przycisk, tekst pomocniczy
BARK_DARK = "#644a37"
INK = "#3c3a31"         # tekst
MUTED = "#8b8576"       # podpisy
LEAF_LIGHT = "#94ad78"
LEAF_OLIVE = "#7f9460"

TONES = {
    "off": "#a8a194",        # kamień
    "waiting": "#d49d48",    # ochra
    "connected": "#6f9b4f",  # mech w słońcu
    "pairing": "#6c9fb5",    # woda
    "error": "#b85c42",      # glina
}

_PREFERRED_FAMILIES = ("Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans")


class Fonts:
    """Czcionki tworzymy po utworzeniu okna Tk (wcześniej Tk ich nie zna)."""

    def __init__(self, root):
        available = set(tkfont.families(root))
        family = next((f for f in _PREFERRED_FAMILIES if f in available), "TkDefaultFont")
        self.title = tkfont.Font(root, family=family, size=20, weight="bold")
        self.status = tkfont.Font(root, family=family, size=15, weight="bold")
        self.body = tkfont.Font(root, family=family, size=11)
        self.small = tkfont.Font(root, family=family, size=9)
        self.button = tkfont.Font(root, family=family, size=12, weight="bold")
        self.label = tkfont.Font(root, family=family, size=10, weight="bold")
        self.mono = tkfont.Font(root, family="DejaVu Sans Mono", size=8)
