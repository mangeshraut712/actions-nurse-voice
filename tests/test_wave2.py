import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from copybook import LANGUAGES
from indic import local_transliterate
from triage import content_brief, prism_plan

LOG = "Run pytest\nModuleNotFoundError: No module named 'httpx'\nProcess completed with exit code 2."
AUDIO = base64.b64encode(b"RIFF0000WAVE" + bytes(50)).decode()


class TransliterationTests(unittest.TestCase):
    def test_local_transliteration_preserves_identifiers(self):
        data = local_transliterate("पायथन को मॉड्यूल httpx नहीं मिला। TS2305", "hi", "en")
        self.assertIn("httpx", data["transliterated_text"])
        self.assertIn("TS2305", data["transliterated_text"])
        self.assertEqual(data["mode"], "local")
        self.assertTrue(data["transliterated_text"].isascii() or "httpx" in data["transliterated_text"])

    def test_dispatch_uses_local_mode_without_key(self):
        with patch("server.keyed", return_value=False):
            data = server.dispatch("/api/transliterate", {
                "text": "மொடியூல் httpx இல்லை", "source": "ta", "target": "en"
            })
        self.assertEqual(data["mode"], "local")
        self.assertIn("httpx", data["transliterated_text"])

    def test_live_transliterate_calls_official_endpoint(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            request.return_value = {"transliterated_text": "module missing", "source_language_code": "hi-IN"}
            data = server.dispatch("/transliterate", {
                "text": "मॉड्यूल httpx नहीं मिला", "source": "hi", "target": "en"
            })
        payloads = [json.loads(call.args[1]) for call in request.call_args_list]
        self.assertTrue(payloads)
        self.assertEqual(request.call_args.args[0], "transliterate")
        self.assertEqual(request.call_args.args[2], "application/json")
        self.assertTrue(all(item["source_language_code"] == "hi-IN" for item in payloads))
        self.assertTrue(all(item["target_language_code"] == "en-IN" for item in payloads))
        joined = " ".join(item["input"] for item in payloads)
        self.assertNotIn("TKN", joined)
        self.assertNotIn("httpx", joined)
        self.assertIn("httpx", data["transliterated_text"])
        self.assertNotRegex(data["transliterated_text"], r"TKN\d+TKN")
        self.assertEqual(data["mode"], "sarvam")

    def test_latin_target_keeps_identifier_positions(self):
        data = local_transliterate("Check httpx before TS2305", "en", "hi")
        self.assertIn("httpx", data["transliterated_text"])
        self.assertLess(data["transliterated_text"].index("httpx"), data["transliterated_text"].index("TS2305"))
        self.assertFalse(data["transliterated_text"].endswith("httpx TS2305"))

    def test_paths_with_snake_or_camel_segments_stay_intact(self):
        data = local_transliterate(
            "Check node_modules/typescript and my_module/config before fetchUser/index.ts",
            "en", "hi",
        )
        for token in ("node_modules/typescript", "my_module/config", "fetchUser/index.ts"):
            self.assertIn(token, data["transliterated_text"])
        self.assertEqual(
            data["preserved"],
            ["node_modules/typescript", "my_module/config", "fetchUser/index.ts"],
        )

    def test_live_transliterate_falls_back_when_sarvam_fails(self):
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=server.VoiceError("balance")):
            data = server.dispatch("/api/transliterate", {
                "text": "मॉड्यूल httpx नहीं मिला TS2305", "source": "hi", "target": "en"
            })
        self.assertEqual(data["mode"], "local")
        self.assertIn("httpx", data["transliterated_text"])
        self.assertIn("TS2305", data["transliterated_text"])

    def test_rejects_invalid_transliteration(self):
        for payload in [
            {"text": " ", "source": "hi", "target": "en"},
            {"text": "hello", "source": "es", "target": "en"},
            {"text": "x" * 1001, "source": "en", "target": "hi"},
        ]:
            with self.assertRaises(ValueError):
                server.dispatch("/api/transliterate", payload)


