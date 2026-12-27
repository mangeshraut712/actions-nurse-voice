import asyncio
import io
import unittest
import wave
from unittest.mock import AsyncMock
from voice_triage import question, run


class VoicePilot(unittest.IsolatedAsyncioTestCase):
    def test_format(self):
        for rate, size in [(16000, 320), (8000, 320), (16000, 160001), (16000, 0)]:
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as wav:
                wav.setparams((1, 2, rate, 0, 'NONE', ''))
                wav.writeframes(bytes(size*2))
            buf.seek(0)
            if rate == 16000 and size == 320:
                self.assertEqual(question(buf), bytes(640))
            else:
                with self.assertRaises(ValueError):
                    question(buf)

    async def test_stop_on_error(self):
        agent = AsyncMock()
        agent.wait_for_connect.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            await run(agent, b'a', asyncio.Event())
        agent.stop.assert_awaited_once()
        agent.send_audio.assert_not_awaited()

    async def test_frames(self):
        agent = AsyncMock()
        answer = asyncio.Event()
        answer.set()
        self.assertTrue(await run(agent, bytes(644), answer))
        self.assertEqual(agent.send_audio.await_count, 2)
        agent.send_audio.assert_awaited_with(bytes(640))
        agent.stop.assert_awaited_once()

    async def test_failed_stop_preserves_answer(self):
        for error in [TimeoutError(), RuntimeError("stop failed")]:
            agent = AsyncMock()
            agent.stop.side_effect = error
            answer = asyncio.Event()
            answer.set()
            self.assertTrue(await run(agent, b'', answer))
            agent.stop.assert_awaited_once()

    async def test_session_timeout_still_stops(self):
        agent = AsyncMock()
        agent.start.side_effect = asyncio.Event().wait
        with self.assertRaises(TimeoutError):
            await run(agent, b'', asyncio.Event(), timeout=.02)
        agent.stop.assert_awaited_once()
