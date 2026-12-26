import json
import subprocess
import sys
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

import gateway
import server
from copybook import SCRIPTS
from rules import diagnose

GHA_LOG = "\n".join([
    "2026-12-25T02:07:14.1234567Z ##[group]Run python -m pytest tests/test_checkout.py",
    "2026-12-25T02:07:15.0000000Z tests/test_checkout.py",
    "2026-12-25T02:07:16.0000000Z ##[error]ModuleNotFoundError: No module named 'httpx'",
    "2026-12-25T02:07:16.1000000Z ##[error]Process completed with exit code 1.",
])
SECRET_LOG = "\n".join([
    "Authorization: Bearer sk_test_sentinel_999",
    "github token ghp_sentinel1234567890",
    "DATABASE_URL=https://user:p@ss@db.internal/app",
    "ModuleNotFoundError: No module named 'httpx'",
])
MODELS = [
    "sarvam-105b-conversations",
    "saaras:v4",
    "bulbul:v3",
    "mayura:v1",
    "sarvam-m",
]


class Wave6DiagnoseAndCoworkTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.managed_agents_status", return_value={
            "managed_agents_connected": False, "managed_agents_count": 0, "managed_agents_mode": "offline"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_github_actions_timestamped_log_diagnoses_python(self):
        kind, line = diagnose(GHA_LOG)
        self.assertEqual(kind, "python")
        self.assertEqual(line, 3)
        data = server.dispatch("/api/diagnose", {"log": GHA_LOG, "lang": "hi-IN"})
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["line"], 3)
        self.assertIn("httpx", data["scripts"]["hi"])
        self.assertIn("latency_ms", data)
        self.assertEqual(data["telemetry"]["mode"], "OFFLINE")
        self.assertEqual(data["model"], "local-rules")

    def test_keyed_diagnose_stays_local_and_does_not_call_mayura(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            data = server.dispatch("/api/diagnose", {"log": GHA_LOG, "lang": "hi-IN"})
        request.assert_not_called()
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["model"], "local-rules")
        self.assertIn("httpx", data["script"])

    def test_live_cowork_succeeds_on_timestamped_gha_log(self):
        seen = {}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            seen.setdefault("timeouts", []).append(timeout)
            if path == "v2/chat/completions":
                payload = json.loads(body)
                seen["model"] = payload["model"]
                seen["system"] = payload["messages"][0]["content"]
                return {"choices": [{"message": {"content": (
                    "```json\n"
                    + json.dumps({
                        "handoff_summary": "Python could not import httpx. Compare the installer.",
                        "escalation_notes": "Escalate to Asha if httpx is still missing.",
                        "checklist": [{
                            "owner": "Asha",
                            "action": "Confirm the failing step installs httpx.",
                            "command": "python -m pip show httpx",
                            "priority": "P1",
                        }],
                    })
                    + "\n```"
                )}}]}
            if path == "translate":
                payload = json.loads(body)
                self.assertEqual(payload["model"], "mayura:v1")
                self.assertNotIn("TKN", payload["input"])
                return {"translated_text": payload["input"].replace(
                    "Python could not import", "पायथन इम्पोर्ट नहीं कर सका"
                ).replace(
                    "Escalate to Asha if", "अगर समस्या बनी रहे तो Asha को एस्केलेट करें"
                ), "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.dispatch("/api/cowork", {
                "log": GHA_LOG, "lang": "hi-IN", "owner": "Asha",
                "severity": "high", "collaborators": ["Ravi"],
            })
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["kind"], "python")
        self.assertIn("httpx", data["evidence_line"])
        self.assertNotIn("##[error]", data["evidence_line"])
        self.assertIn("httpx", data["handoff_summary"])
        self.assertEqual(seen["model"], "sarvam-105b-conversations")
        self.assertTrue(all(timeout <= server.COWORK_TOTAL_TIMEOUT for timeout in seen["timeouts"]))
        self.assertGreaterEqual(max(seen["timeouts"]), 10)
        self.assertEqual(data["telemetry"]["mode"], "LIVE")
        self.assertIn("latency_ms", data)

    def test_cowork_retries_unparsed_json_then_succeeds(self):
        calls = {"n": 0}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                calls["n"] += 1
                if calls["n"] == 1:
                    return {"choices": [{"message": {"content": "not-json"}}]}
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Keep httpx searchable and compare the installer.",
                    "escalation_notes": "Escalate to on-call if httpx is still missing.",
                })}}]}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.cowork_incident(GHA_LOG, "en", "on-call", "high", [])
        self.assertEqual(calls["n"], 2)
        self.assertEqual(data["mode"], "live")
        self.assertIn("httpx", data["handoff_summary"])

    def test_parse_cowork_json_strips_fences_and_prose(self):
        parsed = server.parse_cowork_json(
            "Here is the workspace:\n```json\n"
            '{"handoff_summary":"Keep httpx searchable.","escalation_notes":"Escalate if needed."}\n'
            "```\n"
        )
        self.assertEqual(parsed["handoff_summary"], "Keep httpx searchable.")