class DocumentTranslationTests(unittest.TestCase):
    def test_local_document_translation_without_key(self):
        with patch("server.keyed", return_value=False), patch("server.request_json") as request:
            data = server.dispatch("/api/translate-document", {
                "filename": "incident.txt",
                "content": "ModuleNotFoundError: No module named 'httpx'",
                "source": "en",
                "target": "ta",
            })
        request.assert_not_called()
        self.assertEqual(data["mode"], "local")
        self.assertEqual(data["privacy"], "local")
        self.assertIn("httpx", data["translated_text"])
        self.assertNotEqual(data["translated_text"], "ModuleNotFoundError: No module named 'httpx'")

    def test_live_document_translation_job_flow(self):
        responses = [
            {"job_id": "job-9", "upload_url": "https://api.sarvam.ai/translate/document/uploads/job-9"},
            {},
            {"job_state": "Completed", "translations": [{"target_language_code": "hi-IN", "state": "Completed"}]},
            {"export_state": "Pending"},
            {"export_state": "Completed", "download_url": "https://api.sarvam.ai/translate/document/exports/job-9/hi-IN"},
        ]
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=responses) as request, \
                patch("server.request_bytes", side_effect=[b"", "मॉड्यूल httpx गायब है".encode()]) as raw, \
                patch.dict("os.environ", {"DOC_AI_POLL_SECONDS": "0"}):
            data = server.dispatch("/translate-document", {
                "filename": "incident.txt",
                "content": "Missing module httpx",
                "source": "en",
                "target": "hi",
            })
        paths = [call.args[0] for call in request.call_args_list]
        self.assertEqual(paths[0], "translate/document/jobs")
        self.assertEqual(paths[1], "translate/document/jobs/job-9/start")
        self.assertIn("translate/document/jobs/job-9/live-status", paths)
        self.assertTrue(any(path.startswith("translate/document/jobs/job-9/export") for path in paths))
        self.assertEqual(raw.call_args_list[0].kwargs.get("method") or raw.call_args_list[0].args[3], "PUT")
        self.assertEqual(data["mode"], "document-translation")
        self.assertIn("httpx", data["translated_text"])
        self.assertEqual(data["job_id"], "job-9")

    def test_live_document_translation_falls_back_on_provider_error(self):
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=server.VoiceError("balance")):
            data = server.dispatch("/api/translate-document", {
                "filename": "incident.txt", "content": "Missing module httpx",
                "source": "en", "target": "hi"
            })
        self.assertEqual(data["mode"], "local")
        self.assertIn("httpx", data["translated_text"])


