import base64
import json
import os
import unittest
from unittest.mock import patch

import server
from copybook import LANGUAGES


class ConversationTests(unittest.TestCase):
    def setUp(self):
        server.turns.clear()
        self.addCleanup(server.turns.clear)
        mock = patch("server.request_json")
        self.request = mock.start()
        self.addCleanup(mock.stop)
        self.request.return_value = {"choices": [{"message": {"content": "Check the folder."}}]}
        self.payload = dict(kind="python", lang="en", question="What first?", previous=None)

    def test_local_log_boundary_and_single_turn_memory(self):
        sentinel = "private-project"
        result = server.dispatch("/diagnose", {"log": f"ModuleNotFoundError: No module named '{sentinel}'"})
        self.request.assert_not_called()
        self.payload["kind"] = result["kind"]
        for text in ["First?", "Second?", "Third?"]:
            self.payload["question"] = text
            data = server.dispatch("/ask", self.payload)
            self.payload["previous"] = data["turn"]
        for call in self.request.call_args_list:
            self.assertNotIn(sentinel.encode(), call.args[1])
        path, body, _ = self.request.call_args.args
        self.assertEqual(path, "v2/chat/completions")
        self.assertEqual([m["content"] for m in json.loads(body)["messages"][1:]],
                         ["Second?", "Check the folder.", "Third?"])

    def test_invalid_questions_never_sent(self):
        for changes in [dict(log="private"),dict(question=" "),dict(question="x"*501),
                        dict(kind="none"),dict(kind="unknown"),dict(lang="other"),dict(previous=5)]:
            with self.assertRaises(ValueError):
                server.dispatch("/ask", {**self.payload, **changes})
        self.request.assert_not_called()

    def test_wrong_context(self):
        token = server.dispatch("/ask", self.payload)["turn"]
        for changes in [dict(lang="mr"), dict(kind="disk")]:
            with self.assertRaises(ValueError):
                server.dispatch("/ask", {**self.payload, **changes, "previous": token})
        self.assertEqual(self.request.call_count, 1)

    @patch("server.settings", return_value=("dummy", {}))
    @patch("server.speak_text", return_value=b"clip")
    def test_only_server_answer_can_be_spoken(self, speak, settings):
        token = server.dispatch("/ask", self.payload)["turn"]
        server.turns.clear()
        self.assertEqual(server.dispatch("/listen", {"turn": token}), b"clip")
        speak.assert_called_once_with("Check the folder.", "en", "dummy", {})
        with self.assertRaises(ValueError):
            server.dispatch("/listen", {"turn": token, "text": "client text"})
        server.turns.clear()
        with patch("server.time.time", return_value=10**12):
            with self.assertRaisesRegex(server.VoiceError, "expired"):
                server.dispatch("/listen", {"turn": token})

    def test_incomplete_answer(self):
        for value in [{}, {"choices":[]}, {"choices":[{"message":{"content":"x"*501}}]},
                      {"choices":[{"message":{"content":"partial"}, "finish_reason":"length"}]}]:
            self.request.return_value = value
            with self.assertRaisesRegex(server.VoiceError,"answer"):
                server.dispatch("/ask", self.payload)
        self.assertFalse(server.turns)

    def test_transcription_contract(self):
        self.request.return_value = {"transcript": " नमस्कार "}
        for lang in LANGUAGES:
            for header in (b"RIFF0000WAVE", b"\x1aE\xdf\xa3", b"0000ftyp"):
                raw = header + bytes(50)
                data = dict(lang=lang, audio=base64.b64encode(raw).decode())
                self.assertEqual(server.dispatch("/transcribe", data), {"text":"नमस्कार"})
                path, body, mime = self.request.call_args.args
                self.assertEqual(path,"speech-to-text")
                self.assertIn((lang+"-IN").encode(), body)
                self.assertIn(raw, body)
                self.assertIn(b"saaras:v4", body)
                self.assertTrue(mime.startswith("multipart/form-data; boundary="))

    def test_invalid_recordings(self):
        for encoded in ["!", "", base64.b64encode(bytes(100)).decode(),
                        base64.b64encode(b"RIFF0000WAVE" + bytes(2000000)).decode()]:
            with self.assertRaises(ValueError):
                server.dispatch("/transcribe", {"audio":encoded,"lang":"hi"})
        self.request.assert_not_called()

    def test_chat_key_independent_of_private_voice_config(self):
        with patch.dict(os.environ, {"SARVAM_API_KEY": "", "VERCEL": ""}, clear=False), \
                patch("server.Path.read_text", side_effect=[FileNotFoundError(),
                                                        "test-only", "test-only", FileNotFoundError()]):
            with self.assertRaisesRegex(server.VoiceError, "setup"):
                server.api_key()
            self.assertEqual(server.api_key(), "test-only")
            with self.assertRaisesRegex(server.VoiceError, "setup"):
                server.settings()

    def test_system_prompt_preserves_latin_identifiers(self):
        server.dispatch("/api/ask", {**self.payload, "lang": "ta"})
        body = json.loads(self.request.call_args.args[1])
        prompt = body["messages"][0]["content"]
        self.assertIn("Latin script", prompt)
        self.assertIn("httpx", prompt)
        self.assertIn("TS2305", prompt)
        self.assertIn("Tamil", prompt)
        self.assertEqual(body["model"], "sarvam-105b-conversations")
