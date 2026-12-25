import ast
import base64
import importlib.util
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
from copybook import LANGUAGE_CODES, LANGUAGES
from indic import local_transliterate, placeholder_leaked, split_identifiers

AUDIO = base64.b64encode(b"RIFF0000WAVE" + bytes(50)).decode()
LOG = "Run pytest\nERROR collecting tests/test_app.py\nModuleNotFoundError: No module named 'httpx'"
IDENT_TEXT = "Run pytest on tests/test_app.py because import httpx failed with TS2305."
IDENTIFIERS = ("pytest", "tests/test_app.py", "httpx", "TS2305")
LEAK_MARKERS = ("TKN0TKN", "TKN1TKN", "टीकेए0टकेएन", "टीकेए8टकेएन")


def assert_identifiers(test, text):
    for token in IDENTIFIERS:
        test.assertIn(token, text)
    test.assertFalse(placeholder_leaked(text), text)
    for marker in LEAK_MARKERS:
        test.assertNotIn(marker, text)


class EntrypointTests(unittest.TestCase):
    def test_index_defines_handler_class_directly(self):
        source = (ROOT / "api" / "index.py").read_text()
        tree = ast.parse(source)
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        handler = next(node for node in classes if node.name == "handler")
        bases = []
        for base in handler.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        self.assertIn("BaseHTTPRequestHandler", bases)
        spec = importlib.util.spec_from_file_location("vercel_index", ROOT / "api" / "index.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertTrue(issubclass(module.handler, gateway.GatewayHandler))

    def test_conflicting_api_helpers_are_gone(self):
        self.assertFalse((ROOT / "api" / "__init__.py").exists())
        self.assertFalse((ROOT / "api" / "[...slug].py").exists())
        self.assertFalse(hasattr(gateway, "handler"))
        vercel = json.loads((ROOT / "vercel.json").read_text())
        self.assertNotIn("functions", vercel)
        destinations = {item["source"]: item["destination"] for item in vercel["rewrites"]}
        self.assertEqual(destinations["/api"], "/api/index")
        self.assertEqual(destinations["/api/(.*)"], "/api/index")


class IdentifierProtectionTests(unittest.TestCase):
    def test_split_keeps_code_identifiers_out_of_prose(self):
        parts, held = split_identifiers(IDENT_TEXT)
        prose = "".join(chunk for kind, chunk in parts if kind == "text")
        for token in IDENTIFIERS:
            self.assertIn(token, held)
            self.assertNotIn(token, prose)

    def test_punjabi_latin_conversion_does_not_stall(self):
        data = local_transliterate(IDENT_TEXT, "en", "pa")
        assert_identifiers(self, data["transliterated_text"])
        self.assertNotEqual(data["transliterated_text"], IDENT_TEXT)

    def test_offline_transliteration_never_leaks_placeholders(self):
        for lang in LANGUAGES:
            source = "en" if lang == "en" else lang
            source_text = IDENT_TEXT if lang == "en" else (
                local_transliterate(IDENT_TEXT, "en", lang)["transliterated_text"]
            )
            data = local_transliterate(source_text, source, "en" if lang != "en" else "hi")
            assert_identifiers(self, data["transliterated_text"])
            with patch("server.keyed", return_value=False):
                offline = server.dispatch("/api/transliterate", {
                    "text": source_text, "source": source, "target": "en" if lang != "en" else "hi"
                })
            self.assertEqual(offline["mode"], "local")
            assert_identifiers(self, offline["transliterated_text"])

    def test_live_sarvam_never_sees_or_returns_placeholder_tokens(self):
        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            payload = json.loads(body)
            self.assertEqual(path, "transliterate")
            self.assertNotIn("TKN", payload["input"])
            for token in IDENTIFIERS:
                self.assertNotIn(token, payload["input"])
            mangled = payload["input"].replace("Run", "रन").replace("because", "क्योंकि")
            return {"transliterated_text": mangled or payload["input"],
                    "source_language_code": payload["source_language_code"]}

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake_request):
            for lang in LANGUAGES:
                source = "en"
                target = lang if lang != "en" else "hi"
                data = server.dispatch("/api/transliterate", {
                    "text": IDENT_TEXT, "source": source, "target": target
                })
                self.assertEqual(data["mode"], "sarvam")
                assert_identifiers(self, data["transliterated_text"])
                self.assertEqual(data["target_language_code"], LANGUAGE_CODES[target])

    def test_identifier_heavy_transliteration_falls_back_instead_of_fanning_out(self):
        text = " ".join(f"word{index} httpx" for index in range(12))
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            data = server.dispatch("/api/transliterate", {
                "text": text, "source": "en", "target": "hi"
            })
        request.assert_not_called()
        self.assertEqual(data["mode"], "local")
        self.assertIn("httpx", data["transliterated_text"])
        self.assertFalse(placeholder_leaked(data["transliterated_text"]))

    def test_transliteration_falls_back_when_live_budget_is_exhausted(self):
        clock = {"now": 100.0}
        timeouts = []

        def fake_monotonic():
            return clock["now"]

        def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
            timeouts.append(timeout)
            clock["now"] += 10
            payload = json.loads(body)
            return {"transliterated_text": payload["input"],
                    "source_language_code": payload["source_language_code"]}

        with patch("server.keyed", return_value=True), \
                patch("server.time.monotonic", side_effect=fake_monotonic), \
                patch("server.request_json", side_effect=fake_request) as request:
            data = server.dispatch("/api/transliterate", {
                "text": "Run pytest on tests/test_app.py because import httpx failed.",
                "source": "en",
                "target": "hi",
            })
        self.assertEqual(data["mode"], "local")
        self.assertGreaterEqual(request.call_count, 1)
        self.assertLess(request.call_count, 4)
        self.assertTrue(all(timeout <= server.LIVE_SEGMENT_TIMEOUT for timeout in timeouts))
        self.assertTrue(all(timeout <= server.LIVE_TOTAL_TIMEOUT for timeout in timeouts))
        self.assertIn("httpx", data["transliterated_text"])
        self.assertIn("pytest", data["transliterated_text"])
        self.assertFalse(placeholder_leaked(data["transliterated_text"]))

    def test_mangled_sarvam_placeholders_fall_back_without_leaks(self):
        with patch("server.keyed", return_value=True), patch("server.request_json") as request:
            request.return_value = {
                "transliterated_text": "रन टीकेए0टकेएन ऑन टीकेए1टकेएन",
                "source_language_code": "en-IN",
            }
            data = server.dispatch("/api/transliterate", {
                "text": IDENT_TEXT, "source": "en", "target": "hi"
            })
        self.assertEqual(data["mode"], "local")
        assert_identifiers(self, data["transliterated_text"])


