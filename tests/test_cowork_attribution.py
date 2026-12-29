"""No provider requests. Only translated prose should count toward Mayura usage."""
import json
import unittest
from unittest.mock import patch

import server


class CoworkAttribution(unittest.TestCase):
    def simulate(self, summary, escalation, lang="hi", reject=False):
        calls = []

        def request(path, body, *args, **kwargs):
            if path == "v2/chat/completions":
                content = json.dumps({"handoff_summary": summary, "escalation_notes": escalation})
                return {"choices": [{"message": {"content": content}}]}
            self.assertEqual(path, "translate")
            calls.append(json.loads(body)["input"])
            if reject:
                raise server.VoiceError("translate")
            return {"translated_text": calls[-1] if calls[-1] == "Check environment." else "SIMULATED", "source_language_code": "en-IN"}

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=request), \
                patch("server.managed_agents_status", return_value={}):
            result = server.cowork_incident("ModuleNotFoundError: No module named 'httpx'", lang)
        self.assertEqual(result["mode"], "live")
        return result, calls

    def test_identifier_only_text_is_local_in_every_translated_language(self):
        for lang in server.LANGUAGE_CODES:
            if lang == "en":
                continue
            with self.subTest(lang=lang):
                summary = "ModuleNotFoundError: 'httpx'"
                data, calls = self.simulate(summary, "pytest", lang)
                self.assertEqual(calls, [])
                self.assertEqual(data["handoff_summary"], summary)
                self.assertIs(data["mayura"], False)
                self.assertIs(data["mayura_live"], False)
                self.assertNotIn("mayura", data["telemetry"]["model"].lower())
                self.assertNotIn("Mayura", data["notice"])

    def test_only_escalation_has_prose(self):
        data, calls = self.simulate("httpx", "Contact the owner.")
        self.assertEqual(calls, ["Contact the owner."])
        self.assertIs(data["mayura"], False)
        self.assertIs(data["mayura_live"], True)
        self.assertEqual(data["handoff_summary"], "httpx")
        self.assertEqual(data["escalation_notes"], "SIMULATED")
        self.assertNotIn("fell back", data["notice"])
        self.assertIn("escalation notes", data["notice"])

    def test_successful_translation_counts_even_with_unchanged_text(self):
        data, calls = self.simulate("Check environment.", "pytest")
        self.assertEqual(calls, ["Check environment."])
        self.assertIs(data["mayura"], True)
        self.assertIs(data["mayura_live"], True)
        self.assertIn("mayura:v1", data["telemetry"]["model"])

    def test_rejection_does_not_turn_local_identifiers_into_translation_credit(self):
        data, calls = self.simulate("httpx", "Contact the owner.", reject=True)
        self.assertEqual(calls, ["Contact the owner."])
        self.assertIs(data["mayura_live"], False)
        self.assertEqual(data["escalation_notes"], "Contact the owner.")
        self.assertIn("escalation notes", data["notice"])
        self.assertNotIn("English live handoff", data["notice"])
        self.assertNotIn("mayura", data["telemetry"]["model"].lower())

    def test_english_and_same_language_stay_local_for_translation(self):
        data, calls = self.simulate("Check environment.", "Please call.", lang="en")
        self.assertEqual(calls, [])
        self.assertIs(data["mayura_live"], False)
        with patch("server.request_json") as model:
            result = server.translate_text("Check environment.", "en", "en")
        model.assert_not_called()
        self.assertEqual(result["translated_text"], "Check environment.")
        self.assertIsInstance(result, dict)

    def test_identifier_only_translation_preserves_public_response(self):
        with patch("server.request_json") as model:
            result = server.translate_text("httpx", "en", "hi")
        model.assert_not_called()
        self.assertEqual(result, {"translated_text": "httpx", "source_language_code": "en-IN",
                                  "target_language_code": "hi-IN", "model": "mayura:v1",
                                  "preserved": ["httpx"]})

    def test_handoff_prose_with_local_escalation(self):
        data, calls = self.simulate("Check environment.", "pytest")
        self.assertEqual(calls, ["Check environment."])
        self.assertIs(data["mayura"], True)
        self.assertIs(data["mayura_live"], True)
        self.assertEqual(data["escalation_notes"], "pytest")
        self.assertIn("team handoff", data["notice"])
