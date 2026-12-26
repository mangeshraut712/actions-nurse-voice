import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

import server
from copybook import LANGUAGE_CODES, LANGUAGES
from indic import placeholder_leaked

LOG = "Run pytest\nERROR collecting tests/test_app.py\nModuleNotFoundError: No module named 'httpx'"
SECRET = "Authorization: Bearer leaked-token-value"
HANDOFF = "Python could not import httpx. Compare the installer and the test interpreter."
ESCALATION = "Escalate to Asha if httpx is still missing after the first check."
DOTTED_HI = "टी.के.एन.0टी.के.एन."
INDIC_LANGS = [lang for lang in LANGUAGES if lang != "en"]
HINDI_PROSE = {
    "hi": "पायथन आयात नहीं कर सका। इंस्टॉलर की तुलना करें।",
    "mr": "पायथन आयात करू शकले नाही. इंस्टॉलर तपासा.",
    "bn": "পাইথন ইমপোর্ট করতে পারেনি। ইনস্টলার মিলিয়ে দেখুন।",
    "ta": "பைதான் இறக்குமதி செய்ய முடியவில்லை. நிறுவியை ஒப்பிடுங்கள்.",
    "te": "పైథాన్ దిగుమతి చేయలేకపోయింది. ఇన్‌స్టాలర్‌ను పోల్చండి.",
    "gu": "પાયથોન આયાત કરી શક્યું નહીં. ઇન્સ્ટોલર સરખાવો.",
    "kn": "ಪೈಥಾನ್ ಆಮದು ಮಾಡಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ಇನ್‌ಸ್ಟಾಲರ್ ಹೋಲಿಸಿ.",
    "ml": "പൈത്തണിന് ഇറക്കുമതി ചെയ്യാനായില്ല. ഇൻസ്റ്റാളർ താരതമ്യം ചെയ്യുക.",
    "pa": "ਪਾਈਥਨ ਆਯਾਤ ਨਹੀਂ ਕਰ ਸਕਿਆ। ਇੰਸਟਾਲਰ ਦੀ ਤੁਲਨਾ ਕਰੋ।",
}


def assert_clean_translation(test, text, identifiers=("httpx",)):
    test.assertFalse(placeholder_leaked(text), text)
    test.assertNotIn("TKN", text)
    test.assertNotIn("टी.के.एन.", text)
    test.assertNotIn(DOTTED_HI, text)
    test.assertNotIn("टीकेए", text)
    for token in identifiers:
        test.assertIn(token, text)


