"""Regression tests for bare Python module names in translated CI prose."""
import json
import unittest
from unittest.mock import patch

import server
from indic import split_translate_tokens


class TranslationImports(unittest.TestCase):
    def test_unquoted_imports_stay_local_across_nine_languages(self):
        for source, name in (
            ("Python could not import pandas.", "pandas"),
            ("Python cannot import rich.", "rich"),
            ("Python couldn't find the module requests.", "requests"),
            ("ModuleNotFoundError: No module named numpy", "numpy"),
            ("No module named PIL.Image", "PIL.Image"),
            ("Python could not import _sqlite3.", "_sqlite3"),
        ):
            for lang in server.LANGUAGE_CODES:
                if lang == "en":
                    continue
                with self.subTest(source=source, lang=lang):
                    with patch("server.request_json", return_value={
                        "translated_text": "EXAMPLE", "source_language_code": "en-IN"
                    }) as mock:
                        result = server.translate_text(source, "en", lang)
                    self.assertTrue(mock.called)
                    for call in mock.call_args_list:
                        self.assertNotIn(name, json.loads(call.args[1])["input"])
                    self.assertIn(name, result["preserved"])
                    self.assertEqual(result["translated_text"].count(name), 1)

    def test_closing_parenthesis_is_punctuation_outside_the_name(self):
        for name in ("pandas", "PIL.Image"):
            with self.subTest(name=name):
                text = f"(Python cannot import {name})"
                parts, held = split_translate_tokens(text)
                self.assertEqual(held, [name])
                self.assertEqual(parts, [
                    ("text", "(Python cannot import "), ("id", name), ("text", ")")
                ])

    def test_translator_cannot_join_a_module_to_the_next_sentence(self):
        for separator in (". ", ", ", "; ", "): ", "! ", "? "):
            with self.subTest(separator=separator):
                text = f"Python cannot import numpy{separator}Python could not import requests."
                with patch("server.request_json", return_value={
                    "translated_text": "DEMO", "source_language_code": "en-IN"
                }) as mock:
                    result = server.translate_text(text, "en", "hi")
                self.assertEqual(result["translated_text"], f"DEMO numpy{separator}DEMO requests.")
                self.assertEqual(result["preserved"], ["numpy", "requests"])
                self.assertEqual([json.loads(call.args[1])["input"] for call in mock.call_args_list],
                                 ["Python cannot import", "Python could not import"])

    def test_context_and_punctuation(self):
        for text, expected in (
            ("Python could not import pandas. No module named rich.", ["pandas", "rich"]),
            ("no module named\t  PIL.Image.", ["PIL.Image"]),
            ("No module named 'pandas'", ["'pandas'"]),
            ("Python cannot import numpy)./tests/file.py", ["numpy", "./tests/file.py"]),
            ("Python could not import pandas/tools.py.", ["pandas/tools.py."]),
            ("Please import data. The pandas look rich.", []),
            ("Our team cannot import files today.", []),
            ("Python cannot import the required library.", []),
            ("Python could not import data from disk.", []),
            ("Python couldn't find the module on the highlighted line.", []),
            ("Python cannot import name 'ABC' from foo.", ["'ABC'"]),
            ("No module named pandas  \nNext line", ["pandas"]),
            ("Python could not import rich, so tests failed.", ["rich"]),
            ("No module named [REDACTED]", ["[REDACTED]"]),
        ):
            with self.subTest(text=text):
                parts, held = split_translate_tokens(text)
                self.assertEqual(held, expected)
                self.assertEqual("".join(value for _, value in parts), text)
