"""Token Factory usage telemetry, receipt privacy, and judge-check copy."""
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import server

ROOT = Path(__file__).resolve().parents[1]
HOMEPAGES = (ROOT / "public" / "index.html", ROOT / "index.html")
JUDGE_COPY = (
    "60-Second Judge Check",
    "Run a sample in English or any of the 9 Indian languages",
    "What ran live",
    "Download receipt (.json)",
    "Download .md",
)


class TokenFactoryUsageTests(unittest.TestCase):
    def test_chat_usage_is_copied_without_inventing_missing_fields(self):
        self.assertEqual(
            server.extract_usage({"usage": {
                "prompt_tokens": 12, "completion_tokens": 18, "total_tokens": 30,
            }}, "v2/chat/completions"),
            {"prompt_tokens": 12, "completion_tokens": 18, "total_tokens": 30},
        )
        self.assertEqual(
            server.extract_usage({"usage": {"prompt_tokens": 12}}, "v2/chat/completions"),
            {"prompt_tokens": 12, "completion_tokens": None, "total_tokens": None},
        )
        self.assertEqual(
            server.extract_usage({"choices": []}, "v2/chat/completions"),
            {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
        )
        self.assertEqual(
            server.extract_usage({"usage": {
                "prompt_tokens": True, "completion_tokens": -1, "total_tokens": "30",
            }}, "v2/chat/completions"),
            {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
        )

    def test_prism_input_output_tokens_map_when_openai_fields_are_absent(self):
        self.assertEqual(
            server.extract_usage({"usage": {"input_tokens": 153, "output_tokens": 0}}, "v2/systemone"),
            {"prompt_tokens": 153, "completion_tokens": 0, "total_tokens": 153},
        )
        self.assertEqual(
            server.extract_usage({"usage": {"input_tokens": 153}}, "v2/systemone"),
            {"prompt_tokens": 153, "completion_tokens": None, "total_tokens": None},
        )

    def test_live_receipt_and_json_body_keep_usage_and_drop_content(self):
        def chat(*_args, **_kwargs):
            return {
                "choices": [{"message": {"content": "private answer httpx"}}],
                "usage": {"prompt_tokens": 21, "completion_tokens": 9, "total_tokens": 30},
            }

        with patch("server.dispatch", side_effect=lambda *_: server.request_json(
            "v2/chat/completions",
            b'{"model":"sarvam-105b-conversations","messages":[{"role":"user","content":"private log"}]}',
            "application/json",
        ) or {"answer": "private answer httpx"}), patch("server.api_key", return_value="fixture-key"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(json.dumps(chat()).encode())
            result, raw = server.dispatch_with_receipt("/api/ask", {"question": "private"})
        receipt = json.loads(raw)
        row = receipt["v2/chat/completions"]["sarvam-105b-conversations"]
        self.assertEqual(row["count"], 1)
        self.assertEqual(row["provider"], "Sarvam Token Factory")
        self.assertEqual(row["model"], "sarvam-105b-conversations")
        self.assertEqual(row["endpoint"], "POST /v2/chat/completions")
        self.assertEqual(row["prompt_tokens"], 21)
        self.assertEqual(row["completion_tokens"], 9)
        self.assertEqual(row["total_tokens"], 30)
        self.assertGreaterEqual(row["latency_ms"], 0)
        self.assertEqual(result["token_factory"][0]["usage"]["total_tokens"], 30)
        blob = json.dumps({"receipt": receipt, "token_factory": result["token_factory"]})
        for secret in ("private", "httpx", "fixture-key", "private log", "private answer"):
            self.assertNotIn(secret, blob)

    def test_absent_usage_stays_null_and_offline_omits_token_factory(self):
        def prism(*_args, **_kwargs):
            return {"model": "sarvam-prism", "answers": {"owner": {"choice": "dependencies"}}}

        with patch("server.dispatch", side_effect=lambda *_: server.request_json(
            "v2/systemone", b'{"model":"sarvam-prism"}', "application/json",
        ) or {"routing": {"mode": "live"}}), patch("server.api_key", return_value="fixture"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(json.dumps(prism()).encode())
            result, raw = server.dispatch_with_receipt("/api/prism/diagnose", {"log": "x"})
        row = json.loads(raw)["v2/systemone"]["sarvam-prism"]
        self.assertIsNone(row["prompt_tokens"])
        self.assertIsNone(row["completion_tokens"])
        self.assertIsNone(row["total_tokens"])
        self.assertEqual(result["token_factory"][0]["provider"], "Sarvam Token Factory")
        self.assertIsNone(result["token_factory"][0]["usage"]["total_tokens"])

        offline, receipt = server.dispatch_with_receipt("/api/diagnose", {
            "log": "ModuleNotFoundError: No module named 'httpx'", "lang": "en",
        })
        self.assertNotIn("token_factory", offline)
        self.assertEqual(json.loads(receipt), {})

    def test_partial_usage_does_not_aggregate_as_a_complete_total(self):
        calls = {"n": 0}

        def fake_open(*_a, **_kw):
            calls["n"] += 1
            payload = {"choices": [{"message": {"content": "ok"}}]}
            if calls["n"] == 1:
                payload["usage"] = {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6}
            return io.BytesIO(json.dumps(payload).encode())

        def twice(*_):
            body = b'{"model":"sarvam-105b-conversations"}'
            server.request_json("v2/chat/completions", body, "application/json")
            server.request_json("v2/chat/completions", body, "application/json")
            return {"answer": "ok"}

        with patch("server.dispatch", side_effect=twice), patch("server.api_key", return_value="fixture"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = fake_open
            _, raw = server.dispatch_with_receipt("/api/ask", {})
        row = json.loads(raw)["v2/chat/completions"]["sarvam-105b-conversations"]
        self.assertEqual(row["count"], 2)
        self.assertIsNone(row["prompt_tokens"])
        self.assertIsNone(row["total_tokens"])


class JudgeCheckCopyTests(unittest.TestCase):
    def test_judge_check_and_token_factory_docs_stay_honest(self):
        readme = (ROOT / "README.md").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        for path in HOMEPAGES:
            html = path.read_text()
            with self.subTest(page=path.name):
                for token in JUDGE_COPY:
                    self.assertIn(token, html)
                self.assertIn('id="judgeCheck"', html)
                self.assertIn("token counts when Sarvam returns them", html)
        for token in JUDGE_COPY:
            self.assertIn(token, readme)
        self.assertIn("https://docs.sarvam.ai/api/token-factory", readme)
        self.assertIn("POST /v2/chat/completions", readme)
        self.assertIn("POST /v2/systemone", readme)
        self.assertIn("gemma4", readme)
        self.assertIn("GET /voices", readme)
        self.assertIn("chat.sarvamclaw.sarvam.ai/v2/agents", readme)
        self.assertIn("prompt_tokens", app)
        self.assertIn("Sarvam Token Factory", app)
        self.assertNotIn("SARVAM_API_KEY", app)

    def test_wave10_frontend_script(self):
        script = subprocess.run(
            ["node", "tests/wave10_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("wave10 frontend checks passed", script.stdout)