class DiagnosePayloadTests(unittest.TestCase):
    def test_accepts_standard_payload_shapes(self):
        cases = [
            {"log": LOG},
            {"log": LOG, "lang": "hi"},
            {"log": LOG, "lang": "hi-IN"},
            {"text": LOG, "lang": "ta"},
            {"log": LOG, "lang": "mr-IN", "mode": "live", "voice": "shubh"},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                data = server.dispatch("/api/diagnose", payload)
                self.assertEqual(data["kind"], "python")
                self.assertEqual(data["line"], 3)
                if "lang" in payload:
                    self.assertIn(data["lang"], LANGUAGES)
                    self.assertIn("httpx", data["script"])

    def test_rejects_empty_and_malformed_diagnose_payloads(self):
        for payload, fragment in [
            ({}, "log or text"),
            ({"log": ""}, "log or text"),
            ({"text": "   "}, "log or text"),
            ({"log": LOG, "lang": "es"}, "hi or hi-IN"),
            ({"log": LOG, "extra": True}, "diagnose accepts"),
        ]:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError) as raised:
                    server.dispatch("/diagnose", payload)
                self.assertIn(fragment, str(raised.exception))


class Wave3HandlerTests(unittest.TestCase):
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

    def request(self, server_http, method, path, body=None, headers=None, host=None):
        conn = HTTPConnection(*server_http.server_address)
        payload = None if body is None else json.dumps(body).encode()
        hdrs = {"Host": host or f"127.0.0.1:{server_http.server_address[1]}"}
        if payload is not None:
            hdrs["Content-Type"] = "application/json"
            hdrs["Content-Length"] = str(len(payload))
            hdrs["Origin"] = "http://" + hdrs["Host"]
        if headers:
            hdrs.update(headers)
        conn.request(method, path, body=payload, headers=hdrs)
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        return response.status, raw

    def api_request(self, method, path, body=None, headers=None):
        return self.request(self.api, method, path, body, headers)

    def test_root_and_read_routes(self):
        status, raw = self.request(self.local, "GET", "/", host=f"localhost:{server.PORT}")
        self.assertEqual(status, 200)
        self.assertIn(b"CI Readback", raw)
        for path in ("/api", "/api/status", "/api/eval-summary", "/api/copybook"):
            status, raw = self.api_request("GET", path)
            self.assertEqual(status, 200, path)
            data = json.loads(raw)
            self.assertIsInstance(data, dict)
        status, raw = self.api_request("GET", "/api/status")
        payload = json.loads(raw)
        self.assertIn("keyed", payload)
        self.assertEqual(payload["languages"], list(LANGUAGES))
        status, raw = self.api_request("GET", "/api/eval-summary")
        summary = json.loads(raw)
        self.assertTrue(summary["passed"])
        self.assertGreaterEqual(summary["total"], 251)

    def test_diagnose_http_payloads_and_errors(self):
        status, raw = self.api_request("POST", "/api/diagnose", {"log": LOG, "lang": "hi-IN"})
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["kind"], "python")
        self.assertEqual(data["lang"], "hi")
        status, raw = self.api_request("POST", "/api/diagnose", {"text": LOG, "lang": "ta"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["lang"], "ta")
        status, raw = self.api_request("POST", "/api/diagnose", {})
        self.assertEqual(status, 400)
        self.assertIn("log or text", json.loads(raw)["error"])
        status, raw = self.api_request("POST", "/api/diagnose", {"log": LOG, "lang": "es"})
        self.assertEqual(status, 400)
        self.assertIn("hi or hi-IN", json.loads(raw)["error"])

    def test_transliterate_http_preserves_identifiers(self):
        status, raw = self.api_request("POST", "/api/transliterate", {
            "text": IDENT_TEXT, "source": "en", "target": "hi"
        })
        self.assertEqual(status, 200)
        data = json.loads(raw)
        assert_identifiers(self, data["transliterated_text"])

    def test_every_post_route_responds(self):
        turn = server.pack_state({
            "kind": "python", "lang": "en", "question": "What next?", "answer": "Check httpx."
        })
        routes = {
            "/api/diagnose": {"log": LOG, "lang": "en"},
            "/api/transliterate": {"text": IDENT_TEXT, "source": "en", "target": "hi"},
            "/api/prism/diagnose": {"log": LOG, "lang": "bn"},
            "/api/content-studio/brief": {"kind": "python", "lang": "gu", "speak": False},
            "/api/voice-agent/turn": {"lang": "en", "kind": "python", "question": "What should I check first?"},
            "/api/analyze-document": {"filename": "build.log", "content": LOG, "encoding": "text", "lang": "en"},
            "/api/doc-parse": {"filename": "build.log", "content": LOG},
            "/api/translate-document": {"filename": "note.txt", "content": "Missing httpx", "source": "en", "target": "hi"},
            "/api/translate": {"text": "Python could not find httpx.", "source": "en", "target": "hi"},
            "/api/detect-language": {"text": "नमस्ते"},
            "/api/ask": {"kind": "python", "lang": "en", "question": "What next?", "previous": None},
            "/api/explain": {"kind": "python", "lang": "en", "question": "What next?", "previous": None},
            "/api/speak": {"kind": "python", "lang": "en"},
            "/api/listen": {"turn": turn},
            "/api/transcribe": {"lang": "en", "audio": AUDIO},
            "/api/dictate": {"audio": AUDIO, "lang": "en", "log": LOG},
        }
        wav = b"RIFF" + bytes(40)
        offline_routes = {
            "/api/diagnose", "/api/transliterate", "/api/prism/diagnose",
            "/api/content-studio/brief", "/api/voice-agent/turn",
            "/api/analyze-document", "/api/doc-parse", "/api/translate-document",
        }
        with patch("server.keyed", return_value=False):
            for path, body in routes.items():
                if path not in offline_routes:
                    continue
                with self.subTest(path=path, mode="offline"):
                    status, raw = self.api_request("POST", path, body)
                    self.assertEqual(status, 200, f"{path} -> {status} {raw[:200]!r}")
                    self.assertIsInstance(json.loads(raw), dict)
        with patch("server.keyed", return_value=True), \
                patch("server.settings", return_value=("fake", {"model": "bulbul:v4-flash",
                                                                "voices": {lang: "speaker" for lang in LANGUAGES}})), \
                patch("server.synthesize", return_value=wav), \
                patch("server.speak_text", return_value=wav), \
                patch("server.transcribe", return_value={"text": "What failed?"}), \
                patch("server.dictate", return_value={"transcript": "missing module", "note": "note"}), \
                patch("server.request_json") as request:
            def fake_request(path, body, mime, method="POST", timeout=45, limit=256000, extra_headers=None):
                if path == "translate":
                    return {"translated_text": "पायथन को मॉड्यूल नहीं मिला।", "source_language_code": "en-IN"}
                if path == "text-lid":
                    return {"language_code": "hi-IN", "script_code": "Deva"}
                if path == "v2/chat/completions":
                    return {"choices": [{"message": {"content": "Check whether httpx is installed."},
                                         "finish_reason": "stop"}]}
                raise AssertionError(path)

            request.side_effect = fake_request
            for path, body in routes.items():
                if path in offline_routes:
                    continue
                with self.subTest(path=path, mode="live"):
                    status, raw = self.api_request("POST", path, body)
                    self.assertEqual(status, 200, f"{path} -> {status} {raw[:200]!r}")
                    if path in {"/api/speak", "/api/listen"}:
                        self.assertTrue(raw.startswith(b"RIFF"))
                    else:
                        self.assertIsInstance(json.loads(raw), dict)
