import base64
import io
import wave
import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import server


class RunReceiptTests(unittest.TestCase):
    def test_label_count_is_independent_of_credentials(self):
        for keyed in (True, False):
            with patch("server.keyed", return_value=keyed):
                status = server.status_payload()
            self.assertEqual(status["capability_label_count"], len(status["products"]))
            self.assertEqual(status["product_count"], status["capability_label_count"])
            self.assertIn("UI capability labels", status["product_count_meaning"])
            self.assertEqual(len(status.get("capabilities") or []), 11)

    def test_repeated_calls_aggregate_without_content(self):
        def translate(*_):
            for _ in range(2):
                server.request_json("translate", b'{"model":"mayura:v1","input":"private"}',
                                    "application/json")
            return {"answer": "private"}

        with patch("server.dispatch", side_effect=translate), patch("server.api_key", return_value="fixture"), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = lambda *a, **kw: io.BytesIO(b'{"result":"private"}')
            _, raw = server.dispatch_with_receipt("/api/translate", {})
        self.assertNotIn("private", raw)
        row = json.loads(raw)["translate"]["mayura:v1"]
        self.assertEqual(row["count"], 2)
        self.assertGreaterEqual(row["ms"], 0)

    def test_cached_speech_is_not_counted_again(self):
        def speech(*_):
            server.record_response("text-to-speech", "bulbul:v4-flash", time.monotonic())
            return b"audio"

        server.synthesize.cache_clear()
        self.addCleanup(server.synthesize.cache_clear)
        with patch("server.settings", return_value=("fixture", {})), patch("server.speak_text", side_effect=speech):
            args = ("/api/speak", {"kind": "python", "lang": "hi"})
            _, first = server.dispatch_with_receipt(*args)
            audio, repeat = server.dispatch_with_receipt(*args)
        self.assertIn("bulbul:v4-flash", first)
        self.assertEqual(audio, b"audio")
        self.assertEqual(json.loads(repeat), {})

    def test_custom_speech_is_live_without_disclosing_settings(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as clip:
            clip.setparams((1, 2, 8000, 0, "NONE", ""))
            clip.writeframes(bytes(8000))
        response = {"audios": [base64.b64encode(buf.getvalue()).decode()]}
        settings = {"model": "private-local-id", "voices": {"hi": "fixture"}}
        server.synthesize.cache_clear()
        self.addCleanup(server.synthesize.cache_clear)
        with patch("server.settings", return_value=("fixture", settings)), \
                patch("server.urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
            args = ("/api/speak", {"kind": "python", "lang": "hi"})
            _, first = server.dispatch_with_receipt(*args)
            _, repeat = server.dispatch_with_receipt(*args)
        self.assertNotIn("private-local-id", first)
        self.assertEqual(json.loads(first)["text-to-speech"]["custom-tts"]["count"], 1)
        self.assertEqual(json.loads(repeat), {})

    def test_request_isolation_and_allowlist(self):
        def simulate(route, data):
            server.record_response("unknown", "private", time.monotonic())
            server.record_response("translate", "private", time.monotonic())
            for _ in range(data["n"]):
                server.record_response("v2/systemone", "sarvam-prism", time.monotonic())
            if data["n"] < 0:
                raise ValueError
        with patch("server.dispatch", side_effect=simulate):
            with self.assertRaises(ValueError):
                server.dispatch_with_receipt("/api/prism/diagnose", {"n": -1})
            self.assertIsNone(server._receipt.get())
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda n: server.dispatch_with_receipt("/api/prism/diagnose", {"n": n}), range(8)))
        for n, (_, raw) in enumerate(results):
            self.assertNotIn("private", raw)
            if not n:
                self.assertEqual(raw, "{}")
                continue
            row = json.loads(raw)["v2/systemone"]["sarvam-prism"]
            self.assertEqual(row["count"], n)
            self.assertEqual(row["provider"], "Sarvam Token Factory")
            self.assertIsNone(row["prompt_tokens"])