class VoiceAgentTests(unittest.TestCase):
    def setUp(self):
        server.agent_sessions.clear()
        server.cancelled_sessions.clear()
        self.addCleanup(server.agent_sessions.clear)
        self.addCleanup(server.cancelled_sessions.clear)

    def test_offline_turn_keeps_history_and_next_checks(self):
        with patch("server.keyed", return_value=False):
            first = server.dispatch("/api/voice-agent/turn", {
                "lang": "ta", "kind": "python", "question": "What should I check first?"
            })
            second = server.dispatch("/api/voice-agent/turn", {
                "lang": "ta", "kind": "python", "question": "How do I verify the fix?",
                "session": first["session"]
            })
        self.assertEqual(first["mode"], "offline")
        self.assertIn("httpx", first["answer"])
        self.assertTrue(first["next_checks"])
        self.assertEqual(second["turns"], 2)
        self.assertTrue(second["session"])
        self.assertIsNone(first["audio"])

    def test_cancel_and_barge_in(self):
        with patch("server.keyed", return_value=False):
            first = server.dispatch("/voice-agent/turn", {
                "lang": "en", "kind": "disk", "question": "What now?"
            })
            cancelled = server.dispatch("/voice-agent/turn", {
                "lang": "en", "cancel": True, "session": first["session"]
            })
        self.assertTrue(cancelled["cancelled"])
        with self.assertRaisesRegex(server.VoiceError, "cancelled"):
            server.dispatch("/voice-agent/turn", {
                "lang": "en", "kind": "disk", "question": "Again?", "session": first["session"]
            })

    def test_live_turn_chains_stt_chat_and_optional_tts(self):
        with patch("server.keyed", return_value=True), patch("server.transcribe", return_value={"text": "What first?"}) as stt, \
                patch("server.request_json") as request, patch("server.speak_if_ready", return_value="UklGRg==") as speak:
            request.return_value = {"choices": [{"message": {"content": json.dumps({
                "answer": "Check whether httpx is installed.",
                "next_checks": ["Compare the interpreter", "Search for httpx"]
            })}}]}
            data = server.dispatch("/api/voice-agent/turn", {
                "lang": "en", "kind": "python", "audio": AUDIO
            })
        stt.assert_called_once()
        self.assertEqual(request.call_args.args[0], "v2/chat/completions")
        self.assertEqual(json.loads(request.call_args.args[1])["model"], "sarvam-105b-conversations")
        speak.assert_called_once()
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["transcript"], "What first?")
        self.assertTrue(data["autoplay"])
        self.assertIn("httpx", data["answer"])

    def test_live_turn_falls_back_when_chat_fails(self):
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=server.VoiceError("balance")):
            data = server.dispatch("/api/voice-agent/turn", {
                "lang": "en", "kind": "python", "question": "What should I check first?"
            })
        self.assertEqual(data["mode"], "offline")
        self.assertIn("httpx", data["answer"])
        self.assertTrue(data["next_checks"])


class StudioAndPrismTests(unittest.TestCase):
    def test_content_studio_all_languages(self):
        for lang in LANGUAGES:
            brief = content_brief("typescript", lang, "error TS2305: missing export", 3, "coach")
            self.assertIn("TS2305", brief["markdown"])
            self.assertTrue(brief["filename"].endswith(f"{lang}.md"))
            data = server.dispatch("/api/content-studio/brief", {
                "kind": "typescript", "lang": lang, "evidence": "error TS2305: missing export",
                "line": 3, "persona": "direct", "speak": False
            })
            self.assertEqual(data["lang"], lang)
            self.assertIn("TS2305", data["pr_comment"])

    def test_prism_correlates_log_and_report(self):
        plan = prism_plan(LOG, LOG, "ml")
        self.assertEqual(plan["root_cause_category"], "missing-python-module")
        self.assertGreaterEqual(plan["confidence"], 0.9)
        self.assertIn("httpx", plan["evidence_line"])
        data = server.dispatch("/api/prism/diagnose", {"log": LOG, "report": LOG, "lang": "bn"})
        self.assertEqual(data["kind"], "python")
        self.assertTrue(data["verification_commands"])
        self.assertTrue(data["rollback_safety_checks"])
        self.assertIn("httpx", data["briefing"])

    def test_prism_accepts_briefing_json_key(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            request.return_value = {"choices": [{"message": {"content": json.dumps({
                "briefing": "httpx मॉड्यूल तपासा.",
                "next_checks": ["Compare the interpreter"]
            })}}]}
            data = server.dispatch("/api/prism/diagnose", {
                "log": LOG, "lang": "mr"
            })
        self.assertEqual(data["mode"], "live")
        self.assertIn("httpx", data["briefing"])

    def test_document_restore_keeps_line_breaks(self):
        restored = server.indic_restore("line one TKN0TKN\nline two", ["httpx"], collapse=False)
        self.assertEqual(restored, "line one httpx\nline two")

    def test_prism_rejects_empty_log(self):
        with self.assertRaises(ValueError):
            server.dispatch("/prism/diagnose", {"log": " ", "lang": "en"})


class DocumentAiAlignmentTests(unittest.TestCase):
    def test_parse_job_uses_official_model_and_idempotency(self):
        pdf = base64.b64encode(b"%PDF-1.4\nModuleNotFoundError: No module named 'httpx'\n").decode()
        with patch("server.api_key", return_value="test-key"), patch("server.request_json") as request, \
                patch.dict("os.environ", {"DOC_AI_POLL_SECONDS": "0"}):
            request.side_effect = [
                {"job_id": "job-1", "status": "pending"},
                {"job_id": "job-1", "status": "completed"},
                {"documents": [{"pages": [{"blocks": [
                    {"text": "ModuleNotFoundError: No module named 'httpx'", "reading_order": 1}
                ]}]}]},
            ]
            data = server.dispatch("/api/analyze-document", {
                "filename": "report.pdf", "content": pdf, "encoding": "base64", "lang": "en"
            })
        first = request.call_args_list[0]
        self.assertEqual(first.args[0], "doc-ai/v1/job/parse")
        self.assertIn(b"sarvam-vision-v1", first.args[1])
        self.assertIn("Idempotency-Key", first.kwargs.get("extra_headers") or {})
        self.assertEqual(data["source"], "document-ai")

    def test_markdown_report_is_diagnosed_locally(self):
        data = server.dispatch("/api/analyze-document", {
            "filename": "report.md",
            "content": "ModuleNotFoundError: No module named 'httpx'",
            "encoding": "text",
            "lang": "en",
        })
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["source"], "local")