class Wave6StressHarnessTests(unittest.TestCase):
    def test_offline_stress_test_defaults_to_hindi_and_passes(self):
        with patch("server.keyed", return_value=False), patch("server.request_json") as request:
            data = server.dispatch("/api/stress-test", {})
        request.assert_not_called()
        self.assertEqual(data["lang"], "hi")
        self.assertEqual(data["language_code"], "hi-IN")
        self.assertEqual(data["mode"], "offline")
        self.assertTrue(data["passed"])
        self.assertEqual(len(data["probes"]), 3)
        ident, secret, coverage = data["probes"]
        self.assertEqual(ident["id"], "identifier_preservation")
        self.assertTrue(ident["passed"])
        self.assertIn("httpx", ident["output"])
        self.assertNotIn("TKN", ident["output"])
        self.assertNotIn("टी.के.एन.", ident["output"])
        self.assertIn("latency_ms", ident)
        self.assertEqual(secret["survivor_count"], 0)
        self.assertFalse(secret["external_call"])
        self.assertTrue(secret["passed"])
        self.assertEqual(coverage["score"], "251/251")
        self.assertEqual(coverage["models"], MODELS)
        self.assertEqual(data["models"], MODELS)
        self.assertEqual(data["telemetry"]["mode"], "OFFLINE")

    def test_secret_probe_redacts_sentinels_before_any_external_call(self):
        with patch("server.request_json") as request:
            probe = server.secret_redaction_probe()
        request.assert_not_called()
        self.assertEqual(probe["survivors"], [])
        cleaned = server.redact_secrets(SECRET_LOG)
        for sentinel in server.STRESS_SENTINELS:
            self.assertNotIn(sentinel, cleaned)
        cowork = server.redact_cowork_evidence(SECRET_LOG)
        for sentinel in server.STRESS_SENTINELS:
            self.assertNotIn(sentinel, cowork)

    def test_live_identifier_probe_uses_mayura_and_keeps_httpx(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "translate":
                payload = json.loads(body)
                self.assertEqual(payload["model"], "mayura:v1")
                self.assertNotIn("httpx", payload["input"])
                self.assertNotIn("TKN", payload["input"])
                return {"translated_text": "सीआई tests/test_checkout.py में विफल रहा। मॉड्यूल नहीं मिला।",
                        "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.dispatch("/api/stress-test", {"lang": "hi-IN"})
        ident = data["probes"][0]
        self.assertEqual(ident["mode"], "live")
        self.assertEqual(ident["model"], "mayura:v1")
        self.assertTrue(ident["passed"])
        self.assertIn("httpx", ident["output"])
        self.assertNotIn("TKN", ident["output"])
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["telemetry"]["mode"], "LIVE")

    def test_stress_test_rejects_unknown_fields_and_bad_lang(self):
        with self.assertRaises(ValueError) as extra:
            server.dispatch("/api/stress-test", {"lang": "hi", "extra": True})
        self.assertIn("stress-test accepts", str(extra.exception))
        with self.assertRaises(ValueError) as bad:
            server.dispatch("/stress-test", {"lang": "es"})
        self.assertIn("hi or hi-IN", str(bad.exception))

    def test_document_ai_alias_matches_analyze_document(self):
        payload = {"filename": "build.log", "content": GHA_LOG, "encoding": "text", "lang": "en"}
        alias = server.dispatch("/api/document-ai", payload)
        direct = server.dispatch("/api/analyze-document", payload)
        self.assertEqual(alias["kind"], "python")
        self.assertEqual(alias["kind"], direct["kind"])
        self.assertEqual(alias["line"], direct["line"])


class Wave6HandlerTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_rate_limit()
        self.addCleanup(gateway.reset_rate_limit)
        self.api = server.ThreadingHTTPServer(("127.0.0.1", 0), gateway.GatewayHandler)
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        self.addCleanup(self.api.server_close)
        self.addCleanup(self.api.shutdown)
        self.local = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.local.serve_forever, daemon=True).start()
        self.addCleanup(self.local.server_close)
        self.addCleanup(self.local.shutdown)

    def request(self, httpd, method, path, body=None, host=None):
        conn = HTTPConnection(*httpd.server_address)
        payload = None if body is None else json.dumps(body).encode()
        headers = {"Host": host or f"127.0.0.1:{httpd.server_address[1]}"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(payload))
            headers["Origin"] = "http://" + headers["Host"]
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        return response.status, raw

    def test_stress_test_http_offline(self):
        with patch("server.keyed", return_value=False):
            status, raw = self.request(self.api, "POST", "/api/stress-test", {"lang": "hi-IN"})
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertTrue(data["passed"])
        self.assertEqual(data["probes"][2]["score"], "251/251")
        status, raw = self.request(
            self.local, "POST", "/api/stress-test", {}, host=f"127.0.0.1:{server.PORT}"
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(raw)["passed"])

    def test_document_ai_http_alias(self):
        status, raw = self.request(self.api, "POST", "/api/document-ai", {
            "filename": "job.log", "content": GHA_LOG, "encoding": "text", "lang": "hi",
        })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["kind"], "python")

    def test_payload_limit_includes_document_ai(self):
        self.assertEqual(gateway.payload_limit("/api/document-ai"), 2700000)
        self.assertEqual(gateway.payload_limit("/api/stress-test"), 65536)


