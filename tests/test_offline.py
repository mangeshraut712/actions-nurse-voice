import json
import unittest
from pathlib import Path
from unittest.mock import patch

from checks import offline


class OfflineReplayTests(unittest.TestCase):
    def test_invalid_replay_json_has_clear_diagnostic(self):
        root = Path('/recorded-fixture')
        with patch.object(offline, 'ROOT', root), \
             patch.object(Path, 'read_text', return_value='const data = {broken};'):
            with self.assertRaisesRegex(RuntimeError, 'Replay data is invalid JSON'):
                offline.check_replay(root)

    def test_probe_without_audio_has_clear_diagnostic(self):
        root = Path('/recorded-fixture')
        data = {lang: {'question': 'YQ==', 'answer': 'YQ=='} for lang in offline.LANGUAGES}
        replay = 'const data = ' + json.dumps(data) + ';'
        with patch.object(offline, 'ROOT', root), \
             patch.object(Path, 'read_text', return_value=replay), \
             patch.object(Path, 'write_bytes') as write_bytes, \
             patch.object(offline.subprocess, 'check_output', return_value=b'{"streams":[],"format":{"duration":"1"}}'):
            with self.assertRaisesRegex(RuntimeError, 'Invalid en question clip'):
                offline.check_replay(root)
            write_bytes.assert_called_once_with(b'a')
