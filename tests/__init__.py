"""Wspólne pomocniki testów."""

from contextlib import contextmanager

from jiggler import i18n


@contextmanager
def in_language(language: str):
    """Na czas bloku przełącza język komunikatów, potem przywraca poprzedni."""
    previous = i18n.get_language()
    i18n.set_language(language)
    try:
        yield
    finally:
        i18n.set_language(previous)
