import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from copybook import LANGUAGES, public_copy


AUDIO = base64.b64encode(b"RIFF0000WAVE" + bytes(50)).decode()
LOG = "Run pytest\nModuleNotFoundError: No module named 'httpx'\nProcess completed with exit code 2."


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        mock = patch("server.request_json")
        self.request = mock.start()
        self.addCleanup(mock.stop)

    def test_translate_mayura_payload_and_token_restore(self):
        self.request.return_value = {
            "translated_text": "பைதான் தொகுதியைக் கண்டுபிடிக்கவில்லை.",
            "source_language_code": "en-IN",
        }
        data = server.dispatch("/api/translate", {
            "text": "Python couldn't find the module httpx.",
            "source": "en",
            "target": "ta",
        })
        payloads = [json.loads(call.args[1]) for call in self.request.call_args_list]
        self.assertTrue(payloads)
        self.assertEqual(self.request.call_args.args[0], "translate")
        self.assertEqual(self.request.call_args.args[2], "application/json")
        self.assertTrue(all(item["model"] == "mayura:v1" for item in payloads))
        self.assertTrue(all(item["source_language_code"] == "en-IN" for item in payloads))
        self.assertTrue(all(item["target_language_code"] == "ta-IN" for item in payloads))
        joined = " ".join(item["input"] for item in payloads)
        self.assertNotIn("TKN", joined)
        self.assertNotIn("httpx", joined)
        self.assertIn("httpx", data["translated_text"])
        self.assertEqual(data["model"], "mayura:v1")
        self.assertIn("couldn't", joined)
        self.assertIn("module", joined)

    def test_translate_accepts_sarvam_translate_model(self):
        self.request.return_value = {"translated_text": "नमस्ते", "source_language_code": "en-IN"}
        data = server.dispatch("/translate", {
            "text": "Hello", "source": "en-IN", "target": "hi-IN", "model": "sarvam-translate:v1"
        })
        self.assertEqual(json.loads(self.request.call_args.args[1])["model"], "sarvam-translate:v1")
        self.assertEqual(data["translated_text"], "नमस्ते")

    def test_translate_rejects_invalid_input(self):
        for payload in [
            {"text": " ", "source": "en", "target": "hi"},
            {"text": "Hello", "source": "en", "target": "es"},
            {"text": "x" * 1001, "source": "en", "target": "hi"},
            {"text": "Hello", "source": "en", "target": "hi", "model": "other"},
        ]:
            with self.assertRaises(ValueError):
                server.dispatch("/api/translate", payload)
        self.request.assert_not_called()

    def test_detect_language_maps_supported_codes(self):
        self.request.return_value = {"language_code": "ml-IN", "script_code": "Mlym"}
        data = server.dispatch("/api/detect-language", {"text": "ആദ്യം എന്ത് പരിശോധിക്കണം?"})
        path, body, mime = self.request.call_args.args
        self.assertEqual(path, "text-lid")
        self.assertEqual(json.loads(body), {"input": "ആദ്യം എന്ത് പരിശോധിക്കണം?"})
        self.assertEqual(data["lang"], "ml")
        self.assertTrue(data["supported"])

    def test_detect_language_unknown_code_is_unsupported(self):
        self.request.return_value = {"language_code": "od-IN", "script_code": "Orya"}
        data = server.dispatch("/detect-language", {"text": "ନମସ୍କାର"})
        self.assertIsNone(data["lang"])
        self.assertFalse(data["supported"])

    def test_dictate_calls_saaras_and_legacy_translate(self):
        self.request.side_effect = [
            {"transcript": "httpx मॉड्यूल नहीं मिला", "language_code": "hi-IN"},
            {"transcript": "The httpx module was not found", "language_code": "hi-IN"},
            {"transcript": "The httpx module was not found", "language_code": "hi-IN"},
        ]
        data = server.dispatch("/api/dictate", {"audio": AUDIO, "lang": "hi", "log": LOG})
        paths = [call.args[0] for call in self.request.call_args_list]
        self.assertEqual(paths, ["speech-to-text", "speech-to-text", "speech-to-text-translate"])
        first = self.request.call_args_list[0].args[1]
        second = self.request.call_args_list[1].args[1]
        third = self.request.call_args_list[2].args[1]
        self.assertIn(b"saaras:v4", first)
        self.assertIn(b"transcribe", first)
        self.assertIn(b"saaras:v4", second)
        self.assertIn(b"translate", second)
        self.assertIn(b"saaras:v3", third)
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["line"], 2)
        self.assertIn("httpx", data["note"])
        self.assertIn("Line 2", data["note"])
        self.assertIn("httpx", data["english"])

    def test_dictate_keeps_saaras_result_when_legacy_translate_fails(self):
        self.request.side_effect = [
            {"transcript": "httpx मॉड्यूल नहीं मिला", "language_code": "hi-IN"},
            {"transcript": "The httpx module was not found", "language_code": "hi-IN"},
            server.VoiceError("service"),
        ]
        data = server.dispatch("/api/dictate", {"audio": AUDIO, "lang": "hi", "log": LOG})
        self.assertEqual(data["english"], "The httpx module was not found")
        self.assertIsNone(data["legacy_english"])
        self.assertIn("httpx", data["note"])

    def test_apostrophes_are_not_treated_as_technical_tokens(self):
        from copybook import SCRIPTS
        masked, held = server.protect_tokens(SCRIPTS["python"]["en"])
        self.assertIn("couldn't", masked)
        self.assertIn("project's", masked)
        self.assertEqual(held, ["httpx", "httpx"])

    def test_analyze_text_log_locally(self):
        data = server.dispatch("/api/analyze-document", {
            "filename": "build.log", "content": LOG, "encoding": "text", "lang": "en"
        })
        self.request.assert_not_called()
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["line"], 2)
        self.assertEqual(data["source"], "local")
        self.assertEqual(data["privacy"], "local")

    def test_analyze_json_report_locally(self):
        content = json.dumps({"log": LOG})
        data = server.dispatch("/analyze-document", {
            "filename": "report.json", "content": content, "encoding": "text", "lang": "bn"
        })
        self.request.assert_not_called()
        self.assertEqual(data["kind"], "python")
        self.assertIn("httpx", data["scripts"]["bn"])

    def test_pdf_without_key_stays_local(self):
        pdf = base64.b64encode(b"%PDF-1.4\n%EOF").decode()
        with patch("server.api_key", side_effect=server.VoiceError("setup")):
            data = server.dispatch("/api/analyze-document", {
                "filename": "report.pdf", "content": pdf, "encoding": "base64", "lang": "en"
            })
        self.request.assert_not_called()
        self.assertEqual(data["source"], "fallback")
        self.assertIn("stayed on this device", data["notice"])

    def test_pdf_with_key_uses_document_ai(self):
        pdf = base64.b64encode(b"%PDF-1.4\nModuleNotFoundError: No module named 'httpx'\n").decode()
        self.request.side_effect = [
            {"job_id": "job-1", "status": "pending"},
            {"job_id": "job-1", "status": "completed"},
            {"documents": [{"pages": [{"blocks": [
                {"text": "ModuleNotFoundError: No module named 'httpx'", "reading_order": 1}
            ]}]}]},
        ]
        with patch("server.api_key", return_value="test-key"), patch.dict(os.environ, {"DOC_AI_POLL_SECONDS": "0"}):
            data = server.dispatch("/api/analyze-document", {
                "filename": "report.pdf", "content": pdf, "encoding": "base64", "lang": "en"
            })
        paths = [call.args[0] for call in self.request.call_args_list]
        self.assertEqual(paths[0], "doc-ai/v1/job/parse")
        self.assertEqual(paths[1], "doc-ai/v1/job/job-1/status")
        self.assertEqual(paths[2], "doc-ai/v1/job/job-1/results")
        self.assertEqual(self.request.call_args_list[1].kwargs.get("method") or self.request.call_args_list[1].args[3], "GET")
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["source"], "document-ai")
        self.assertEqual(data["privacy"], "document-ai")

    def test_copybook_json_matches_python(self):
        exported = json.loads(Path("public/copybook.json").read_text())
        self.assertEqual(exported, public_copy())
        self.assertEqual(set(exported["scripts"]["python"]), set(LANGUAGES))


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name)
        (self.config / "key").write_text("test-key")
        patcher = patch("server.CONFIG", self.config)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_settings(self, payload):
        (self.config / "settings.json").write_text(json.dumps(payload))

    def test_legacy_three_language_settings_still_load(self):
        self.write_settings({"model": "bulbul:v3", "voices": {"en": "shubh", "mr": "shubh", "hi": "shubh"}})
        key, data = server.settings()
        self.assertEqual(key, "test-key")
        self.assertEqual(set(data["voices"]), set(LANGUAGES))
        self.assertEqual(data["voices"]["ta"], "shubh")
        self.assertEqual(data["voices"]["en"], "shubh")

    def test_v4_flash_default_speaker_fallback(self):
        self.write_settings({"model": "bulbul:v4-flash", "voices": {"en": "shubh_enhi_ads", "mr": "shubh_enhi_ads", "hi": "shubh_enhi_ads"}})
        _, data = server.settings()
        self.assertEqual(data["voices"]["kn"], "shubh_enhi_ads")

    def test_explicit_default_speaker(self):
        self.write_settings({
            "model": "custom-tts",
            "default_speaker": "studio",
            "voices": {"en": "english", "mr": "marathi", "hi": "hindi"},
        })
        _, data = server.settings()
        self.assertEqual(data["voices"]["gu"], "studio")
        self.assertEqual(data["voices"]["mr"], "marathi")


