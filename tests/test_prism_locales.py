"""Prism follows the same locale contract as diagnosis and Cowork."""
import json
import unittest
from unittest.mock import patch

import server

SAMPLE = "Running tests\nModuleNotFoundError: No module named 'httpx'"


def diagnose(lang):
    return server.dispatch("/api/prism/diagnose", {"log": SAMPLE, "lang": lang})


class PrismLocales(unittest.TestCase):
    @patch("server.keyed", return_value=False)
    def test_all_regional_codes_match_short_codes(self, _):
        for short, regional in server.LANGUAGE_CODES.items():
            with self.subTest(locale=regional):
                self.assertEqual(diagnose(regional), diagnose(short))

    @patch("server.keyed", return_value=True)
    @patch("server.request_json")
    def test_hindi_locale_reaches_both_models(self, request, _):
        request.side_effect = [
            {"model": "sarvam-prism", "answers": {"owner": {
                "type": "choice", "choice": "dependencies", "confidence": 0.91}}},
            {"choices": [{"message": {"content": json.dumps({
                "briefing": "httpx नहीं मिला।", "next_checks": ["pip show httpx"]})}}]},
        ]
        result = diagnose("hi-IN")
        self.assertEqual(result["routing"]["choice"], "dependencies")
        self.assertEqual(result["mode"], "live")
        self.assertEqual(result["briefing"], "httpx नहीं मिला।")
        prompt = json.loads(request.call_args.args[1])["messages"][0]["content"]
        self.assertIn("Hindi", prompt)

    @patch("server.request_json")
    def test_unsupported_locales_do_not_call_models(self, request):
        for value in ("xx-IN", "hi-US", "", None, [], {}):
            with self.subTest(locale=value), self.assertRaises(ValueError):
                diagnose(value)
        request.assert_not_called()
