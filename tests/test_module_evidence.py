"""A pasted module is evidence, never speech or a generated shell argument."""
import json
from unittest import TestCase
from unittest.mock import patch

import server
from copybook import LANGUAGES, PYTHON_MODULE, SCRIPTS

ERROR = "ModuleNotFoundError: No module named 'pandas'"
SAMPLE = ERROR.replace("pandas", "httpx")


class ModuleEvidence(TestCase):
    def test_first_match_and_case_are_significant(self):
        self.assertEqual(set(PYTHON_MODULE), set(LANGUAGES))
        for error in (ERROR, SAMPLE.replace('httpx', 'HTTPX'), SAMPLE.replace('httpx', 'httpx.api')):
            log = 'collecting\n##[error]' + error + ' ' + SAMPLE
            for lang in LANGUAGES:
                result = server.diagnose_request(dict(log=log, lang=lang))
                self.assertEqual(result['line'], 2)
                self.assertEqual(result['script'], PYTHON_MODULE[lang])
                self.assertNotIn('httpx', result['script'])
        sample = SAMPLE.replace("'", '"') + '\n' + ERROR
        self.assertEqual(server.diagnosis_payload(sample)['scripts'], SCRIPTS['python'])

    @patch('server.keyed', return_value=False)
    def test_evidence_and_reviewed_checks(self, _):
        data = dict(log=ERROR, lang='hi')
        for route in ('prism/diagnose', 'cowork'):
            result = server.dispatch('/api/' + route, data)
            self.assertEqual(result['evidence_line'], ERROR)
            self.assertNotIn('httpx', json.dumps(result))
            self.assertIn('python -m pip list', json.dumps(result))
        brief = server.dispatch('/api/content-studio/brief', dict(kind='python', lang='hi', evidence=ERROR, line=1))
        self.assertIn(ERROR, brief['markdown'])
        self.assertNotIn('httpx', brief['markdown'])
        self.assertEqual(brief['spoken_summary'], PYTHON_MODULE['hi'])
        report = server.dispatch('/api/analyze-document', dict(filename='ci.log', content=ERROR))
        self.assertEqual(report['scripts'], PYTHON_MODULE)
        plan = server.dispatch('/api/prism/diagnose', dict(log='start', report=ERROR, lang='en'))
        self.assertEqual(plan['briefing'], PYTHON_MODULE['en'])

    @patch('server.keyed', return_value=False)
    def test_agent_keeps_incidents_separate(self, _):
        turn = dict(kind='python-module', lang='hi', question='Next check?')
        result = server.dispatch('/api/voice-agent/turn', turn)
        self.assertEqual(result['answer'], PYTHON_MODULE['hi'])
        with self.assertRaises(ValueError):
            server.dispatch('/api/voice-agent/turn', dict(turn, kind='python', session=result['session']))

    def test_only_fixed_speech_crosses_boundary(self):
        server.synthesize.cache_clear()
        self.addCleanup(server.synthesize.cache_clear)
        with patch('server.settings', return_value=(None, {})), patch('server.speak_text') as speak:
            server.dispatch('/api/speak', dict(kind='python-module', lang='en'))
            speak.assert_called_once_with(PYTHON_MODULE['en'], 'en', None, {})
            with self.assertRaises(ValueError):
                server.dispatch('/api/speak', dict(kind='pandas', lang='en'))

    @patch('server.keyed', return_value=True)
    def test_model_cannot_reintroduce_sample(self, _):
        data = dict(log=ERROR, lang='en')
        with patch('server._cowork_chat', return_value={'handoff_summary': 'Install httpx.'}), \
                patch('server.managed_agents_status', return_value={
                    'managed_agents_connected': False, 'managed_agents_count': 0,
                    'managed_agents_mode': 'offline'}):
            workspace = server.dispatch('/api/cowork', data)
            self.assertEqual(workspace['mode'], 'offline')
            self.assertNotIn('httpx', json.dumps(workspace))
        chat = {'choices': [{'message': {'content': '{"briefing":"Check httpx"}'}}]}
        with patch('server.prism_routing', return_value={}), patch('server.request_json', return_value=chat):
            plan = server.dispatch('/api/prism/diagnose', data)
            self.assertEqual(plan['mode'], 'local')
            self.assertEqual(plan['briefing'], PYTHON_MODULE['en'])

    def test_sample_guard_respects_package_boundaries(self):
        for name in ('pytest-httpx', 'httpx_sse', 'httpx.api', 'myhttpx', 'my.httpx'):
            server.reject_sample_leak('python-module', {'answer': f'Check {name}.'})
        for text in ('Install httpx.', 'Check `httpx`', 'pip show HTTPX', 'Missing httpx!'):
            with self.assertRaises(server.VoiceError):
                server.reject_sample_leak('python-module', {'answer': text})

    def test_native_script_and_whitespace_do_not_hide_sample(self):
        for text in ('Check\nhttpx', 'Try\thttpx', 'httpxको', 'httpx-ला', 'मेंhttpx', 'httpxలో'):
            with self.subTest(text=text), self.assertRaises(server.VoiceError):
                server.reject_sample_leak('python-module', {'checks': [None, {'action': text}]})
            server.reject_sample_leak('python', {'answer': text})

    def test_punctuation_runs_separate_advice_from_package(self):
        for text in ('httpx...check', 'try--httpx', 'HTTPX--then', 'install...httpx'):
            with self.subTest(text=text), self.assertRaises(server.VoiceError):
                server.reject_sample_leak('python-module', text)
