"""Testy wyboru języka: domyślny angielski, polski na życzenie, zapis w ustawieniach."""

import json
import tempfile
import unittest
from pathlib import Path

from jiggler import i18n, patterns, settings
from jiggler.i18n import tr

from . import in_language


class LanguageTest(unittest.TestCase):
    def test_english_is_the_default(self):
        self.assertEqual(i18n.DEFAULT_LANGUAGE, "en")
        self.assertEqual(settings.Settings().language, "en")
        self.assertEqual(tr("Hello", "Cześć"), "Hello")

    def test_polish_on_request_and_unknown_means_default(self):
        with in_language("pl"):
            self.assertEqual(tr("Hello", "Cześć"), "Cześć")
        with in_language("xx"):
            self.assertEqual(i18n.get_language(), "en")

    def test_every_shape_has_both_names(self):
        for key in patterns.PATTERNS:
            with self.subTest(shape=key):
                en, pl = patterns.LABELS[key]
                self.assertTrue(en and pl)
                with in_language("pl"):
                    self.assertEqual(patterns.label(key), pl)
                self.assertEqual(patterns.label(key), en)


class LanguageSettingTest(unittest.TestCase):
    def _load(self, data) -> settings.Settings:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps(data))
            return settings.load(path)

    def test_language_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings.save(settings.Settings(language="pl"), path)
            self.assertEqual(settings.load(path).language, "pl")

    def test_unknown_language_in_file_is_ignored(self):
        self.assertEqual(self._load({"language": "klingon"}).language, "en")
        self.assertEqual(self._load({"language": 5}).language, "en")

    def test_describe_follows_language(self):
        s = settings.Settings()
        self.assertIn("every", s.describe())
        with in_language("pl"):
            self.assertIn("kwadrat", s.describe())


if __name__ == "__main__":
    unittest.main()
