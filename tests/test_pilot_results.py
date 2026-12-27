from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock
import managed_handoff
import voice_triage


class PilotResults(unittest.TestCase):
    def test_exit_status(self):
        for script, live in [('voice_triage.py', ['--live', '']), ('managed_handoff.py', ['--live'])]:
            for args in ([], live):
                with self.subTest(script=script, args=args):
                    result = subprocess.run([sys.executable, script, *args], env={'PYTHONIOENCODING':'utf-8'},
                                            cwd=Path(__file__).resolve().parents[1],
                                            capture_output=True, encoding='utf-8', timeout=10)
                    self.assertEqual(result.returncode, 1 if args else 0)
                    self.assertIn('Offline', result.stdout)
                    self.assertNotIn('Traceback', result.stderr)

    def test_voice_marker(self):
        for text in ['HTTPX.', 'लाइन 8 पर httpx।', '“httpx”']:
            self.assertTrue(voice_triage.mentions_httpx(text))
        for text in ['httpx2', 'httpx-socks', 'my_httpx', 'httpx.client', 'httpx[cli]']:
            self.assertFalse(voice_triage.mentions_httpx(text))

    def test_handoff_rejects_lookalikes(self):
        for text in ['tests/test_client.py:80 httpx dependency-review',
                     'tests/test_client.py:8 httpx2 dependency-review',
                     'tests/test_client.py:8 httpx dependency-review-old',
                     'other/tests/test_client.py:8 httpx dependency-review']:
            send = Mock(side_effect=['conversation', text])
            self.assertEqual(managed_handoff.handoff('agent', 'test', send), managed_handoff.LOCAL)

    def test_markdown_emphasis(self):
        for mark in ['_', '__', '___']:
            reply = ' '.join(mark + token + mark for token in
                             ['tests/test_client.py:8', 'httpx', 'dependency-review'])
            self.assertTrue(voice_triage.mentions_httpx(reply))
            send = Mock(side_effect=['conversation', reply])
            self.assertNotEqual(managed_handoff.handoff('agent', 'test', send), managed_handoff.LOCAL)
        for token in ['my_httpx_client', '_httpx_old', 'foo__httpx__', '_httpx_-socks', '_httpx_.client']:
            self.assertFalse(voice_triage.mentions_httpx(token))

    def test_punctuation_inside_emphasis(self):
        reply = '_tests/test_client.py:8,_ __httpx.__ ___dependency-review!___'
        self.assertTrue(voice_triage.mentions_httpx('_httpx._'))
        send = Mock(side_effect=['conversation', reply])
        self.assertNotEqual(managed_handoff.handoff('agent', 'test', send), managed_handoff.LOCAL)
        for wrong in ['_httpx.client_', '_httpx-socks._', '_httpx._suffix']:
            self.assertFalse(voice_triage.mentions_httpx(wrong))