class EvalHarnessTests(unittest.TestCase):
    def test_offline_eval_passes_completely(self):
        result = subprocess.run(
            [sys.executable, "evals/run_eval.py", "--offline"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("checks passed in offline mode", result.stdout)
        self.assertIn("| en |", result.stdout)
        self.assertIn("| pa |", result.stdout)


class Wave2UiTests(unittest.TestCase):
    def test_ui_and_hosting_files(self):
        html = Path("public/index.html").read_text()
        root = Path("index.html").read_text()
        app = Path("public/app.js").read_text()
        vercel = json.loads(Path("vercel.json").read_text())
        for token in ["Hands-free CI triage", "Content Studio", "Sarvam Prism",
                      "Transliterate identifiers", "Document translation"]:
            self.assertIn(token, html)
            self.assertIn(token, root)
        self.assertIn("/api/voice-agent/turn", app)
        self.assertIn("/api/content-studio/brief", app)
        self.assertIn("/api/prism/diagnose", app)
        self.assertIn("/api/transliterate", app)
        self.assertIn("localIndicToLatin", app)
        self.assertIn("localDocumentConvert", app)
        self.assertIn("[A-Za-z_][\\w]*[A-Z][\\w]*", app)
        self.assertIn("[a-z]+(?:_[a-z0-9]+)+", app)
        self.assertIn("(?:[\\w.-]+\\/)+[\\w.-]+", app)
        self.assertIn("(?:\\.\\/|\\.\\.\\/|\\/)?", app)
        self.assertIn("indic.json", app)
        self.assertNotIn("[^\\x00-\\x7F]", app)
        tables = json.loads(Path("public/indic.json").read_text())
        self.assertEqual(tables["hi"]["matras"]["ॉ"], "o")
        self.assertIn("mr", tables)
        self.assertIn("public/style.css", root)
        self.assertIn(".md", Path("public/index.html").read_text())
        self.assertIn("evals/", Path("Dockerfile").read_text())
        destinations = {item["destination"] for item in vercel["rewrites"]}
        self.assertIn("/public/index.html", destinations)
        self.assertNotIn("redirects", vercel)
        self.assertNotIn("/public/index.html", json.dumps(vercel.get("redirects", [])))

    def test_static_fallback_matches_server_conversion(self):
        result = subprocess.run(
            ["node", "tests/static_fallback.mjs"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("static fallback checks passed", result.stdout)