def mayura_echo_or_leak(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
    if path != "translate":
        raise AssertionError(path)
    payload = json.loads(body)
    incoming = payload["input"]
    if "TKN" in incoming or placeholder_leaked(incoming):
        leaked = DOTTED_HI if payload["target_language_code"].startswith(("hi", "mr")) else "TKN0TKN"
        return {"translated_text": leaked, "source_language_code": "en-IN"}
    target = payload["target_language_code"][:2]
    translated = HINDI_PROSE.get(target, incoming)
    return {"translated_text": translated, "source_language_code": "en-IN"}


class MayuraPrivacyTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.managed_agents_status", return_value={
            "managed_agents_connected": False, "managed_agents_count": 0, "managed_agents_mode": "offline"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_placeholder_detector_catches_dotted_hindi_tokens(self):
        self.assertTrue(placeholder_leaked(DOTTED_HI))
        self.assertTrue(placeholder_leaked("टीकेएन0टीकेएन"))
        self.assertTrue(placeholder_leaked("TKN0TKN"))
        self.assertTrue(placeholder_leaked("टी के ए 0 ट के एन"))
        self.assertTrue(placeholder_leaked("टी के ए ट के एन"))

    def test_translate_never_sends_placeholders_and_restores_identifiers(self):
        seen = []

        def tracking_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            seen.append(payload["input"])
            return mayura_echo_or_leak(path, body, mime, method, timeout, limit, extra_headers)

        for lang in INDIC_LANGS:
            with self.subTest(lang=lang):
                seen.clear()
                with patch("server.request_json", side_effect=tracking_request):
                    data = server.dispatch("/api/translate", {
                        "text": HANDOFF,
                        "source": "en",
                        "target": lang,
                    })
                self.assertTrue(seen)
                for incoming in seen:
                    self.assertNotIn("TKN", incoming)
                    self.assertNotIn("httpx", incoming)
                    self.assertFalse(placeholder_leaked(incoming), incoming)
                self.assertEqual(data["target_language_code"], LANGUAGE_CODES[lang])
                assert_clean_translation(self, data["translated_text"])
                self.assertEqual(data["preserved"], ["httpx"])

    def test_translate_redacts_secrets_and_keeps_redacted_marker(self):
        seen = []

        def tracking_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            seen.append(payload)
            self.assertNotIn("leaked-token-value", payload["input"])
            self.assertNotIn("TKN", payload["input"])
            self.assertNotIn("[REDACTED]", payload["input"])
            return mayura_echo_or_leak(path, body, mime, method, timeout, limit, extra_headers)

        text = f"{HANDOFF} {SECRET}"
        with patch("server.request_json", side_effect=tracking_request):
            data = server.dispatch("/api/translate", {
                "text": text, "source": "en", "target": "hi",
            })
        self.assertTrue(seen)
        self.assertIn("[REDACTED]", data["translated_text"])
        self.assertNotIn("leaked-token-value", data["translated_text"])
        self.assertNotIn(SECRET, data["translated_text"])
        assert_clean_translation(self, data["translated_text"])

    def test_hindi_cowork_live_handoff_has_no_transliterated_placeholders(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": HANDOFF + " " + SECRET,
                    "escalation_notes": ESCALATION,
                })}}]}
            if path == "translate":
                payload = json.loads(body)
                self.assertNotIn("TKN", payload["input"])
                self.assertNotIn("httpx", payload["input"])
                self.assertNotIn("leaked-token-value", payload["input"])
                return mayura_echo_or_leak(path, body, mime, method, timeout, limit, extra_headers)
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.dispatch("/api/cowork", {
                "log": LOG, "lang": "hi", "owner": "Asha",
                "severity": "high", "collaborators": ["Ravi"],
            })
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["privacy"], "sarvam")
        assert_clean_translation(self, data["handoff_summary"])
        assert_clean_translation(self, data["escalation_notes"])
        self.assertIn("[REDACTED]", data["handoff_summary"])
        self.assertNotIn("leaked-token-value", data["handoff_summary"])
        self.assertNotIn("leaked-token-value", data["markdown"])
        blob = json.dumps(data, ensure_ascii=False)
        self.assertNotIn("TKN", blob)
        self.assertNotIn("टी.के.एन.", blob)

    def test_indic_cowork_languages_keep_identifiers_without_placeholder_leaks(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": HANDOFF,
                    "escalation_notes": ESCALATION,
                })}}]}
            if path == "translate":
                return mayura_echo_or_leak(path, body, mime, method, timeout, limit, extra_headers)
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            for lang in INDIC_LANGS:
                with self.subTest(lang=lang):
                    data = server.dispatch("/api/cowork", {
                        "log": LOG, "lang": lang, "owner": "Asha",
                        "severity": "high", "collaborators": ["Ravi"],
                    })
                    self.assertEqual(data["mode"], "live")
                    assert_clean_translation(self, data["handoff_summary"])
                    assert_clean_translation(self, data["escalation_notes"])

    def test_mayura_placeholder_transliteration_fails_closed(self):
        def leaky_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "translate":
                return {"translated_text": f"पायथन {DOTTED_HI} नहीं मिला।", "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.request_json", side_effect=leaky_request):
            with self.assertRaises(server.VoiceError):
                server.translate_text(HANDOFF, "en", "hi")

        def cowork_leaky(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": HANDOFF,
                    "escalation_notes": ESCALATION,
                })}}]}
            if path == "translate":
                return {"translated_text": f"पायथन {DOTTED_HI} नहीं मिला।", "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=cowork_leaky):
            data = server.dispatch("/api/cowork", {
                "log": LOG, "lang": "hi", "owner": "Asha",
                "severity": "high", "collaborators": ["Ravi"],
            })
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["handoff_summary"], HANDOFF)
        self.assertNotIn("Mayura Translate", data["notice"])
        assert_clean_translation(self, data["handoff_summary"])
        self.assertNotIn(DOTTED_HI, data["markdown"])

    def test_diagnose_and_content_studio_do_not_leak_placeholders(self):
        with patch("server.keyed", return_value=False):
            diagnose = server.dispatch("/api/diagnose", {"log": LOG, "lang": "hi"})
            studio = server.dispatch("/api/content-studio/brief", {
                "kind": "python", "lang": "hi", "speak": False,
                "evidence": "ModuleNotFoundError: No module named 'httpx'",
                "line": 3,
            })
        for payload in (diagnose, studio):
            blob = json.dumps(payload, ensure_ascii=False)
            self.assertNotIn("TKN", blob)
            self.assertNotIn("टी.के.एन.", blob)
            self.assertFalse(placeholder_leaked(blob), blob)
        self.assertIn("httpx", diagnose["script"])
        self.assertIn("httpx", studio["markdown"])

    def test_identifier_with_tkn_substring_is_preserved(self):
        seen = []

        def tracking_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            seen.append(payload["input"])
            self.assertNotIn("myTKNFlag", payload["input"])
            self.assertFalse(placeholder_leaked(payload["input"]), payload["input"])
            return {"translated_text": "मॉड्यूल गायब है।", "source_language_code": "en-IN"}

        with patch("server.request_json", side_effect=tracking_request):
            data = server.translate_text("Missing module myTKNFlag in the job.", "en", "hi")
        self.assertTrue(seen)
        self.assertIn("myTKNFlag", data["translated_text"])
        self.assertFalse(placeholder_leaked(data["translated_text"]))

    def test_ordinary_bearer_phrase_is_not_redacted(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            self.assertIn("bearer token", payload["input"].lower())
            self.assertNotIn("[REDACTED]", payload["input"])
            return {"translated_text": payload["input"], "source_language_code": "en-IN"}

        with patch("server.request_json", side_effect=fake_request):
            data = server.translate_text(
                "The bearer token expired during login for httpx.", "en", "hi"
            )
        self.assertIn("bearer token", data["translated_text"].lower())
        self.assertNotIn("[REDACTED]", data["translated_text"])
        self.assertIn("httpx", data["translated_text"])

    def test_identifier_heavy_text_still_segments_instead_of_sending_tokens(self):
        seen = []
        text = "Run pytest on tests/test_app.py because import httpx failed with TS2305 and retry pytest."

        def tracking_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            seen.append(payload)
            self.assertLessEqual(timeout, server.LIVE_SEGMENT_TIMEOUT)
            for token in ("pytest", "tests/test_app.py", "httpx", "TS2305", "TKN"):
                self.assertNotIn(token, payload["input"])
            return {"translated_text": "जाँच जारी रखें", "source_language_code": "en-IN"}

        with patch("server.request_json", side_effect=tracking_request):
            data = server.translate_text(text, "en", "hi")
        self.assertGreater(len(seen), 1)
        for token in ("pytest", "tests/test_app.py", "httpx", "TS2305"):
            self.assertIn(token, data["translated_text"])
        self.assertFalse(placeholder_leaked(data["translated_text"]))

    def test_auto_source_keeps_first_detected_language(self):
        calls = {"n": 0}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            calls["n"] += 1
            source = "en-IN" if calls["n"] == 1 else "hi-IN"
            return {"translated_text": "खंड", "source_language_code": source}

        with patch("server.request_json", side_effect=fake_request):
            data = server.translate_text(
                "Python could not import httpx. Compare the installer.", "auto", "hi"
            )
        self.assertGreaterEqual(calls["n"], 2)
        self.assertEqual(data["source_language_code"], "en-IN")

    def test_segmented_translation_fails_when_budget_is_exhausted(self):
        clock = {"now": 50.0}

        def fake_monotonic():
            return clock["now"]

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            clock["now"] += 20
            return {"translated_text": "खंड", "source_language_code": "en-IN"}

        with patch("server.time.monotonic", side_effect=fake_monotonic), \
                patch("server.request_json", side_effect=fake_request):
            with self.assertRaises(server.VoiceError):
                server.translate_text(
                    "Run pytest on tests/test_app.py because import httpx failed.",
                    "en",
                    "hi",
                )

    def test_identifier_heavy_translation_fails_closed_instead_of_fanning_out(self):
        text = " ".join(f"check httpx item{index}" for index in range(14))
        with patch("server.request_json") as request:
            with self.assertRaises(server.VoiceError):
                server.translate_text(text, "en", "hi")
        request.assert_not_called()

    def test_token_assignments_are_redacted_without_rewriting_plain_phrases(self):
        self.assertEqual(
            server.redact_secrets("access_token=abc123secretvalue"),
            "[REDACTED]",
        )
        self.assertIn("[REDACTED]", server.redact_secrets("GITHUB_TOKEN=plainsecretvalue"))
        self.assertNotIn("plainsecretvalue", server.redact_secrets("GITHUB_TOKEN=plainsecretvalue"))
        self.assertEqual(
            server.redact_secrets("token: keep identifiers searchable"),
            "token: keep identifiers searchable",
        )
        self.assertEqual(server.redact_secrets("token: required"), "token: required")
        self.assertEqual(server.redact_secrets("token: identifiers"), "token: identifiers")
        self.assertEqual(
            server.redact_secrets('token="supersecretvalue"'),
            "[REDACTED]",
        )
        self.assertEqual(
            server.redact_secrets("token='supersecretvalue'"),
            "[REDACTED]",
        )
        self.assertEqual(
            server.redact_secrets('token: "supersecretvalue"'),
            "[REDACTED]",
        )
        self.assertEqual(
            server.redact_secrets("The bearer token expired during login."),
            "The bearer token expired during login.",
        )
        self.assertEqual(server.redact_secrets("token: my_secret_val"), "[REDACTED]")
        self.assertEqual(server.redact_secrets("token: tok_live_secret"), "[REDACTED]")
        self.assertEqual(server.redact_secrets("token: abc+def/ghi="), "[REDACTED]")
        self.assertEqual(server.redact_secrets("token: dGhpc2lzYmFzZTY0"), "[REDACTED]")

    def test_ten_identifier_ci_sentence_translates_without_voice_error(self):
        identifiers = [
            "httpx", "pytest", "npm", "tsc", "lodash",
            "TS2305", "ENOSPC", "package.json", "tests/test_app.py", "src/index.ts",
        ]
        text = "Check " + " then ".join(identifiers) + " before retrying the job."
        seen = []

        def tracking_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            seen.append(payload["input"])
            for token in identifiers:
                self.assertNotIn(token, payload["input"])
            self.assertNotIn("TKN", payload["input"])
            return {"translated_text": "जाँच करें", "source_language_code": "en-IN"}

        clock = {"now": 20.0}

        def fake_monotonic():
            return clock["now"]

        def timed_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            clock["now"] += 2.0
            return tracking_request(path, body, mime, method, timeout, limit, extra_headers)

        with patch("server.time.monotonic", side_effect=fake_monotonic), \
                patch("server.request_json", side_effect=timed_request):
            data = server.translate_text(text, "en", "hi")
        self.assertGreaterEqual(len(seen), 5)
        self.assertGreater(clock["now"] - 20.0, server.LIVE_TOTAL_TIMEOUT)
        self.assertLessEqual(clock["now"] - 20.0, server.TRANSLATE_TOTAL_TIMEOUT)
        for token in identifiers:
            self.assertIn(token, data["translated_text"])
        self.assertFalse(placeholder_leaked(data["translated_text"]))
