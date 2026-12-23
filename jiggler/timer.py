"""Limit czasu działania: "na 2 h" albo "do 17:30".

Limit to po prostu chwila końca (`stop_at`, sekundy od epoki, jak time.time()),
zapisana w ustawieniach. Jiggler co sekundę porównuje ją z zegarem i po jej
minięciu kończy pracę sam, więc limit działa także bez otwartego okienka.

Tu jest tylko czysta logika: parsowanie i formatowanie, bez zegara systemowego.
"Teraz" zawsze przychodzi z zewnątrz, dzięki czemu testy są powtarzalne.
"""

import re
from datetime import datetime, timedelta

from .i18n import tr

MAX_DURATION_S = 7 * 24 * 3600  # dłuższe limity uznajemy za pomyłkę

_DURATION_PART = re.compile(r"(\d+)\s*(godz|min|h|m|s)?", re.IGNORECASE)
_UNIT_SECONDS = {"h": 3600, "godz": 3600, "m": 60, "min": 60, "s": 1, None: 60}
_CLOCK = re.compile(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*$")


def parse_duration(text: str) -> float:
    """"90m", "2h", "1h30m", "1 h 30 min", "45s" -> sekundy. Sama liczba = minuty."""
    compact = text.replace(" ", "")
    parts = list(_DURATION_PART.finditer(compact))
    if not parts or "".join(p.group(0) for p in parts) != compact:
        raise ValueError(tr(f"Can't understand the time {text!r}: use e.g. 90m, 2h or 1h30m",
                            f"Nie rozumiem czasu {text!r}: użyj np. 90m, 2h albo 1h30m"))
    seconds = sum(int(p.group(1)) * _UNIT_SECONDS[p.group(2) and p.group(2).lower()] for p in parts)
    if not 0 < seconds <= MAX_DURATION_S:
        raise ValueError(tr("The time must be longer than zero and shorter than 7 days",
                            "Czas musi być dłuższy od zera i krótszy niż 7 dni"))
    return float(seconds)


def next_clock_time(text: str, now: datetime) -> datetime:
    """"17:30", "17.30" albo "17" -> najbliższa taka godzina (dziś albo jutro)."""
    match = _CLOCK.match(text)
    if not match:
        raise ValueError(tr(f"Can't understand the time of day {text!r}: use e.g. 17:30",
                            f"Nie rozumiem godziny {text!r}: użyj np. 17:30"))
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if hour > 23 or minute > 59:
        raise ValueError(tr(f"No such time of day: {text!r}", f"Nie ma takiej godziny: {text!r}"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return target if target > now else target + timedelta(days=1)


def format_remaining(seconds: float) -> str:
    """4320 -> "1 h 12 min", 2700 -> "45 min", 30 -> "30 s"."""
    seconds = max(0, round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    minutes = round(seconds / 60) if seconds < 3600 else seconds // 60
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return f"{minutes} min"
    return f"{hours} h" + (f" {minutes} min" if minutes else "")


def format_stop_at(stop_at: float, now: float) -> str:
    """"at 17:30 (in 1 h 12 min)"; dla jutrzejszej godziny "tomorrow at 07:00 (...)".

    Po polsku: "o 17:30 (za 1 h 12 min)" i "jutro o 07:00 (...)".
    """
    end = datetime.fromtimestamp(stop_at)
    left = format_remaining(stop_at - now)
    if end.date() > datetime.fromtimestamp(now).date():
        return tr(f"tomorrow at {end:%H:%M} (in {left})", f"jutro o {end:%H:%M} (za {left})")
    return tr(f"at {end:%H:%M} (in {left})", f"o {end:%H:%M} (za {left})")