class StaticFallbackTests(unittest.TestCase):
    def test_static_assets_describe_offline_mode(self):
        app = Path("public/app.js").read_text()
        html = Path("public/index.html").read_text()
        status = json.loads(Path("public/status.json").read_text())
        self.assertFalse(status["live"])
        self.assertIn("diagnoseLocal", app)
        self.assertIn("status.json", app)
        self.assertIn("/api/status", app)
        self.assertIn("Static demo", app)
        self.assertIn("copybook.json", app)
        self.assertIn("indic.json", app)
        self.assertIn("LINE_SPLIT", app)
        self.assertIn("scriptLang", app)
        self.assertIn("abortDictate", app)
        self.assertIn("dictateSession", app)
        self.assertIn("session !== dictateSession", app)
        self.assertNotIn("dictateAborted = false;\n    $('dictateRecord')", app)
        self.assertIn("Dictate incident note", html)
        self.assertIn("Auto-detect language", html)
        self.assertIn('id="detect" type="button" disabled', html)
        self.assertIn('id="dictateRecord" type="button" disabled', html)
        self.assertTrue(Path("public/replay.html").is_file())
        for code in LANGUAGES:
            self.assertIn(code, app)
        self.assertNotIn("api.sarvam.ai", app)

    def test_root_entry_and_vercel_config_exist(self):
        self.assertTrue(Path("index.html").is_file())
        vercel = json.loads(Path("vercel.json").read_text())
        destinations = {item["source"]: item["destination"] for item in vercel["rewrites"]}
        self.assertEqual(destinations["/api/(.*)"], "/api/index")
        self.assertEqual(destinations["/"], "/public/index.html")
        self.assertNotIn("redirects", vercel)
        self.assertTrue(Path(".github/workflows/ci.yml").is_file())
