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
