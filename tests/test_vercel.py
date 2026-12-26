import json
import os
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import gateway
import server


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_rate_limit()
        self.addCleanup(gateway.reset_rate_limit)

    def test_keyless_requests_are_not_rate_limited(self):
        with patch("server.keyed", return_value=False):
            for _ in range(gateway.RATE_LIMIT + 5):
                self.assertTrue(gateway.allow_live_request("1.1.1.1", "/api/ask"))

    def test_live_requests_stop_after_thirty_per_window(self):
        with patch("server.keyed", return_value=True):
            for _ in range(gateway.RATE_LIMIT):
                self.assertTrue(gateway.allow_live_request("8.8.8.8", "/api/transcribe"))
            self.assertFalse(gateway.allow_live_request("8.8.8.8", "/api/transcribe"))
            self.assertTrue(gateway.allow_live_request("9.9.9.9", "/api/transcribe"))

    def test_local_diagnose_does_not_consume_quota(self):
        with patch("server.keyed", return_value=True):
            for _ in range(gateway.RATE_LIMIT + 3):
                self.assertTrue(gateway.allow_live_request("8.8.8.8", "/api/diagnose"))
            self.assertTrue(gateway.allow_live_request("8.8.8.8", "/api/speak"))

    def test_payload_limits_and_client_ip(self):
        self.assertEqual(gateway.payload_limit("/api/diagnose"), 65536)
        self.assertEqual(gateway.payload_limit("/api/transcribe"), 2700000)
        self.assertEqual(gateway.payload_limit("/api/voice-agent/turn"), 2700000)
        self.assertEqual(gateway.client_ip({"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}), "203.0.113.9")
        self.assertTrue(gateway.allowed_origin({"Host": "actions-nurse-voice.vercel.app",
                                                "Origin": "https://actions-nurse-voice.vercel.app"}))
        self.assertFalse(gateway.allowed_origin({"Host": "actions-nurse-voice.vercel.app",
                                                 "Origin": "https://evil.example"}))


class VercelHandlerTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_rate_limit()
        self.addCleanup(gateway.reset_rate_limit)
        self.http = server.ThreadingHTTPServer(("127.0.0.1", 0), gateway.GatewayHandler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection(*self.http.server_address)
        payload = None if body is None else json.dumps(body).encode()
        hdrs = {"Host": f"127.0.0.1:{self.http.server_address[1]}"}
        if payload is not None:
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(payload))
            hdrs["Origin"] = "http://" + hdrs["Host"]
        if headers:
            hdrs.update(headers)
        conn.request(method, path, body=payload, headers=hdrs)
        response = conn.getresponse()
        self.receipt = response.getheader("X-Readback-Calls")
        raw = response.read()
        conn.close()
        return response.status, raw

    def test_pager_receipt_is_request_scoped_and_omits_content(self):
        def simulate(route, data):
            server.record_response("v2/systemone", "sarvam-prism", 0)
            return {"briefing": "private response"}

        with patch("server.dispatch", side_effect=simulate):
            status, _ = self.request("POST", "/api/prism/diagnose", {"log": "private log"})
        self.assertEqual(status, 200)
        self.assertNotIn("private", self.receipt)
        self.assertEqual(json.loads(self.receipt)["v2/systemone"]["sarvam-prism"]["count"], 1)
        status, _ = self.request("POST", "/api/diagnose", {"log": "private log"})
        self.assertEqual(status, 200)
        self.assertEqual(self.receipt, "{}")
        self.request("GET", "/api/status")
        self.assertIsNone(self.receipt)

    def test_status_and_eval_summary(self):
        status, raw = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertTrue(data["live"])
        self.assertIn("keyed", data)
        self.assertNotIn("SARVAM_API_KEY", raw.decode())
        status, raw = self.request("GET", "/api/eval-summary")
        self.assertEqual(status, 200)
        summary = json.loads(raw)
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["total"], 251)

    def test_dispatch_aliases_and_offline_fallback(self):
        status, raw = self.request("POST", "/api/diagnose", {"log": "ModuleNotFoundError: No module named 'httpx'"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["kind"], "python")
        status, raw = self.request("POST", "/api/prism/diagnose", {
            "log": "ModuleNotFoundError: No module named 'httpx'", "lang": "ta"
        })
        self.assertEqual(status, 200)
        self.assertIn("httpx", json.loads(raw)["briefing"])
        status, raw = self.request("POST", "/api/doc-parse", {
            "filename": "build.log", "content": "ModuleNotFoundError: No module named 'httpx'",
            "encoding": "text", "lang": "en"
        })
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["source"], "local")

    def test_rejects_oversized_and_cross_origin_posts(self):
        status, raw = self.request("POST", "/api/diagnose", {"log": "x" * 70000})
        self.assertEqual(status, 400)
        status, raw = self.request("POST", "/api/diagnose", {"log": "exit 1"},
                                   headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)

    def test_rate_limit_returns_429_for_live_routes(self):
        with patch("server.keyed", return_value=True), patch("server.dispatch", return_value={"ok": True}):
            for _ in range(gateway.RATE_LIMIT):
                status, _ = self.request("POST", "/api/speak", {"kind": "python", "lang": "en"},
                                         headers={"X-Forwarded-For": "198.51.100.20"})
                self.assertEqual(status, 200)
            status, raw = self.request("POST", "/api/speak", {"kind": "python", "lang": "en"},
                                       headers={"X-Forwarded-For": "198.51.100.20"})
            self.assertEqual(status, 429)
            self.assertEqual(json.loads(raw)["error"], "limit")

    def test_env_key_is_accepted_without_exposing_it(self):
        with patch.dict(os.environ, {"SARVAM_API_KEY": "test-env-key", "VERCEL": "1"}, clear=False), \
                patch("server.CONFIG", server.Path("/tmp/missing-voice-config")):
            self.assertEqual(server.api_key(), "test-env-key")
            key, config = server.settings()
            self.assertEqual(config["model"], "bulbul:v4-flash")
            self.assertEqual(key, "test-env-key")
            status, raw = self.request("GET", "/api/status")
            self.assertNotIn(b"test-env-key", raw)
