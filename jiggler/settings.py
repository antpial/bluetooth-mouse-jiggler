"""Ustawienia ruchu: wspólny plik dla okienka i działającego jigglera.

Okienko działa jako zwykły użytkownik, a jiggler jako usługa roota. Spotykają
się w pliku SETTINGS_FILE (/etc/jiggler/settings.json). Katalog należy do
grupy sudo i jest dla niej zapisywalny; tworzy go install.sh.

Jiggler sprawdza datę modyfikacji pliku co sekundę i podmienia ustawienia
w locie, bez restartu, więc połączenie Bluetooth się nie zrywa.

Plik może zapisać każdy z grupy sudo, dlatego root niczego z niego nie
wykonuje: czyta tylko liczby (przycięte do bezpiecznych zakresów LIMITS)
i wartości z zamkniętych list (kształt, język).
"""

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

from . import i18n
from .i18n import DEFAULT_LANGUAGE, LANGUAGES, tr
from .patterns import PATTERNS, label

log = logging.getLogger(__name__)

SETTINGS_FILE = Path("/etc/jiggler/settings.json")


@dataclass(frozen=True)
class Settings:
    interval: float = 30.0  # średnia przerwa między ruchami [s]
    variance: float = 30.0  # losowe odchylenie tej przerwy [% przerwy]
    size: int = 40          # wielkość ruchu: bok kwadratu [px]
    speed: float = 200.0    # prędkość kursora [px/s]
    pattern: str = "square"  # kształt ruchu: klucz z patterns.PATTERNS
    stop_at: float | None = None  # kiedy się wyłączyć (time.time()); None = bez limitu
    language: str = DEFAULT_LANGUAGE  # język okienka i logów: klucz z i18n.LANGUAGES

    @property
    def jitter(self) -> float:
        """Odchylenie przerwy w sekundach (+/-)."""
        return self.interval * self.variance / 100

    def clamped(self) -> "Settings":
        """Kopia z liczbami przyciętymi do LIMITS i znanym kształtem."""
        values = {
            "pattern": self.pattern if self.pattern in PATTERNS else Settings.pattern,
            "stop_at": float(self.stop_at) if self.stop_at and self.stop_at > 0 else None,
            "language": self.language if self.language in LANGUAGES else DEFAULT_LANGUAGE,
        }
        for f in fields(self):
            if f.name not in LIMITS:
                continue
            low, high = LIMITS[f.name]
            value = min(high, max(low, getattr(self, f.name)))
            values[f.name] = int(round(value)) if f.type is int else float(value)
        return Settings(**values)

    def describe(self) -> str:
        shape = label(self.pattern).lower()
        return tr(f"{shape} {self.size} px at {self.speed:.0f} px/s, "
                  f"every ~{self.interval:.0f} s (+/- {self.variance:.0f}%)",
                  f"{shape} {self.size} px z prędkością {self.speed:.0f} px/s, "
                  f"co ~{self.interval:.0f} s (+/- {self.variance:.0f}%)")


# Zakresy (min, max) pól liczbowych: te same dla suwaków w okienku i dla walidacji pliku.
LIMITS: dict[str, tuple[float, float]] = {
    "interval": (5, 600),
    "variance": (0, 90),
    "size": (8, 200),
    "speed": (20, 800),
}


def load(path: Path = SETTINGS_FILE) -> Settings:
    """Wczytuje ustawienia. Brak pliku albo błędy = wartości domyślne."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as e:
        log.warning(tr("Can't read %s (%s), using default settings",
                       "Nie da się odczytać %s (%s), używam domyślnych ustawień"), path, e)
        return Settings()
    if not isinstance(data, dict):
        return Settings()

    known = {}
    for f in fields(Settings):
        value = data.get(f.name)
        if f.name in LIMITS and isinstance(value, (int, float)) and not isinstance(value, bool):
            known[f.name] = value
        elif f.name == "pattern" and value in PATTERNS:
            known[f.name] = value
        elif f.name == "language" and value in LANGUAGES:
            known[f.name] = value
        elif f.name == "stop_at" and isinstance(value, (int, float)) and not isinstance(value, bool):
            known[f.name] = value
    return replace(Settings(), **known).clamped()


def save(settings: Settings, path: Path = SETTINGS_FILE) -> None:
    """Zapisuje atomowo: plik tymczasowy + rename, więc jiggler nigdy nie
    przeczyta połowy pliku."""
    data = json.dumps(asdict(settings.clamped()), indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
        os.chmod(tmp, 0o664)  # inni z grupy sudo też mogą później zmienić
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


class SettingsWatcher:
    """Zwraca aktualne ustawienia i wczytuje plik ponownie, gdy się zmienił.

    `overrides`: wartości podane w linii poleceń mają pierwszeństwo przed plikiem.
    Ustawia też język komunikatów (i18n) z pliku, więc logi usługi zmieniają
    język w locie, razem z okienkiem; już wpis "Nowe ustawienia" jest w nowym.
    """

    def __init__(self, path: Path = SETTINGS_FILE, overrides: dict | None = None):
        self._path = path
        self._overrides = {k: v for k, v in (overrides or {}).items() if v is not None}
        self._mtime: float | None = None
        self._current = self._read()
        i18n.set_language(self._current.language)

    def current(self) -> Settings:
        return self._current

    def poll(self) -> bool:
        """Sprawdza plik. Zwraca True, gdy ustawienia się zmieniły."""
        if self._file_mtime() == self._mtime:
            return False
        new = self._read()
        changed, self._current = new != self._current, new
        if changed:
            i18n.set_language(new.language)
            log.info(tr("New settings: %s", "Nowe ustawienia: %s"), new.describe())
        return changed

    def _read(self) -> Settings:
        self._mtime = self._file_mtime()
        return replace(load(self._path), **self._overrides).clamped()

    def _file_mtime(self) -> float | None:
        try:
            return self._path.stat().st_mtime
        except OSError:
            return None