class Wave6UiTests(unittest.TestCase):
    def test_html_mirrors_stress_drop_and_telemetry(self):
        html = (ROOT / "public" / "index.html").read_text()
        root = (ROOT / "index.html").read_text()
        css = (ROOT / "public" / "style.css").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        readme = (ROOT / "README.md").read_text()
        for source in (html, root):
            self.assertIn("Beta-Tester Stress Harness", source)
            self.assertIn("Run 3-Probe Stress Test", source)
            self.assertIn('id="runStressTest"', source)
            self.assertIn('id="stressPills"', source)
            self.assertIn('id="stressSnippet"', source)
            self.assertIn('id="logDrop"', source)
            self.assertIn('id="diagnoseTelemetry"', source)
            self.assertIn('id="coworkTelemetry"', source)
            self.assertIn('id="stressTelemetry"', source)
            self.assertIn('id="modeBadge"', source)
            self.assertIn('id="runCowork"', source)
        self.assertIn("mountWave6", app)
        self.assertIn("/api/stress-test", app)
        self.assertIn("/api/document-ai", app)
        self.assertIn("/api/diagnose", app)
        self.assertIn("analyzeDroppedFile", app)
        self.assertIn("showTelemetry", app)
        self.assertIn("cleanLogLine", app)
        self.assertIn(".drop-zone.dragover", css)
        self.assertIn(".telemetry", css)
        self.assertIn("#stressHarness", css)
        self.assertIn("90-Second Judge Walkthrough", readme)
        self.assertIn("Beta Testers Track Field Notes", readme)
        self.assertIn("टी.के.एन.", readme)
        self.assertIn("```mermaid", readme)
        self.assertIn("3-command quickstart", readme)
        self.assertIn("https://actions-nurse-voice.vercel.app/", readme)
        public_body = html.split("<body>", 1)[1]
        root_body = root.split("<body>", 1)[1]
        self.assertEqual(public_body, root_body)

    def test_frontend_syntax_and_wave6_script(self):
        checked = subprocess.run(
            ["node", "--check", "public/app.js"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        script = subprocess.run(
            ["node", "tests/wave6_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("wave6 frontend checks passed", script.stdout)
        wave5 = subprocess.run(
            ["node", "tests/wave5_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(wave5.returncode, 0, wave5.stdout + wave5.stderr)
