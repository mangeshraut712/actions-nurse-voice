import unittest
from unittest.mock import Mock
from managed_handoff import LOCAL, PROMPT, handoff, read_turn


class ManagedHandoff(unittest.TestCase):
    def test_one_turn(self):
        send = Mock(side_effect=["conversation", "tests/test_client.py:8 httpx dependency-review"])
        self.assertTrue(handoff("agent", "test", send).startswith("Managed agent"))
        first, second = send.call_args_list
        self.assertEqual(first.args[:2], ("/v1/conversations", {"agentId": "agent"}))
        self.assertEqual(second.args[0], "/v1/responses")
        self.assertEqual(second.args[1]["id"], "conversation")
        self.assertEqual(second.args[1]["message"]["parts"][0]["text"], PROMPT)

    def test_default(self):
        send = Mock()
        self.assertEqual(handoff("", "", send), LOCAL)
        send.assert_not_called()

    def test_fallback(self):
        for sequence in ([TimeoutError()], [""], ["session", "unrelated"], ["session", ValueError()]):
            self.assertEqual(handoff("agent", "test", Mock(side_effect=sequence)), LOCAL)

    def test_completed_stream_only(self):
        delta = b'data: {"type":"text-delta","delta":"httpx"}'
        stop = b'data: {"type":"finish","finishReason":"stop"}'
        done = b'data: [DONE]'
        self.assertEqual(read_turn([b": ping", delta, stop, done]), "httpx")
        for lines in ([delta, done], [delta, stop], [stop, done],
                      [delta, b'data: {"type":"error"}', stop, done]):
            with self.assertRaises(ValueError):
                read_turn(lines)

    def test_stream_allows_keepalive_margin(self):
        from unittest.mock import patch
        from managed_handoff import post
        with patch("managed_handoff.http.client.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.readline.side_effect = [b": ping", b'data: {"type":"text-delta","delta":"ok"}',
                b'data: {"type":"finish","finishReason":"stop"}', b'data: [DONE]']
            self.assertEqual(post("/v1/responses", {}, "fixture"), "ok")
            self.assertGreater(connection.call_args.kwargs["timeout"], 15)
            connection.return_value.close.assert_called_once()

    def test_large_conversation_metadata_preserves_session(self):
        import io
        import json
        from unittest.mock import patch
        from managed_handoff import post
        raw = json.dumps({"metadata": "x" * 12000, "id": "session"}).encode()
        with patch("managed_handoff.http.client.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 201
            response.read.side_effect = io.BytesIO(raw).read
            self.assertEqual(post("/v1/conversations", {}, "fixture"), "session")
            connection.return_value.close.assert_called_once()
