"""Homepage copy must describe English plus the nine Indian briefing locales."""
import unittest
from pathlib import Path

from copybook import LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
HOMEPAGES = (ROOT / "public" / "index.html", ROOT / "index.html")
INDIAN_LOCALES = tuple(code for code in LANGUAGES if code != "en")
ACCURATE_LEDE = (
    "Choose a sample or paste a CI log. Hear the first match, then ask a "
    "follow-up in English or any of 9 Indian languages."
)
ACCURATE_IDENTIFIER_COPY = (
    "stay in Latin script across English and 9 Indian languages"
)


class HomepageCopyTests(unittest.TestCase):
    def test_supported_locales_are_english_plus_nine_indian_languages(self):
        self.assertEqual(LANGUAGES["en"], "English")
        self.assertEqual(len(LANGUAGES), 10)
        self.assertEqual(len(INDIAN_LOCALES), 9)
        self.assertEqual(
            {LANGUAGES[code] for code in INDIAN_LOCALES},
            {
                "Hindi", "Marathi", "Tamil", "Telugu", "Kannada",
                "Bengali", "Gujarati", "Malayalam", "Punjabi",
            },
        )

    def test_homepage_describes_english_and_nine_indian_languages(self):
        for path in HOMEPAGES:
            html = path.read_text()
            with self.subTest(page=path.name):
                self.assertIn(ACCURATE_LEDE, html)
                self.assertIn(ACCURATE_IDENTIFIER_COPY, html)
                self.assertNotIn("10 Indian languages", html)
                self.assertNotIn("10 Indic languages", html)
                self.assertIn("10 languages · 251/251 offline checks", html)

    def test_readme_matches_the_demo(self):
        readme = (ROOT / "README.md").read_text()
        intro = readme.split("## ", 1)[0]
        self.assertIn(f"English and {len(INDIAN_LOCALES)} Indian languages", intro)
        self.assertNotIn("10 Indian languages", readme)
        page = HOMEPAGES[0].read_text()
        for label in ("Run 2:07 AM Live Demo", "What ran live", "हिन्दी"):
            self.assertIn(label, page)
            self.assertIn(label, readme)
        self.assertIn("60-Second Judge Check", page)
        self.assertIn("60-Second Judge Check", readme)
        self.assertIn("Judges start here (60 seconds)", readme)
        self.assertIn("https://actions-nurse-voice.vercel.app/api/status", readme)
        self.assertIn("https://github.com/mangeshraut712/actions-nurse-voice/blob/main/demo.mp4", readme)
        self.assertNotIn("https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/demo.mp4", readme)
