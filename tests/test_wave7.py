import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

import server
from indic import placeholder_leaked, split_translate_tokens

GHA_LOG = "\n".join([
    "2026-12-26T01:10:00.123Z ##[group]Run pytest",
    "2026-12-26T01:10:01.000Z tests/test_app.py",
    "2026-12-26T01:10:02.000Z ##[error]ModuleNotFoundError: No module named 'httpx'",
    "2026-12-26T01:10:02.100Z ##[error]Process completed with exit code 1.",
])
HANDOFF = (
    "The CI job failed with a ModuleNotFoundError for httpx, "
    "indicating a missing Python dependency."
)
ESCALATION = "Escalate to on-call if httpx is still missing after checking requirements.txt."
PLACEHOLDERS = ("TKN", "टी.के.एन.", "टीकेएन")
NODE_COMMANDS = ("package.json", "npm ", "npx ", "cat package.json")


def assert_no_placeholders(test, text):
    test.assertFalse(placeholder_leaked(text), text)
    for marker in PLACEHOLDERS:
        test.assertNotIn(marker, text)


class Wave7CoworkReliabilityTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.managed_agents_status", return_value={
            "managed_agents_connected": False, "managed_agents_count": 0, "managed_agents_mode": "offline"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_split_leaves_for_between_python_identifiers(self):
        parts, held = split_translate_tokens(HANDOFF)
        texts = [chunk.strip() for kind, chunk in parts if kind == "text"]
        self.assertIn("httpx", held)
        self.assertIn("ModuleNotFoundError", held)
        self.assertIn("for", texts)

    def test_mayura_glue_word_failure_keeps_translation_alive(self):
        seen = []

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            incoming = payload["input"]
            seen.append(incoming)
            if incoming.strip() == "for":
                raise server.VoiceError("translate")
            return {
                "translated_text": "सीआई जॉब गायब निर्भरता के कारण विफल रहा।",
                "source_language_code": "en-IN",
            }

        with patch("server.request_json", side_effect=fake_request):
            data = server.translate_text(HANDOFF, "en", "hi")
        self.assertIn("for", seen)
        self.assertIn("httpx", data["translated_text"])
        self.assertIn("ModuleNotFoundError", data["translated_text"])
        assert_no_placeholders(self, data["translated_text"])

    def test_live_hindi_cowork_on_timestamped_gha_log(self):
        seen = {"system": "", "translate_inputs": []}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                payload = json.loads(body)
                seen["model"] = payload["model"]
                seen["system"] = payload["messages"][0]["content"]
                return {"choices": [{"message": {"content": (
                    "Here is the workspace:\n```json\n"
                    + json.dumps({
                        "handoff_summary": HANDOFF,
                        "escalation_notes": ESCALATION,
                        "checklist": [
                            {
                                "owner": "Asha",
                                "action": "Inspect the Python dependency files.",
                                "command": "cat package.json",
                                "priority": "P1",
                            },
                            {
                                "owner": "Ravi",
                                "action": "Confirm httpx is installed for pytest.",
                                "command": "python -m pip show httpx",
                                "priority": "P1",
                            },
                        ],
                    })
                    + "\n```\nThanks."
                )}}]}
            if path == "translate":
                payload = json.loads(body)
                seen["translate_inputs"].append(payload["input"])
                self.assertEqual(payload["model"], "mayura:v1")
                self.assertNotIn("TKN", payload["input"])
                self.assertNotIn("httpx", payload["input"])
                if payload["input"].strip() == "for":
                    raise server.VoiceError("translate")
                hindi = {
                    "The CI job failed with a ": "सीआई जॉब विफल रहा क्योंकि ",
                    ", indicating a missing Python dependency.": ", जिससे पायथन निर्भरता गायब दिखती है।",
                    "Escalate to on-call if ": "अगर समस्या बनी रहे तो on-call को एस्केलेट करें ",
                    " is still missing after checking requirements.txt.": " अभी भी गायब है। requirements.txt जाँचें।",
                }
                return {
                    "translated_text": hindi.get(payload["input"], "जाँच जारी रखें " + payload["input"]),
                    "source_language_code": "en-IN",
                }
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.dispatch("/api/cowork", {
                "log": GHA_LOG, "lang": "hi-IN", "owner": "Asha",
                "severity": "high", "collaborators": ["Ravi"],
            })
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["kind"], "python")
        self.assertEqual(seen["model"], "sarvam-105b-conversations")
        self.assertIn("Write every JSON string in English", seen["system"])
        self.assertIn("pyproject.toml", seen["system"])
        self.assertIn("requirements.txt", seen["system"])
        self.assertIn("pip list", seen["system"])
        self.assertIn("Never recommend cat package.json", seen["system"])
        self.assertIn("httpx", data["handoff_summary"])
        self.assertIn("httpx", data["escalation_notes"])
        self.assertNotIn("httpx", "".join(seen["translate_inputs"]))
        assert_no_placeholders(self, data["handoff_summary"])
        assert_no_placeholders(self, data["escalation_notes"])
        assert_no_placeholders(self, data["markdown"])
        commands = " ".join(item["command"] for item in data["checklist"])
        for banned in NODE_COMMANDS:
            self.assertNotIn(banned, commands)
        self.assertTrue(any(token in commands for token in ("pip", "pytest", "python", "requirements", "pyproject")))
        self.assertEqual(data["telemetry"]["mode"], "LIVE")

    def test_mayura_field_failure_keeps_live_english_handoff(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Python could not import httpx. Compare the installer.",
                    "escalation_notes": "Escalate to Asha if httpx is still missing.",
                })}}]}
            if path == "translate":
                raise server.VoiceError("translate")
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.cowork_incident(GHA_LOG, "ta-IN", "Asha", "high", ["Ravi"])
        self.assertEqual(data["mode"], "live")
        self.assertIn("httpx", data["handoff_summary"])
        self.assertIn("httpx", data["escalation_notes"])
        self.assertEqual(data["privacy"], "sarvam")
        self.assertFalse(data["mayura"])
        self.assertNotIn("Mayura Translate", data["notice"])
        self.assertNotIn("mayura:v1", data["telemetry"]["model"])

    def test_glue_rescue_requires_allowlist_and_protected_tokens(self):
        self.assertTrue(server._short_glue_segment("for", alongside_tokens=True))
        self.assertTrue(server._short_glue_segment(" from ", alongside_tokens=True))
        self.assertFalse(server._short_glue_segment("for", alongside_tokens=False))
        self.assertFalse(server._short_glue_segment("ok", alongside_tokens=True))
        self.assertFalse(server._short_glue_segment("your", alongside_tokens=True))
        self.assertFalse(server._short_glue_segment("job", alongside_tokens=True))

        def fail_all(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            raise server.VoiceError("translate")

        with patch("server.request_json", side_effect=fail_all):
            with self.assertRaises(server.VoiceError):
                server.translate_text("ok", "en", "hi")
            with self.assertRaises(server.VoiceError):
                server.translate_text("your", "en", "hi")
            with self.assertRaises(server.VoiceError):
                server.translate_text("for", "en", "hi")

        def fail_short_words(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            incoming = payload["input"].strip().lower()
            if incoming in {"for", "your", "ok", "job"}:
                raise server.VoiceError("translate")
            return {"translated_text": "जाँच जारी रखें", "source_language_code": "en-IN"}

        with patch("server.request_json", side_effect=fail_short_words):
            rescued = server.translate_text(HANDOFF, "en", "hi")
            self.assertIn("for", rescued["translated_text"])
            self.assertIn("httpx", rescued["translated_text"])
            with self.assertRaises(server.VoiceError):
                server.translate_text("your httpx failed", "en", "hi")

    def test_mayura_status_requires_localized_handoff(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Python could not import httpx. Compare the installer.",
                    "escalation_notes": "Escalate to Asha if httpx is still missing.",
                })}}]}
            if path == "translate":
                payload = json.loads(body)
                if "Python could not import" in payload["input"] or "Compare the installer" in payload["input"]:
                    raise server.VoiceError("translate")
                return {
                    "translated_text": "अगर समस्या बनी रहे तो Asha को एस्केलेट करें httpx.",
                    "source_language_code": "en-IN",
                }
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.cowork_incident(GHA_LOG, "hi-IN", "Asha", "high", ["Ravi"])
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["handoff_summary"], "Python could not import httpx. Compare the installer.")
        self.assertFalse(data["mayura"])
        self.assertTrue(data["mayura_live"])
        self.assertNotIn("Mayura Translate for the team handoff", data["notice"])
        self.assertIn("fell back to English", data["notice"])
        self.assertIn("mayura:v1", data["telemetry"]["model"])

    def test_long_failed_segment_still_fails_translation(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            if "missing Python dependency" in payload["input"] or "indicating" in payload["input"]:
                raise server.VoiceError("translate")
            if payload["input"].strip() == "for":
                raise server.VoiceError("translate")
            return {"translated_text": "सीआई जॉब विफल रहा।", "source_language_code": "en-IN"}

        with patch("server.request_json", side_effect=fake_request):
            with self.assertRaises(server.VoiceError):
                server.translate_text(HANDOFF, "en", "hi")

    def test_parse_cowork_json_extracts_balanced_object_from_prose(self):
        parsed = server.parse_cowork_json(
            "Sure.\n```json\n"
            '{"handoff_summary":"Keep httpx searchable.","escalation_notes":"Escalate if needed.",'
            '"checklist":[{"owner":"Asha","action":"Check pip list.","command":"pip list","priority":"P1"}]}'
            "\n```\nUse this next."
        )
        self.assertEqual(parsed["handoff_summary"], "Keep httpx searchable.")
        self.assertEqual(parsed["checklist"][0]["command"], "pip list")

    def test_python_safe_command_replaces_node_manifest_checks(self):
        self.assertEqual(
            server.python_safe_command("python", "cat package.json", "python -m pip show httpx"),
            "python -m pip show httpx",
        )
        self.assertEqual(
            server.python_safe_command("npm", "cat package.json", "npm ci"),
            "cat package.json",
        )


class Wave7UiTests(unittest.TestCase):
    def test_html_mirrors_field_report_and_handoff_export(self):
        html = (ROOT / "public" / "index.html").read_text()
        root = (ROOT / "index.html").read_text()
        css = (ROOT / "public" / "style.css").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        readme = (ROOT / "README.md").read_text()
        for source in (html, root):
            self.assertIn("Beta-Tester Field Report", source)
            self.assertIn('id="telemetryMatrix"', source)
            self.assertIn("Copy Handoff Markdown", source)
            self.assertIn("Download .md", source)
            self.assertIn('id="copyHandoffMarkdown"', source)
            self.assertIn('id="downloadHandoffMd"', source)
            self.assertIn('id="handoffNotice"', source)
            self.assertIn("sarvam-105b-conversations", source)
            self.assertIn("mayura:v1", source)
            self.assertIn("bulbul:v3", source)
            self.assertIn("saaras:v4", source)
            self.assertIn("sarvam-m", source)
            self.assertIn("टी.के.एन.", source)
        self.assertIn("mountWave7", app)
        self.assertIn("recordModelCall", app)
        self.assertIn("diagnosisHandoffMarkdown", app)
        self.assertIn("redactHandoffJson", app)
        self.assertIn("coworkChecklist", app)
        self.assertIn(".telemetry-matrix", css)
        self.assertIn("Beta-Tester Field Report", readme)
        self.assertIn("Copy Handoff Markdown", readme)
        public_body = html.split("<body>", 1)[1]
        root_body = root.split("<body>", 1)[1]
        self.assertEqual(public_body, root_body)

    def test_frontend_syntax_and_wave7_script(self):
        checked = subprocess.run(
            ["node", "--check", "public/app.js"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        script = subprocess.run(
            ["node", "tests/wave7_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("wave7 frontend checks passed", script.stdout)
        wave5 = subprocess.run(
            ["node", "tests/wave5_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(wave5.returncode, 0, wave5.stdout + wave5.stderr)
