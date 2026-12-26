import json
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
from copybook import LANGUAGES, SCRIPTS
from triage import cowork_workspace

LOG = "Run pytest\nERROR collecting tests/test_app.py\nModuleNotFoundError: No module named 'httpx'"
PAYLOAD = {
    "log": LOG,
    "lang": "hi",
    "owner": "Asha",
    "severity": "high",
    "collaborators": ["Ravi", "Meera"],
}
PRODUCTS = [
    "Sarvam 105B",
    "Token Factory",
    "Sarvam Prism",
    "Saaras",
    "Bulbul",
    "Dictate",
    "Mayura / Sarvam Translate",
    "Document AI",
    "Voice Agents",
    "Content Studio",
    "Cowork",
]


OFFLINE_AGENTS = {"managed_agents_connected": False, "managed_agents_count": 0,
                  "managed_agents_mode": "offline"}


class CoworkWorkspaceTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.managed_agents_status", return_value=dict(OFFLINE_AGENTS))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_offline_workspace_assigns_checklist_and_preserves_identifiers(self):
        with patch("server.keyed", return_value=False), patch("server.request_json") as request:
            data = server.dispatch("/api/cowork", PAYLOAD)
        request.assert_not_called()
        self.assertEqual(data["product"], "Cowork")
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["lang"], "hi")
        self.assertEqual(data["owner"], "Asha")
        self.assertEqual(data["severity"], "high")
        self.assertEqual(data["collaborators"], ["Ravi", "Meera"])
        self.assertIn("httpx", data["evidence_line"])
        self.assertIn("httpx", data["handoff_summary"])
        self.assertEqual(data["handoff_summary"], SCRIPTS["python"]["hi"])
        self.assertTrue(data["checklist"])
        first = data["checklist"][0]
        self.assertEqual(first["owner"], "Asha")
        self.assertEqual(first["priority"], "P1")
        self.assertTrue(first["command"])
        self.assertIn("httpx", data["markdown"])
        self.assertEqual(data["brief"]["handoff_summary"], data["handoff_summary"])
        self.assertTrue(data["filename"].endswith("python-hi.md"))
        self.assertTrue(data["escalation_notes"])

    def test_all_ten_languages_return_localized_handoff(self):
        with patch("server.keyed", return_value=False):
            for lang in LANGUAGES:
                with self.subTest(lang=lang):
                    data = server.dispatch("/cowork", {**PAYLOAD, "lang": lang})
                    self.assertEqual(data["lang"], lang)
                    self.assertEqual(data["handoff_summary"], SCRIPTS["python"][lang])
                    self.assertIn("httpx", data["handoff_summary"])
                    self.assertIn("httpx", data["markdown"])
                    if lang != "en":
                        self.assertNotEqual(data["handoff_summary"], SCRIPTS["python"]["en"])

    def test_accepts_bcp47_language_and_text_alias(self):
        with patch("server.keyed", return_value=False):
            data = server.dispatch("/api/cowork", {
                "text": LOG, "lang": "ta-IN", "owner": "on-call",
                "severity": "critical", "collaborators": "Asha, Ravi",
            })
        self.assertEqual(data["lang"], "ta")
        self.assertEqual(data["severity"], "critical")
        self.assertEqual(data["checklist"][0]["priority"], "P0")
        self.assertEqual(data["collaborators"], ["Asha", "Ravi"])
        self.assertIn("httpx", data["handoff_summary"])

    def test_rejects_empty_and_invalid_payloads(self):
        cases = [
            ({}, "log or text"),
            ({"log": " ", "lang": "en"}, "log or text"),
            ({"log": LOG}, "lang must be"),
            ({"log": LOG, "lang": "es"}, "lang must be"),
            ({"log": LOG, "lang": "en", "severity": "urgent"}, "severity must be"),
            ({"log": LOG, "lang": "en", "owner": "x" * 41}, "owner must be"),
            ({"log": LOG, "lang": "en", "collaborators": ["ok"] * 9}, "at most 8"),
            ({"log": LOG, "lang": "en", "extra": True}, "cowork accepts"),
            ({"log": "x" * 12001, "lang": "en"}, "12000"),
        ]
        for payload, fragment in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError) as raised:
                    server.dispatch("/api/cowork", payload)
                self.assertIn(fragment, str(raised.exception))

    def test_live_path_uses_sarvam_105b_and_mayura(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                payload = json.loads(body)
                self.assertEqual(payload["model"], "sarvam-105b-conversations")
                self.assertNotIn("reasoning_effort", payload)
                self.assertNotIn(LOG, payload["messages"][0]["content"])
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Python could not import httpx. Compare the installer and the test interpreter.",
                    "escalation_notes": "Escalate to Asha if httpx is still missing after the first check.",
                    "checklist": [{
                        "owner": "Asha",
                        "action": "Confirm the failing step installs httpx.",
                        "command": "python -m pip show httpx",
                        "priority": "P1",
                    }],
                })}}]}
            if path == "translate":
                payload = json.loads(body)
                self.assertEqual(payload["model"], "mayura:v1")
                self.assertEqual(payload["target_language_code"], "hi-IN")
                self.assertNotIn("TKN", payload["input"])
                self.assertNotIn("httpx", payload["input"])
                return {"translated_text": payload["input"].replace(
                    "Python could not import", "पायथन इम्पोर्ट नहीं कर सका"
                ).replace(
                    "Escalate to Asha if", "अगर समस्या बनी रहे तो Asha को एस्केलेट करें"
                ), "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request) as request:
            data = server.dispatch("/api/cowork", PAYLOAD)
        paths = [call.args[0] for call in request.call_args_list]
        self.assertEqual(paths[0], "v2/chat/completions")
        self.assertGreaterEqual(paths.count("translate"), 2)
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["privacy"], "sarvam")
        self.assertIn("httpx", data["handoff_summary"])
        self.assertIn("httpx", data["markdown"])
        self.assertEqual(data["checklist"][0]["action"], "Confirm the failing step installs httpx.")
        self.assertIn("Sarvam 105B", data["notice"])
        self.assertIn("Mayura", data["notice"])

    def test_live_english_skips_mayura(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            request.return_value = {"choices": [{"message": {"content": json.dumps({
                "handoff_summary": "Check whether httpx is installed in the job environment.",
                "escalation_notes": "Escalate to Asha if the module is still missing.",
            })}}]}
            data = server.dispatch("/api/cowork", {**PAYLOAD, "lang": "en"})
        self.assertEqual(request.call_count, 1)
        self.assertEqual(request.call_args.args[0], "v2/chat/completions")
        self.assertEqual(data["mode"], "live")
        self.assertIn("httpx", data["handoff_summary"])
        self.assertNotIn("Mayura", data["notice"])

    def test_live_failure_falls_back_offline(self):
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=server.VoiceError("balance")):
            data = server.dispatch("/api/cowork", PAYLOAD)
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["handoff_summary"], SCRIPTS["python"]["hi"])
        self.assertIn("httpx", data["markdown"])
        self.assertIn("offline handoff", data["notice"])

    def test_cowork_incident_conversations_model_and_empty_content(self):
        seen = {}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                payload = json.loads(body)
                seen["payload"] = payload
                return {"choices": [{"message": {"content": seen.get("content")}}]}
            raise AssertionError(path)

        seen["content"] = json.dumps({
            "handoff_summary": "Python could not import httpx. Compare the installer.",
            "escalation_notes": "Escalate to Asha if httpx is still missing.",
        })
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            live = server.cowork_incident(LOG, "en", "Asha", "high", ["Ravi"])
        self.assertEqual(seen["payload"]["model"], "sarvam-105b-conversations")
        self.assertNotIn("reasoning_effort", seen["payload"])
        self.assertEqual(seen["payload"]["max_tokens"], 700)
        self.assertEqual(seen["payload"]["temperature"], 0.2)
        self.assertEqual(live["mode"], "live")
        self.assertIn("httpx", live["handoff_summary"])

        for empty in (None, ""):
            with self.subTest(content=empty):
                seen["content"] = empty
                with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
                    data = server.cowork_incident(LOG, "en", "Asha", "high", ["Ravi"])
                self.assertEqual(seen["payload"]["model"], "sarvam-105b-conversations")
                self.assertNotIn("reasoning_effort", seen["payload"])
                self.assertEqual(data["mode"], "offline")
                self.assertEqual(data["handoff_summary"], SCRIPTS["python"]["en"])
                self.assertIn("offline handoff", data["notice"])

        def malformed_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": None}]}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=malformed_request):
            data = server.cowork_incident(LOG, "en", "Asha", "high", ["Ravi"])
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["handoff_summary"], SCRIPTS["python"]["en"])
        self.assertIn("offline handoff", data["notice"])

    def test_status_lists_eleven_products_including_cowork(self):
        payload = server.status_payload()
        self.assertEqual(payload["products"], PRODUCTS)
        self.assertEqual(payload["product_count"], 11)
        self.assertIn("Cowork", payload["products"])
        self.assertEqual(len(payload["products"]), 11)

    def test_local_builder_matches_dispatch_offline(self):
        built = cowork_workspace(LOG, "bn", "Asha", "medium", ["Ravi"])
        with patch("server.keyed", return_value=False):
            dispatched = server.dispatch("/cowork", {
                "log": LOG, "lang": "bn", "owner": "Asha",
                "severity": "medium", "collaborators": ["Ravi"],
            })
        self.assertEqual(built["checklist"], dispatched["checklist"])
        self.assertEqual(built["handoff_summary"], dispatched["handoff_summary"])

    def test_unknown_checklist_keeps_every_reviewed_check(self):
        data = cowork_workspace("Process completed with exit code 1.", "en", "on-call", "high", [])
        self.assertEqual(data["kind"], "unknown")
        self.assertEqual(len(data["checklist"]), 3)
        self.assertEqual(data["checklist"][2]["action"], "Do not treat an exit code alone as a root cause.")
        self.assertEqual(
            [item["command"] for item in data["checklist"]],
            ["git status --short", "git log -1 --oneline", "git diff --stat HEAD~1..HEAD"],
        )
        self.assertEqual(len({item["command"] for item in data["checklist"]}), 3)
        self.assertIn("Unrecognized CI failure", data["markdown"])
        self.assertEqual(data["checklist"][0]["priority"], "P1")
        self.assertEqual(data["checklist"][1]["priority"], "P1")
        expected = {"low": ("P3", "P2"), "medium": ("P2", "P2"), "high": ("P1", "P1"), "critical": ("P0", "P1")}
        for severity, priorities in expected.items():
            plan = cowork_workspace("Process completed with exit code 1.", "en", "on-call", severity, [])
            self.assertEqual((plan["checklist"][0]["priority"], plan["checklist"][1]["priority"]), priorities)
            self.assertEqual(
                [item["command"] for item in plan["checklist"]],
                ["git status --short", "git log -1 --oneline", "git diff --stat HEAD~1..HEAD"],
            )

    def test_live_path_sends_english_handoff_and_redacts_secrets(self):
        seen = {}

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                payload = json.loads(body)
                seen["user"] = payload["messages"][1]["content"]
                seen["system"] = payload["messages"][0]["content"]
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Keep httpx searchable and compare the installer.",
                    "escalation_notes": "Escalate to Asha if httpx is still missing.",
                    "checklist": [
                        {"owner": "Asha", "action": "Confirm the installer.", "command": "python -m pip show httpx", "priority": "urgent"},
                        {},
                        {"owner": "Meera", "action": "Compare the interpreter.", "command": "python -m pytest -q", "priority": "P2"},
                    ],
                })}}]}
            if path == "translate":
                payload = json.loads(body)
                return {"translated_text": payload["input"], "source_language_code": "en-IN"}
            raise AssertionError(path)

        secret_log = "Run pytest\nModuleNotFoundError: No module named 'httpx' Authorization: Bearer leaked-token"
        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            data = server.dispatch("/api/cowork", {**PAYLOAD, "log": secret_log})
        self.assertEqual(seen["user"], SCRIPTS["python"]["en"])
        self.assertNotIn("leaked-token", seen["system"])
        self.assertIn("[redacted]", seen["system"])
        self.assertEqual(data["checklist"][0]["priority"], "P1")
        self.assertEqual(data["checklist"][1]["action"], cowork_workspace(LOG, "hi", "Asha", "high", ["Ravi", "Meera"])["checklist"][1]["action"])
        self.assertEqual(data["checklist"][2]["action"], "Compare the interpreter.")

    def test_redacts_github_aws_and_credential_urls(self):
        samples = [
            "ghp_abcdefghijklmnopqrstuvwxyz1234",
            "github_pat_abcdefghijklmnopqrstuvwxyz",
            "AKIAIOSFODNN7EXAMPLE",
            "https://user:s3cret@example.com/build",
            "Bearer abc+def/ghi=",
            "API key: spaced-secret-value",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                redacted = server.redact_cowork_evidence("failed " + sample)
                self.assertNotIn(sample, redacted)
                self.assertIn("[redacted]", redacted)

    def test_headings_fallback_for_unknown_kind(self):
        workspace = cowork_workspace(LOG, "en", "on-call", "medium", [])
        workspace["kind"] = "mystery"
        refreshed = server.refresh_cowork_markdown(workspace)
        self.assertIn("CI incident", refreshed["markdown"])


class CoworkHandlerTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.managed_agents_status", return_value=dict(OFFLINE_AGENTS))
        patcher.start()
        self.addCleanup(patcher.stop)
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

    def test_status_http_lists_cowork(self):
        status, raw = self.request(self.api, "GET", "/api/status")
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["product_count"], 11)
        self.assertIn("Cowork", data["products"])
        self.assertNotIn("SARVAM_API_KEY", raw.decode())
        status, raw = self.request(self.local, "GET", "/api/status", host=f"localhost:{server.PORT}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["products"], PRODUCTS)

    def test_cowork_http_offline_and_validation(self):
        with patch("server.keyed", return_value=False):
            status, raw = self.request(self.api, "POST", "/api/cowork", PAYLOAD)
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["mode"], "offline")
        self.assertIn("httpx", data["handoff_summary"])
        self.assertTrue(data["checklist"])
        status, raw = self.request(self.api, "POST", "/api/cowork", {"log": "", "lang": "en"})
        self.assertEqual(status, 400)
        self.assertIn("log or text", json.loads(raw)["error"])
        status, raw = self.request(self.local, "POST", "/api/cowork", PAYLOAD, host=f"127.0.0.1:{server.PORT}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["product"], "Cowork")

    def test_cowork_http_live_mocked(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return {"choices": [{"message": {"content": json.dumps({
                    "handoff_summary": "Keep httpx searchable and compare the installer.",
                    "escalation_notes": "Escalate to Asha if httpx is still missing.",
                })}}]}
            if path == "translate":
                payload = json.loads(body)
                return {"translated_text": payload["input"], "source_language_code": "en-IN"}
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            status, raw = self.request(self.api, "POST", "/api/cowork", PAYLOAD)
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["mode"], "live")
        self.assertIn("httpx", data["handoff_summary"])


class CoworkUiTests(unittest.TestCase):
    def test_cowork_panel_and_docs(self):
        html = (ROOT / "public" / "index.html").read_text()
        root = (ROOT / "index.html").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        css = (ROOT / "public" / "style.css").read_text()
        readme = (ROOT / "README.md").read_text()
        for token in ["Cowork", "Open Cowork workspace", "coworkOwner", "coworkChecklist"]:
            self.assertIn(token, html)
            self.assertIn(token, root)
        self.assertIn("/api/cowork", app)
        self.assertIn("localCowork", app)
        self.assertIn("AbortError", app)
        self.assertIn("Cowork request cancelled.", app)
        self.assertIn("res.status === 400", app)
        self.assertIn("try { body = await res.json(); }", app)
        self.assertIn("parseError?.name === 'AbortError'", app)
        self.assertIn("git diff --stat HEAD~1..HEAD", app)
        self.assertIn("Array.isArray(body.checklist)", app)
        self.assertIn("#cowork", css)
        self.assertNotIn("button,select,textarea,input{", css)
        self.assertIn('#cowork input[type="text"]', css)
        self.assertIn("#cowork #coworkHandoff", css)
        self.assertIn('type="text"', html)
        self.assertIn("## Eleven Sarvam capabilities", readme)
        self.assertIn("| Cowork |", readme)
        self.assertIn("two Translate calls for `handoff_summary` and `escalation_notes`", readme)
        self.assertIn("`POST /api/cowork`", readme)
        self.assertIn("product_count", readme)
        index = (ROOT / "api" / "index.py").read_text()
        self.assertIn("class handler(GatewayHandler, BaseHTTPRequestHandler)", index)
