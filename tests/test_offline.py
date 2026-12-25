import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from checks import offline


class OfflineReplayTests(unittest.TestCase):
    def test_invalid_replay_json_has_clear_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'replay.html').write_text('const data = {broken};', encoding='utf-8')
            with patch.object(offline, 'ROOT', root):
                with self.assertRaisesRegex(RuntimeError, 'Replay data is invalid JSON'):
                    offline.check_replay(root)

    def test_probe_without_audio_has_clear_diagnostic(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = {lang: {'question': 'YQ==', 'answer': 'YQ=='} for lang in offline.LANGUAGES}
            (root / 'replay.html').write_text('const data = ' + json.dumps(data) + ';', encoding='utf-8')
            with patch.object(offline, 'ROOT', root), \
                 patch.object(offline.subprocess, 'check_output', return_value=b'{"streams":[],"format":{"duration":"1"}}'):
                with self.assertRaisesRegex(RuntimeError, 'Invalid en question clip'):
                    offline.check_replay(root)
