"""Wave 11 live Sarvam products: Token Factory, Voice Agents, Content Studio, Cowork."""
import base64
import io
import json
import struct
import subprocess
import threading
import unittest
import wave
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

import gateway
import server

LOG = "Run pytest\nModuleNotFoundError: No module named 'httpx'\nProcess completed with exit code 2."
def make_wav(seconds=0.2, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(rate)
        clip.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def make_float_wav(seconds=0.2, rate=8000):
    frames = int(rate * seconds)
    data = b"\x00\x00\x00\x00" * frames
    fmt = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)
    payload = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(payload)) + payload


def make_mp3(frames=8):
    # MPEG-1 Layer III, 128 kbps, 44.1 kHz, no padding. Frame length is 417 bytes.
    header = bytes([0xFF, 0xFB, 0x90, 0x00])
    return (header + bytes(413)) * frames


WAV = make_wav()
WAV_B64 = base64.b64encode(WAV).decode()
HOMEPAGES = (ROOT / "public" / "index.html", ROOT / "index.html")


def chat_ok(content, usage=None, reasoning=None):
    message = {"content": content, "reasoning_content": reasoning}
    payload = {"choices": [{"message": message, "finish_reason": "stop"}]}
    if usage:
        payload["usage"] = usage
    return payload


class TokenFactoryLiveTests(unittest.TestCase):
    def test_open_weight_helper_defaults_to_gemma4_and_reads_usage(self):
        seen = {}

        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            seen["path"] = path
            seen["payload"] = json.loads(body)
            return chat_ok("Compare the installer with the test interpreter.",
                           {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18})

        with patch("server.request_json", side_effect=fake):
            result = server.token_factory_complete([{"role": "user", "content": "Verify the fix."}])
        self.assertEqual(seen["path"], "v2/chat/completions")
        self.assertEqual(seen["payload"]["model"], "gemma4")
        self.assertNotIn("reasoning_effort", seen["payload"])
        self.assertEqual(result["model"], "gemma4")
        self.assertEqual(result["token_usage"]["total_tokens"], 18)
        self.assertIn("installer", result["text"])

    def test_reasoning_content_fills_in_when_content_is_null(self):
        seen = {}

        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            seen["payload"] = json.loads(body)
            return chat_ok(None, reasoning="Check httpx on the runner.")

        with patch("server.request_json", side_effect=fake):
            result = server.token_factory_complete(
                [{"role": "user", "content": "Verify."}], model="glm5.3-flash")
        self.assertEqual(result["model"], "glm5.3-flash")
        self.assertEqual(seen["payload"]["reasoning_effort"], "low")
        self.assertEqual(result["text"], "Check httpx on the runner.")

    def test_rejects_unknown_open_weight_model(self):
        with self.assertRaises(ValueError):
            server.token_factory_complete([{"role": "user", "content": "x"}], model="sarvam-105b")

    def test_prism_live_path_records_token_factory_usage(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body) if body else {}
            if path == "v2/systemone":
                return {"model": "sarvam-prism", "answers": {"owner": {
                    "type": "choice", "choice": "dependencies", "confidence": 0.9}}}
            if path == "v2/chat/completions" and payload.get("model") == "sarvam-105b-conversations":
                return chat_ok(json.dumps({"briefing": "httpx missing", "next_checks": ["pip show httpx"]}))
            if path == "v2/chat/completions" and payload.get("model") == "gemma4":
                return chat_ok("Keep httpx searchable and compare the installer.",
                               {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28})
            raise AssertionError(path)

        responses = [
            {"model": "sarvam-prism", "answers": {"owner": {
                "type": "choice", "choice": "dependencies", "confidence": 0.9}}},
            chat_ok(json.dumps({"briefing": "httpx missing", "next_checks": ["pip show httpx"]})),
            chat_ok("Keep httpx searchable and compare the installer.",
                    {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28}),
        ]

        def opener_side_effect(*_a, **_kw):
            return io.BytesIO(json.dumps(responses.pop(0)).encode())

        with patch("server.keyed", return_value=True), patch("server.api_key", return_value="fixture-key"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = opener_side_effect
            result, raw = server.dispatch_with_receipt("/api/prism/diagnose", {
                "log": LOG, "lang": "en", "model": "gemma4"})
        self.assertEqual(result["mode"], "live")
        self.assertEqual(result["token_factory_model"], "gemma4")
        self.assertEqual(result["token_usage"]["model"], "gemma4")
        self.assertEqual(result["token_usage"]["total_tokens"], 28)
        receipt = json.loads(raw)
        row = receipt["v2/chat/completions"]["gemma4"]
        self.assertEqual(row["prompt_tokens"], 20)
        self.assertEqual(row["completion_tokens"], 8)
        self.assertEqual(row["total_tokens"], 28)
        self.assertEqual(row["provider"], "Sarvam Token Factory")
        blob = json.dumps({"receipt": receipt, "token_usage": result["token_usage"]})
        self.assertNotIn("httpx missing", blob)

    def test_prism_token_factory_failure_keeps_plan(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body) if body else {}
            if path == "v2/systemone":
                return {"model": "sarvam-prism", "answers": {"owner": {
                    "type": "choice", "choice": "dependencies", "confidence": 0.9}}}
            if payload.get("model") == "gemma4":
                raise server.VoiceError("service")
            return chat_ok(json.dumps({"briefing": "Check httpx.", "next_checks": ["pip show httpx"]}))

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake):
            plan = server.prism_diagnose(LOG, "", "en")
        self.assertEqual(plan["mode"], "live")
        self.assertIn("httpx", plan["briefing"])
        self.assertNotIn("fix_verification", plan)

    def test_token_factory_success_does_not_mark_local_briefing_live(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body) if body else {}
            if path == "v2/systemone":
                return {"model": "sarvam-prism", "answers": {"owner": {
                    "type": "choice", "choice": "dependencies", "confidence": 0.9}}}
            if payload.get("model") == "sarvam-105b-conversations":
                raise server.VoiceError("service")
            return chat_ok("Compare the installer.",
                           {"prompt_tokens": 8, "completion_tokens": 4, "total_tokens": 12})

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake):
            plan = server.prism_diagnose(LOG, "", "en")
        self.assertEqual(plan["mode"], "local")
        self.assertEqual(plan["token_usage"]["total_tokens"], 12)
        self.assertIn("fix_verification", plan)

    def test_unsupported_prism_model_is_rejected(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            request.side_effect = [
                {"model": "sarvam-prism", "answers": {"owner": {
                    "type": "choice", "choice": "dependencies", "confidence": 0.9}}},
                chat_ok(json.dumps({"briefing": "Check httpx.", "next_checks": ["pip show httpx"]})),
            ]
            with self.assertRaises(ValueError):
                server.prism_diagnose(LOG, "", "en", model="not-a-model")


class VoiceAgentLiveTests(unittest.TestCase):
    def setUp(self):
        server.agent_sessions.clear()
        self.addCleanup(server.agent_sessions.clear)

    def test_live_turn_uses_conversations_model_and_token_usage(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            self.assertEqual(path, "v2/chat/completions")
            self.assertEqual(payload["model"], "sarvam-105b-conversations")
            return chat_ok(json.dumps({
                "answer": "Check whether httpx is installed.",
                "next_checks": ["Compare the interpreter"],
            }), {"prompt_tokens": 14, "completion_tokens": 6, "total_tokens": 20})

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake), \
                patch("server.speak_if_ready", return_value=None):
            data = server.dispatch("/api/voice-agent/turn", {
                "lang": "en", "kind": "python", "question": "What should I check first?"})
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["model"], "sarvam-105b-conversations")
        self.assertEqual(data["product"], "Voice Agents")
        self.assertEqual(data["token_usage"]["total_tokens"], 20)
        self.assertIn("httpx", data["answer"])

    def test_live_turn_falls_back_without_a_key_or_on_error(self):
        with patch("server.keyed", return_value=False):
            offline = server.dispatch("/api/voice-agent/turn", {
                "lang": "en", "kind": "python", "question": "What should I check first?"})
        self.assertEqual(offline["mode"], "offline")
        self.assertNotIn("token_usage", offline)
        with patch("server.keyed", return_value=True), \
                patch("server.request_json", side_effect=server.VoiceError("balance")):
            fallback = server.dispatch("/api/voice-agent/turn", {
                "lang": "hi", "kind": "python", "question": "What should I check first?"})
        self.assertEqual(fallback["mode"], "offline")
        self.assertIn("httpx", fallback["answer"])

    def test_voice_agent_receipt_keeps_usage_and_drops_content(self):
        def chat(*_args, **_kwargs):
            return chat_ok(json.dumps({"answer": "private answer httpx", "next_checks": ["Check"]}),
                           {"prompt_tokens": 9, "completion_tokens": 4, "total_tokens": 13})

        with patch("server.dispatch", side_effect=lambda *_: server.request_json(
            "v2/chat/completions",
            b'{"model":"sarvam-105b-conversations","messages":[{"role":"user","content":"private"}]}',
            "application/json",
        ) or {"answer": "private answer httpx", "mode": "live"}), \
                patch("server.api_key", return_value="fixture-key"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(json.dumps(chat()).encode())
            result, raw = server.dispatch_with_receipt("/api/voice-agent/turn", {"lang": "en"})
        row = json.loads(raw)["v2/chat/completions"]["sarvam-105b-conversations"]
        self.assertEqual(row["total_tokens"], 13)
        blob = json.dumps({"receipt": json.loads(raw), "token_factory": result.get("token_factory")})
        for secret in ("private", "httpx", "fixture-key", "private answer"):
            self.assertNotIn(secret, blob)


class ContentStudioLiveTests(unittest.TestCase):
    def test_keyless_voices_stay_offline(self):
        with patch("server.keyed", return_value=False), patch("server.request_json") as request:
            data = server.list_studio_voices()
        request.assert_not_called()
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["voices"], [])
        self.assertEqual(data["total"], 0)

    def test_list_voices_reads_sarvam_library(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            self.assertEqual(path, "voices")
            self.assertEqual(method, "GET")
            self.assertIsNone(body)
            return {"status": "success", "data": {"voices": [{
                "id": "svc-123", "name": "on-call", "language": "hi-IN", "status": "active",
                "created_by_email": "hidden@example.com",
            }], "total": 1}}

        with patch("server.keyed", return_value=True), patch("server.api_key", return_value="fixture-key"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(json.dumps({
                "status": "success", "data": {"voices": [{
                    "id": "svc-123", "name": "on-call", "language": "hi-IN", "status": "active",
                    "created_by_email": "hidden@example.com",
                }], "total": 1}}).encode())
            data, raw = server.get_with_receipt("/api/voices")
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["voices"][0]["id"], "svc-123")
        self.assertNotIn("created_by_email", data["voices"][0])
        self.assertNotIn("hidden@example.com", json.dumps(data))
        row = json.loads(raw)["voices"]["content-studio"]
        self.assertEqual(row["endpoint"], "GET /voices")
        self.assertEqual(row["provider"], "Sarvam Content Studio")

    def test_list_voices_falls_back_on_provider_error(self):
        with patch("server.keyed", return_value=True), \
                patch("server.request_json", side_effect=server.VoiceError("service")):
            data = server.list_studio_voices()
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(data["voices"], [])

    def test_reference_clips_enforce_the_fifteen_second_limit(self):
        server.decode_clone_audio(base64.b64encode(make_wav(1)).decode())
        server.decode_clone_audio(base64.b64encode(make_float_wav(1)).decode())
        server.decode_clone_audio(base64.b64encode(make_mp3(8)).decode())
        with self.assertRaises(ValueError):
            server.decode_clone_audio(base64.b64encode(make_wav(16)).decode())
        with self.assertRaises(ValueError):
            server.decode_clone_audio(base64.b64encode(make_float_wav(16)).decode())
        with self.assertRaises(ValueError):
            server.decode_clone_audio(base64.b64encode(make_mp3(700)).decode())
        short = bytearray(make_wav(1))
        long = bytearray(make_wav(16))
        for clip, marker in ((short, 0), (short, 0xFFFFFFFF), (long, 0), (long, 0xFFFFFFFF)):
            data_at = clip.find(b"data")
            clip[data_at + 4:data_at + 8] = marker.to_bytes(4, "little")
            encoded = base64.b64encode(bytes(clip)).decode()
            if clip is short or len(clip) == len(short):
                server.decode_clone_audio(encoded)
            else:
                with self.assertRaises(ValueError):
                    server.decode_clone_audio(encoded)

    def test_clone_requires_exactly_one_voice_source(self):
        with self.assertRaises(ValueError):
            server.clone_studio_voice("नमस्ते", "hi-IN")
        with self.assertRaises(ValueError):
            server.clone_studio_voice("नमस्ते", "hi-IN", voice_id="svc-1", ref_audio=WAV_B64)
        with self.assertRaises(ValueError):
            server.clone_studio_voice("x" * 1001, "hi-IN", voice_id="svc-1")

    def test_clone_with_voice_id_records_receipt(self):
        seen = {}

        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            seen["path"] = path
            seen["mime"] = mime
            seen["body"] = body
            self.assertIn(b'name="voice_id"', body)
            self.assertIn(b"svc-123", body)
            self.assertIn(b'name="text"', body)
            self.assertNotIn(b'name="ref_audio"', body)
            return {"audio_b64": WAV_B64, "request_id": "req-1"}

        def opener_side_effect(req, timeout=45):
            seen["path"] = req.full_url
            seen["mime"] = req.get_header("Content-type")
            seen["body"] = req.data
            self.assertIn(b'name="voice_id"', req.data)
            self.assertIn(b"svc-123", req.data)
            self.assertIn(b'name="text"', req.data)
            self.assertNotIn(b'name="ref_audio"', req.data)
            return io.BytesIO(json.dumps({"audio_b64": WAV_B64, "request_id": "req-1"}).encode())

        with patch("server.keyed", return_value=True), patch("server.api_key", return_value="fixture-key"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = opener_side_effect
            data, raw = server.dispatch_with_receipt("/api/voice-clone", {
                "text": "Check httpx on the runner.", "language_code": "en-IN", "voice_id": "svc-123"})
        self.assertTrue(seen["path"].endswith("/voices/clone"))
        self.assertTrue(seen["mime"].startswith("multipart/form-data"))
        self.assertEqual(data["mode"], "live")
        self.assertEqual(data["audio"], WAV_B64)
        row = json.loads(raw)["voices/clone"]["voice-clone"]
        self.assertEqual(row["endpoint"], "POST /voices/clone")
        self.assertNotIn(WAV_B64, raw)

    def test_clone_with_ref_audio_and_offline_fallback(self):
        def fake(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            self.assertIn(b'name="ref_audio"', body)
            self.assertNotIn(b'name="voice_id"', body)
            return {"audio": WAV_B64}

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake):
            live = server.clone_studio_voice("Hello from CI.", "en-IN", ref_audio=WAV_B64)
        self.assertEqual(live["mode"], "live")
        with patch("server.keyed", return_value=False):
            offline = server.clone_studio_voice("Hello from CI.", "en-IN", voice_id="svc-123")
        self.assertEqual(offline["mode"], "offline")
        self.assertIsNone(offline["audio"])
        with patch("server.keyed", return_value=True), \
                patch("server.request_json", side_effect=server.VoiceError("balance")):
            failed = server.clone_studio_voice("Hello from CI.", "en-IN", voice_id="svc-123")
        self.assertEqual(failed["mode"], "offline")


class CoworkManagedAgentsTests(unittest.TestCase):
    def test_keyless_cowork_reports_disconnected_agents(self):
        with patch("server.keyed", return_value=False):
            data = server.dispatch("/api/cowork", {"log": LOG, "lang": "en"})
        self.assertEqual(data["mode"], "offline")
        self.assertFalse(data["managed_agents_connected"])
        self.assertEqual(data["managed_agents_count"], 0)
        self.assertEqual(data["managed_agents_mode"], "offline")

    def test_live_cowork_lists_managed_agents(self):
        def fake_open(req, timeout=45):
            self.assertEqual(req.full_url, "https://chat.sarvamclaw.sarvam.ai/v2/agents")
            self.assertEqual(req.get_header("Authorization"), "Bearer fixture-key")
            self.assertEqual(req.get_header("X-panja-origin"), "managed_agents")
            self.assertEqual(req.get_header("Content-type"), "application/json")
            self.assertLessEqual(timeout, server.MANAGED_AGENTS_TIMEOUT)
            return io.BytesIO(json.dumps({
                "entityType": "agent", "data": [{"id": "agt-1"}, {"id": "agt-2"}], "total": 2,
            }).encode())

        def fake_chat(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            if path == "v2/chat/completions":
                return chat_ok(json.dumps({
                    "handoff_summary": "Keep httpx searchable and compare the installer.",
                    "escalation_notes": "Escalate to on-call if httpx is still missing.",
                }))
            raise AssertionError(path)

        with patch("server.keyed", return_value=True), patch("server.api_key", return_value="fixture-key"), \
                patch("server.request_json", side_effect=fake_chat), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = fake_open
            data, raw = server.dispatch_with_receipt("/api/cowork", {"log": LOG, "lang": "en"})
        self.assertEqual(data["mode"], "live")
        self.assertTrue(data["managed_agents_connected"])
        self.assertEqual(data["managed_agents_count"], 2)
        self.assertIn("httpx", data["handoff_summary"])
        row = json.loads(raw)["v2/agents"]["managed-agents"]
        self.assertEqual(row["provider"], "Sarvam Managed Agents")
        self.assertEqual(row["endpoint"], "GET /v2/agents")
        self.assertNotIn("fixture-key", raw)
        self.assertNotIn("agt-1", raw)

    def test_managed_agents_failure_keeps_cowork_contract(self):
        def fake_chat(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            return chat_ok(json.dumps({
                "handoff_summary": "Keep httpx searchable and compare the installer.",
                "escalation_notes": "Escalate to on-call if httpx is still missing.",
            }))

        with patch("server.keyed", return_value=True), patch("server.api_key", return_value="fixture-key"), \
                patch("server.request_json", side_effect=fake_chat), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = server.VoiceError("service")
            data = server.cowork_incident(LOG, "en", "on-call", "high", [])
        self.assertEqual(data["mode"], "live")
        self.assertFalse(data["managed_agents_connected"])
        self.assertEqual(data["managed_agents_mode"], "fallback")
        self.assertIn("checklist", data)
        self.assertIn("markdown", data)


class StatusAndHomepageTests(unittest.TestCase):
    def test_status_lists_exact_endpoints_for_eleven_products(self):
        payload = server.status_payload()
        self.assertEqual(payload["capability_label_count"], 11)
        names = [item["product"] for item in payload["capabilities"]]
        self.assertEqual(names, list(server.PRODUCTS))
        by_name = {item["product"]: item for item in payload["capabilities"]}
        self.assertEqual(by_name["Token Factory"]["model"], "gemma4")
        self.assertIn("POST /v2/chat/completions", by_name["Token Factory"]["endpoint"])
        for name, operation in (("Voice Agents", "custom_voice_loop"), ("Cowork", "list_agents")):
            self.assertIs(by_name[name]["hosted_session"], False)
            self.assertEqual(by_name[name]["operation"], operation)
        self.assertEqual(by_name["Voice Agents"]["model"], "sarvam-105b-conversations")
        self.assertIn("GET /voices", by_name["Content Studio"]["endpoint"])
        self.assertIn("chat.sarvamclaw.sarvam.ai/v2/agents", by_name["Cowork"]["endpoint"])
        self.assertNotIn("SARVAM_API_KEY", json.dumps(payload))

    def test_homepage_and_readme_name_the_live_endpoints(self):
        readme = (ROOT / "README.md").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        for path in HOMEPAGES:
            html = path.read_text()
            with self.subTest(page=path.name):
                self.assertIn("List saved voices", html)
                self.assertIn("Synthesize cloned readback", html)
                self.assertIn("gemma4", html)
                self.assertIn("Managed Agents", html)
        self.assertIn("GET /voices", readme)
        self.assertIn("POST /voices/clone", readme)
        self.assertIn("sarvam-105b-conversations", readme)
        self.assertIn("/api/voices", app)
        self.assertIn("/api/voice-clone", app)
        self.assertIn("Voice Agents", app)
        self.assertNotIn("SARVAM_API_KEY", app)
        public = (ROOT / "public" / "index.html").read_text()
        root = (ROOT / "index.html").read_text()
        self.assertEqual(public.split("<body>", 1)[1], root.split("<body>", 1)[1])

    def test_wave11_frontend_script(self):
        script = subprocess.run(
            ["node", "tests/wave11_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("wave11 frontend checks passed", script.stdout)


class Wave11HandlerTests(unittest.TestCase):
    def setUp(self):
        gateway.reset_rate_limit()
        self.addCleanup(gateway.reset_rate_limit)
        self.http = server.ThreadingHTTPServer(("127.0.0.1", 0), gateway.GatewayHandler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)

    def request(self, method, path, body=None):
        conn = HTTPConnection(*self.http.server_address)
        payload = None if body is None else json.dumps(body).encode()
        headers = {"Host": f"127.0.0.1:{self.http.server_address[1]}"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(payload))
            headers["Origin"] = "http://" + headers["Host"]
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        receipt = response.getheader("X-Readback-Calls")
        conn.close()
        return response.status, raw, receipt

    def test_voices_get_is_offline_without_a_key(self):
        with patch("server.keyed", return_value=False):
            status, raw, receipt = self.request("GET", "/api/voices")
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(json.loads(receipt), {})
        conn_headers_status = self.request("GET", "/api/voices")
        self.assertEqual(conn_headers_status[0], 200)

    def test_voice_clone_and_status_routes(self):
        with patch("server.keyed", return_value=False):
            status, raw, _ = self.request("POST", "/api/voice-clone", {
                "text": "Check httpx.", "voice_id": "svc-123", "language_code": "en-IN"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["mode"], "offline")
        status, raw, _ = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["capabilities"][1]["product"], "Token Factory")
