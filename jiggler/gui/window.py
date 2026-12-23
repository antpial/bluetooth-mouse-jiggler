"""Układ okna: dwie kolumny, pod nimi rozwijane szczegóły.

Lewa kolumna to "co i kiedy": status, Włącz/Wyłącz, parowanie i czas działania.
Prawa to "jak": kształt i rytm ruchu. Dzięki temu całe okno mieści się na
ekranie laptopa bez przewijania. Zasada "łatwiej": na wierzchu tylko to, czego
używa się codziennie; lista urządzeń i log są schowane pod "Szczegóły".

Język (EN/PL) przełącza się kamykami w nagłówku. Zmiana przebudowuje całe
okno od nowa (_rebuild), bo teksty są wpisane w widżety przy ich tworzeniu;
stan (log, rozwinięte szczegóły, status) przechowujemy poza widżetami.

Czas działania okienko tylko zapisuje (stop_at w ustawieniach), a pilnuje go
sama usługa: jiggler wyłączy się o czasie także przy zamkniętym okienku.
Ręczne "Wyłącz" kasuje limit, żeby nie wisiał nad następnym włączeniem.
"""

import queue
import threading
import time
import tkinter as tk
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

from .. import i18n, patterns, settings, state, timer
from ..bluetooth.sdp import DEVICE_NAME
from ..i18n import tr
from . import theme
from .dachshund import Dachshund
from .model import (Device, Status, StatusTracker, compact_log_line, format_interval,
                    is_running, round_interval)
from .system import INSTALLED_MARKER, UNIT_PAIR, UNIT_RUN, UNITS, LogFollower, PairedDevices, ServiceControl
from .widgets import (LanguageSwitch, LeafHeader, LeafSlider, Pebble, RoundedButton, RoundedCard,
                      ScrollArea, ShapePicker)

ICON = Path(__file__).with_name("icon.png")  # jamnik; ten sam plik trafia do menu aplikacji
POLL_MS = 1000
DEVICES_REFRESH_S = 5.0
SAVE_DELAY_MS = 400  # zapis ustawień chwilę po puszczeniu suwaka, nie przy każdym pikselu
LOG_KEEP = 400  # tyle linii logu pamiętamy, żeby odtworzyć je po zmianie języka
CLOSE_TIMEOUT_S = 15  # tyle najwyżej czekamy na zatrzymanie usług przy zamykaniu okna
SCREEN_MARGIN = 110  # miejsce na panele pulpitu i ramkę okna: okno nie wystaje poza ekran
COLUMN_GAP = 18
MIN_WIDTH = 900  # dwie kolumny po ~430 px

# (napis na przycisku: en, pl; czas w sekundach); None = bez limitu
TIME_PRESETS = [(("No limit", "Bez limitu"), None), (("30 min",) * 2, 1800), (("1 h",) * 2, 3600),
                (("2 h",) * 2, 7200), (("4 h",) * 2, 14400)]

# (pole Settings, etykieta: en, pl; skala logarytmiczna, zaokrąglanie, opis wartości)
SLIDERS = [
    ("interval", ("Frequency", "Częstotliwość"), True, round_interval, format_interval),
    ("variance", ("Pause randomness", "Losowość przerw"), False, round, lambda v: f"± {v:.0f}%"),
    ("size", ("Movement size", "Wielkość ruchu"), False, round, lambda v: f"{v:.0f} px"),
    ("speed", ("Speed", "Prędkość"), True, lambda v: round(v / 10) * 10, lambda v: f"{v:.0f} px/s"),
]


