"""Język komunikatów: angielski (domyślnie) albo polski.

Każdy tekst dla użytkownika ma obie wersje zapisane obok siebie w miejscu
użycia: `tr("Connected", "Połączono")`. Nie ma osobnego katalogu tłumaczeń
ani kluczy, więc czytając kod od razu widać, co się wyświetli, a dopisanie
komunikatu nie wymaga skakania po plikach.

Język wybiera się w okienku i trafia do pliku ustawień (pole `language`).
Okienko i usługa czytają go stamtąd, więc logi usługi przełączają się w locie,
razem z okienkiem. Bieżący język to zwykła zmienna modułu: wątki tylko ją
czytają, a zapis (jedno przypisanie) jest w Pythonie atomowy.

Komentarze i docstringi w kodzie zostają po polsku (zasada projektu).
"""

LANGUAGES = {"en": "English", "pl": "Polski"}
DEFAULT_LANGUAGE = "en"

_current = DEFAULT_LANGUAGE


def set_language(language: str) -> None:
    """Nieznany kod (np. z ręcznie zmienionego pliku) oznacza język domyślny."""
    global _current
    _current = language if language in LANGUAGES else DEFAULT_LANGUAGE


def get_language() -> str:
    return _current


def tr(en: str, pl: str) -> str:
    """Tekst w bieżącym języku."""
    return pl if _current == "pl" else en


def both(en: str, pl: str) -> tuple[str, str]:
    """Obie wersje naraz: dla kodu, który rozpoznaje komunikaty w każdym języku
    (okienko czyta log, który mógł powstać przed zmianą języka)."""
    return en, pl