class JigglerWindow:
    def __init__(self, root: tk.Tk):
        self._root = root
        self._fonts = theme.Fonts(root)
        self._tracker = StatusTracker()
        self._lines: "queue.Queue[str]" = queue.Queue()
        self._device_updates: "queue.Queue[list[Device]]" = queue.Queue()
        self._devices: list[Device] = []
        self._shown_rows: list[str] = []
        self._busy = False
        self._running = False
        self._closing = False
        self._installed = INSTALLED_MARKER.exists()
        self._settings = settings.load()
        i18n.set_language(self._settings.language)
        self._states: dict[str, str] = {}
        self._log_lines: list[str] = []
        self._details_open = False
        self._limit_error: str | None = None
        self._save_job: str | None = None
        self._sliders: dict[str, tuple[LeafSlider, tk.Label]] = {}
        self._describe: dict[str, callable] = {}

        root.title("Jiggler")
        self._icon = tk.PhotoImage(file=ICON)  # trzymamy referencję, inaczej Tk zgubi obrazek
        root.iconphoto(True, self._icon)
        root.configure(bg=theme.LINEN)
        root.minsize(MIN_WIDTH, 320)
        theme.configure_styles(root)
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._close)

        self._follower = LogFollower(self._lines)
        if self._installed:
            self._follower.start()
        threading.Thread(target=self._watch_devices, name="devices", daemon=True).start()
        self._poll()

    # --- budowa -----------------------------------------------------------

    def _build(self) -> None:
        f = self._fonts
        self._header = LeafHeader(self._root, "Jiggler", tr(
            "A calm mouse movement on another computer", "Spokojny ruch myszy na drugim komputerze"), f)
        self._header.corner = LanguageSwitch(self._header, i18n.LANGUAGES, i18n.get_language(),
                                             self._switch_language, f.small)
        self._header.pack(fill="x")
        self._scroll = ScrollArea(self._root)
        self._scroll.pack(fill="both", expand=True)
        page = tk.Frame(self._scroll.body, bg=theme.LINEN, padx=20, pady=4)
        page.pack(fill="both", expand=True)
        page.columnconfigure((0, 1), weight=1, uniform="column")
        left = tk.Frame(page, bg=theme.LINEN)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, COLUMN_GAP // 2))
        right = tk.Frame(page, bg=theme.LINEN)
        right.grid(row=0, column=1, sticky="nsew", padx=(COLUMN_GAP // 2, 0))
        bottom = tk.Frame(page, bg=theme.LINEN)
        bottom.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 8))

        # lewa kolumna: status
        card = RoundedCard(left)
        card.pack(fill="x")
        self._pebble = Pebble(card.body)
        self._pebble.pack(side="left", padx=(0, 14))
        texts = tk.Frame(card.body, bg=theme.PAPER)
        texts.pack(side="left", fill="x", expand=True)
        self._status_title = tk.Label(texts, font=f.status, fg=theme.INK, bg=theme.PAPER, anchor="w")
        self._status_title.pack(fill="x")
        self._status_detail = tk.Label(texts, font=f.body, fg=theme.MUTED, bg=theme.PAPER,
                                       anchor="w", justify="left", wraplength=330)
        self._status_detail.pack(fill="x")

        # przyciski
        self._btn_main = RoundedButton(left, tr("Turn on", "Włącz"), self._toggle, f.button, height=50)
        self._btn_main.pack(fill="x", pady=(16, 8))
        self._btn_pair = RoundedButton(left, tr("Pair a new device", "Sparuj nowe urządzenie"), self._pair, f.body,
                                       fill=theme.SAGE, hover=theme.SAGE_DARK, fg=theme.INK, height=40)
        self._btn_pair.pack(fill="x")

        self._build_time_card(left)

        # lewa kolumna, na dole: jamnik; wyrównuje obie kolumny do jednej wysokości
        footer = tk.Frame(left, bg=theme.LINEN)
        footer.pack(side="bottom", fill="x")
        Dachshund(footer, f).pack(side="right")
        tk.Label(footer, text=tr("Closing the window turns the jiggler off\n(minimizing doesn't).",
                                 "Zamknięcie okna wyłącza jigglera\n(zminimalizowanie nie)."),
                 font=f.small, fg=theme.MUTED, bg=theme.LINEN,
                 justify="left").pack(side="left", anchor="s", pady=(0, 6))

        # prawa kolumna: ustawienia ruchu
        card = RoundedCard(right)
        card.pack(fill="x")
        head = tk.Frame(card.body, bg=theme.PAPER)
        head.pack(fill="x", pady=(0, 6))
        tk.Label(head, text=tr("Movement rhythm", "Rytm ruchu"), font=f.status, fg=theme.INK, bg=theme.PAPER).pack(side="left")
        reset = tk.Label(head, text=tr("restore defaults", "przywróć domyślne"), font=f.small, fg=theme.BARK,
                         bg=theme.PAPER, cursor="hand2")
        reset.pack(side="right")
        reset.bind("<Button-1>", lambda e: self._reset_settings())
        tk.Label(card.body, text=tr("Shape", "Kształt"), font=f.label, fg=theme.INK, bg=theme.PAPER,
                 anchor="w").pack(fill="x", pady=(6, 2))
        options = [(key, patterns.label(key), patterns.preview(key)) for key in patterns.PATTERNS]
        self._shape_picker = ShapePicker(card.body, options, self._settings.pattern,
                                         self._shape_changed, f.small)
        self._shape_picker.pack(fill="x", pady=(0, 4))
        for name, label, log, rounder, describe in SLIDERS:
            self._add_slider(card.body, name, label, log, rounder, describe)
        self._save_note = tk.Label(card.body, text=self._changes_note(), font=f.small,
                                   fg=theme.MUTED, bg=theme.PAPER, anchor="w")
        self._save_note.pack(fill="x", pady=(4, 0))

        # pod kolumnami: szczegóły (schowane)
        self._details_toggle = tk.Label(bottom, font=f.small, fg=theme.BARK, bg=theme.LINEN,
                                        cursor="hand2", anchor="w")
        self._details_toggle.pack(fill="x")
        self._details_toggle.bind("<Button-1>", lambda e: self._toggle_details())
        self._details = RoundedCard(bottom)
        self._build_details(self._details.body)
        self._toggle_details(initial=True)

    def _build_time_card(self, page: tk.Frame) -> None:
        f = self._fonts
        card = RoundedCard(page)
        card.pack(fill="x", pady=(16, 0))
        tk.Label(card.body, text=tr("Run time", "Czas działania"), font=f.status, fg=theme.INK, bg=theme.PAPER,
                 anchor="w").pack(fill="x", pady=(0, 8))
        chips = tk.Frame(card.body, bg=theme.PAPER)
        chips.pack(fill="x")
        for texts, seconds in TIME_PRESETS:
            text = tr(*texts)
            RoundedButton(chips, text, lambda s=seconds: self._set_limit_for(s), f.small,
                          fill=theme.SAGE, hover=theme.SAGE_DARK, fg=theme.INK, height=32,
                          width=f.small.measure(text) + 26).pack(side="left", padx=(0, 6))

        row = tk.Frame(card.body, bg=theme.PAPER)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text=tr("Until", "Do godziny"), font=f.label, fg=theme.INK, bg=theme.PAPER).pack(side="left")
        self._until_entry = tk.Entry(row, width=6, font=f.body, bg=theme.LINEN, fg=theme.INK,
                                     relief="flat", highlightthickness=1, highlightcolor=theme.MOSS,
                                     highlightbackground=theme.SAND, insertbackground=theme.INK,
                                     justify="center")
        self._until_entry.pack(side="left", padx=10, ipady=4)
        self._until_entry.insert(0, "17:00")
        self._until_entry.bind("<Return>", lambda e: self._set_limit_until())
        RoundedButton(row, tr("Set", "Ustaw"), self._set_limit_until, f.small, height=32).pack(side="left")

        self._limit_note = tk.Label(card.body, font=f.small, fg=theme.MUTED, bg=theme.PAPER,
                                    anchor="w", justify="left")
        self._limit_note.pack(fill="x", pady=(8, 0))

    def _add_slider(self, parent, name, label, log, rounder, describe) -> None:
        row = tk.Frame(parent, bg=theme.PAPER)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text=tr(*label), font=self._fonts.label, fg=theme.INK, bg=theme.PAPER).pack(side="left")
        value_label = tk.Label(row, font=self._fonts.body, fg=theme.BARK, bg=theme.PAPER)
        value_label.pack(side="right")
        low, high = settings.LIMITS[name]

        def changed(value: float) -> None:
            self._settings = replace(self._settings, **{name: value}).clamped()
            value_label.config(text=describe(value))
            self._schedule_save()

        slider = LeafSlider(parent, low, high, getattr(self._settings, name), changed,
                            log=log, rounder=rounder)
        slider.pack(fill="x")
        value_label.config(text=describe(slider.value))
        self._sliders[name] = (slider, value_label)
        self._describe[name] = describe

    def _shape_changed(self, key: str) -> None:
        self._settings = replace(self._settings, pattern=key)
        self._schedule_save()

    def _build_details(self, body: tk.Frame) -> None:
        f = self._fonts
        body.columnconfigure((0, 1), weight=1, uniform="column")
        devices = tk.Frame(body, bg=theme.PAPER)
        devices.grid(row=0, column=0, sticky="nsew", padx=(0, COLUMN_GAP))
        logs = tk.Frame(body, bg=theme.PAPER)
        logs.grid(row=0, column=1, sticky="nsew")
        body = devices
        tk.Label(body, text=tr("Paired devices", "Sparowane urządzenia"), font=f.label, fg=theme.INK,
                 bg=theme.PAPER, anchor="w").pack(fill="x")
        self._device_list = tk.Listbox(
            body, height=3, font=f.body, bg=theme.LINEN, fg=theme.INK, relief="flat",
            highlightthickness=0, selectbackground=theme.SAGE, selectforeground=theme.INK,
            activestyle="none", borderwidth=6)
        self._device_list.pack(fill="x", pady=(4, 8))
        self._device_list.bind("<<ListboxSelect>>", lambda e: self._refresh_forget())
        row = tk.Frame(body, bg=theme.PAPER)
        row.pack(fill="x")
        self._btn_forget = RoundedButton(row, tr("Forget selected", "Zapomnij wybrane"), self._forget_selected, f.small,
                                         fill=theme.BARK, hover=theme.BARK_DARK, height=32)
        self._btn_forget.pack(side="right", anchor="n", padx=(10, 0))
        tk.Label(row, text=tr("To pair the same device again, forget it here "
                              "and on the other computer.",
                              "Żeby ponownie sparować to samo urządzenie, zapomnij je tutaj "
                              "i na drugim komputerze."), font=f.small, fg=theme.MUTED,
                 bg=theme.PAPER, anchor="w", justify="left", wraplength=225).pack(side="left", fill="x")

        tk.Label(logs, text="Log", font=f.label, fg=theme.INK, bg=theme.PAPER,
                 anchor="w").pack(fill="x")
        self._log = tk.Text(logs, height=8, font=f.mono, bg=theme.LINEN, fg=theme.BARK,
                            relief="flat", highlightthickness=0, borderwidth=6,
                            wrap="word", state="disabled")
        self._log.pack(fill="both", expand=True)

    def _toggle_details(self, initial: bool = False) -> None:
        if not initial:
            self._details_open = not self._details_open
        if self._details_open:
            self._details.pack(fill="x", pady=(6, 0), after=self._details_toggle)
            self._details_toggle.config(text=tr("▾  Hide details", "▾  Ukryj szczegóły"))
        else:
            self._details.pack_forget()
            self._details_toggle.config(text=tr("▸  Details: devices and log", "▸  Szczegóły: urządzenia i log"))
        # Wysokość dopasowujemy, gdy Tk przeliczy już nowy układ.
        self._root.after_idle(lambda: self._fit_to_screen(scroll_to_end=self._details_open))

    def _fit_to_screen(self, scroll_to_end: bool) -> None:
        """Okno tak wysokie jak treść, ale nigdy wyższe niż ekran; resztę się przewija."""
        self._root.update_idletasks()
        wanted = self._header.winfo_reqheight() + self._scroll.content_height()
        limit = self._root.winfo_screenheight() - SCREEN_MARGIN
        width = max(self._root.winfo_width(), self._root.winfo_reqwidth(), MIN_WIDTH)
        self._root.geometry(f"{width}x{min(wanted, limit)}")
        self._scroll.scroll_to(1.0 if scroll_to_end else 0.0)

    # --- odświeżanie ------------------------------------------------------

    def _poll(self) -> None:
        while not self._lines.empty():
            line = self._lines.get_nowait()
            self._tracker.feed(line)
            self._append_log(line)
        while not self._device_updates.empty():
            self._devices = self._device_updates.get_nowait()

        states = self._states = ServiceControl.states() if self._installed else {}
        self._running = any(is_running(s) for s in states.values())
        self._show_status(states)
        self._show_limit()
        self._show_devices()
        self._root.after(POLL_MS, self._poll)

    def _show_status(self, states: dict[str, str]) -> None:
        if self._closing:
            status = Status(tr("Falling asleep", "Zasypia"),
                            tr("Turning the jiggler off and closing the window…",
                               "Wyłączam jigglera i zamykam okno…"), "off")
        elif self._installed:
            status = self._tracker.status(states)
        else:
            status = Status(tr("Not installed", "Nie zainstalowano"),
                            tr("In a terminal, run:  sudo ./install.sh",
                               "W terminalu uruchom:  sudo ./install.sh"), "error")
        self._status_title.config(text=status.title)
        self._status_detail.config(text=status.detail)
        self._pebble.set_tone(theme.TONES[status.tone], breathing=status.tone in ("connected", "pairing"))

        ready = self._installed and not self._busy and not self._closing
        if self._busy or self._closing:
            self._btn_main.configure_look(text=tr("One moment…", "Chwila…"))
        elif self._running:
            self._btn_main.configure_look(text=tr("Turn off", "Wyłącz"), fill=theme.BARK,
                                          hover=theme.BARK_DARK)
        else:
            self._btn_main.configure_look(text=tr("Turn on", "Włącz"), fill=theme.MOSS,
                                          hover=theme.MOSS_DARK)
        self._btn_main.set_enabled(ready)
        self._btn_pair.set_enabled(ready and not is_running(states.get(UNIT_PAIR, "")))

    def _active_limit(self) -> float | None:
        stop_at = self._settings.stop_at
        return stop_at if stop_at and stop_at > time.time() else None

    def _show_limit(self) -> None:
        if self._limit_error:
            self._limit_note.config(text=self._limit_error, fg=theme.TONES["error"])
            return
        stop_at = self._active_limit()
        if stop_at is None:
            text = tr("No limit: runs until you turn it off.",
                      "Bez limitu: działa, dopóki go nie wyłączysz.")
            color = theme.MUTED
        else:
            when = timer.format_stop_at(stop_at, time.time())
            if self._running:
                text = tr(f"Will stop {when}.", f"Wyłączy się {when}.")
            else:
                text = tr(f"Once on, it will stop {when}.", f"Po włączeniu wyłączy się {when}.")
            color = theme.MOSS
        self._limit_note.config(text=text, fg=color)

    def _watch_devices(self) -> None:
        """Wątek: co kilka sekund odświeża listę sparowanych (bluetoothctl bywa wolny)."""
        while True:
            devices = PairedDevices.list()
            if devices is not None:
                self._device_updates.put(devices)
            threading.Event().wait(DEVICES_REFRESH_S)

    def _show_devices(self) -> None:
        remembered = state.load_host()
        rows = []
        for device in self._devices:
            if device.address == self._tracker.connected_to:
                note = tr("  · connected", "  · połączony")
            elif device.address == remembered:
                note = tr("  · remembered", "  · zapamiętany")
            else:
                note = ""
            rows.append(f"{device.name}  ·  {device.address}{note}")
        rows = rows or [tr("None: click “Pair a new device”.", "Brak: kliknij „Sparuj nowe urządzenie”.")]
        if rows != self._shown_rows:  # nie przerysowuj bez potrzeby: zgubiłoby zaznaczenie
            selected = self._selected_device()
            self._device_list.delete(0, "end")
            for row in rows:
                self._device_list.insert("end", row)
            if selected in self._devices:
                self._device_list.selection_set(self._devices.index(selected))
            self._shown_rows = rows
        self._refresh_forget()

    def _selected_device(self) -> Device | None:
        selection = self._device_list.curselection()
        if selection and selection[0] < len(self._devices):
            return self._devices[selection[0]]
        return None

    def _refresh_forget(self) -> None:
        self._btn_forget.set_enabled(self._selected_device() is not None)

    # --- akcje ------------------------------------------------------------

    def _toggle(self) -> None:
        if self._running:
            self._clear_limit()
            self._systemctl("stop", *UNITS)
        else:
            self._systemctl("start", UNIT_RUN)

    def _pair(self) -> None:
        self._systemctl("start", UNIT_PAIR)

    def _systemctl(self, verb: str, *units: str) -> None:
        """W osobnym wątku: okno nie zamarza, nawet gdy polkit pyta o hasło."""
        self._busy = True
        self._btn_main.configure_look(text=tr("One moment…", "Chwila…"))

        def worker() -> None:
            error = ServiceControl.run(verb, *units)
            if error:
                self._lines.put(tr(f"» Failed ({verb}): {error}", f"» Nie udało się ({verb}): {error}"))
            self._busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _set_limit_for(self, seconds: float | None) -> None:
        self._apply_limit(time.time() + seconds if seconds else None)

    def _set_limit_until(self) -> None:
        try:
            end = timer.next_clock_time(self._until_entry.get(), datetime.now())
        except ValueError as error:
            self._limit_error = str(error)
            self._show_limit()
            return
        self._apply_limit(end.timestamp())

    def _apply_limit(self, stop_at: float | None) -> None:
        """Zapis od razu (bez zwłoki suwaków); wybór czasu włącza też jigglera."""
        self._limit_error = None
        self._settings = replace(self._settings, stop_at=stop_at)
        self._save_now()
        self._show_limit()
        if stop_at and self._installed and not self._running and not self._busy:
            self._systemctl("start", UNIT_RUN)

    def _clear_limit(self) -> None:
        self._limit_error = None
        if self._settings.stop_at is not None:
            self._settings = replace(self._settings, stop_at=None)
            self._save_now()

    def _save_now(self) -> None:
        if self._save_job:
            self._root.after_cancel(self._save_job)
        self._save_settings()

    def _schedule_save(self) -> None:
        if self._save_job:
            self._root.after_cancel(self._save_job)
        self._save_job = self._root.after(SAVE_DELAY_MS, self._save_settings)

    def _save_settings(self) -> None:
        self._save_job = None
        try:
            settings.save(self._settings)
        except OSError:
            self._save_note.config(fg=theme.TONES["error"],
                                   text=tr("Can't save the settings: run  sudo ./install.sh",
                                           "Nie mogę zapisać ustawień: uruchom  sudo ./install.sh"))
            return
        self._save_note.config(fg=theme.MOSS, text=tr("Saved. ", "Zapisane. ") + self._changes_note())
        # self._save_note czytamy dopiero po 2,5 s: po zmianie języka to już nowa etykieta
        self._root.after(2500, lambda: self._save_note.config(fg=theme.MUTED, text=self._changes_note()))

    @staticmethod
    def _changes_note() -> str:
        return tr("Changes apply immediately.", "Zmiany działają od razu.")

    def _reset_settings(self) -> None:
        # limit czasu i język to nie "rytm": zostają
        self._settings = settings.Settings(stop_at=self._settings.stop_at, language=self._settings.language)
        self._shape_picker.set(self._settings.pattern)
        for name, (slider, label) in self._sliders.items():
            value = getattr(self._settings, name)
            slider.set_value(value)
            label.config(text=self._describe[name](value))
        self._schedule_save()

    def _forget_selected(self) -> None:
        device = self._selected_device()
        if device is None or not messagebox.askyesno(
                tr("Forget device", "Zapomnij urządzenie"),
                tr(f"Remove the pairing with {device.name} ({device.address})?\n\n"
                   "The master will stop connecting to it. To pair it again, also remove "
                   f"“{DEVICE_NAME}” in the other computer's Bluetooth settings.",
                   f"Usunąć parowanie z {device.name} ({device.address})?\n\n"
                   "Master przestanie się z nim łączyć. Żeby sparować je ponownie, "
                   f"usuń też „{DEVICE_NAME}” w ustawieniach Bluetooth drugiego komputera."),
                parent=self._root):
            return

        def worker() -> None:
            error = PairedDevices.forget(device.address)
            if error is None:
                self._lines.put(tr(f"» Forgot {device.name} ({device.address})",
                                   f"» Zapomniano {device.name} ({device.address})"))
            else:
                self._lines.put(tr(f"» Couldn't forget {device.address}: {error}",
                                   f"» Nie udało się zapomnieć {device.address}: {error}"))
            devices = PairedDevices.list()
            if devices is not None:
                self._device_updates.put(devices)

        threading.Thread(target=worker, daemon=True).start()

    def _close(self) -> None:
        """Zamknięcie okna wyłącza jigglera (obie usługi), a dopiero potem zamyka okno.

        Minimalizacja nie wywołuje WM_DELETE_WINDOW, więc nie ma na nią wpływu.
        systemctl działa w osobnym wątku, a okno co 100 ms sprawdza, czy skończył:
        Tk wolno dotykać tylko z głównego wątku.
        """
        if self._closing:
            return
        self._closing = True
        if not self._installed:
            self._destroy()
            return
        self._clear_limit()
        self._show_status({})
        done = threading.Event()

        def worker() -> None:
            ServiceControl.run("stop", *UNITS)  # zatrzymanie wyłączonej usługi też jest OK
            done.set()

        threading.Thread(target=worker, daemon=True).start()
        deadline = time.monotonic() + CLOSE_TIMEOUT_S

        def wait() -> None:
            if done.is_set() or time.monotonic() > deadline:
                self._destroy()
            else:
                self._root.after(100, wait)

        wait()

    def _destroy(self) -> None:
        self._follower.stop()
        self._root.destroy()

    def _append_log(self, line: str) -> None:
        self._log_lines = (self._log_lines + [line])[-LOG_KEEP:]
        self._show_log_lines([line])

    def _show_log_lines(self, lines: list[str]) -> None:
        self._log.config(state="normal")
        for line in lines:
            self._log.insert("end", compact_log_line(line) + "\n")
        self._log.see("end")
        self._log.config(state="disabled")

    # --- język ------------------------------------------------------------

    def _switch_language(self, language: str) -> None:
        """Zapis do ustawień (usługa przełączy logi w locie) i przebudowa okna."""
        self._settings = replace(self._settings, language=language)
        i18n.set_language(language)
        self._save_now()
        # Po zakończeniu obsługi kliknięcia: przełącznik niszczy sam siebie.
        self._root.after_idle(self._rebuild)

    def _rebuild(self) -> None:
        for child in self._root.winfo_children():
            child.destroy()
        self._sliders.clear()
        self._describe.clear()
        self._shown_rows = []
        self._build()
        self._show_log_lines(self._log_lines)
        self._show_status(self._states)
        self._show_limit()
        self._show_devices()


def main() -> None:
    root = tk.Tk()
    JigglerWindow(root)
    root.mainloop()
