import json
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import patch
from urllib.error import HTTPError

import server
from copybook import LANGUAGES, SCRIPTS


class VoiceTests(unittest.TestCase):
    def test_first_match(self):
        for line, kind in [
            ("ModuleNotFoundError: No module named 'demo'", "python"),
            ("error TS2305: missing", "typescript"),
            ("npm error Missing: name@1 from lock file", "npm"),
            ("npm ERR! Missing: name@1 from lock file", "npm"),
            ("No space left on device", "disk"),
        ]:
            with self.subTest(kind=kind):
                self.assertEqual(server.diagnose("start\r\n\033[31m"+line+"\033[0m\nENOSPC"), (kind, 2))

    def test_unknown(self):
        self.assertEqual(server.diagnose("exit 1"), ("unknown", None))

    def test_templates(self):
        self.assertEqual(len(server.SCRIPTS), 5)
        expected = set(LANGUAGES)
        self.assertEqual(expected, {"en", "hi", "mr", "bn", "ta", "te", "gu", "kn", "ml", "pa"})
        for scripts in server.SCRIPTS.values():
            self.assertEqual(set(scripts), expected)
            self.assertTrue(all(0 < len(s) <= 500 for s in scripts.values()))

    def test_input_limits(self):
        for log in [" ", 1, None, "x"*12001]:
            with self.assertRaises(ValueError):
                server.dispatch("/diagnose", {"log":log})

    def test_forbidden_text(self):
        for data in [dict(kind="disk",lang="hi",text="private"),
                     dict(kind="disk",lang="es"),dict(kind="private",lang="hi")]:
            with self.assertRaises(ValueError):
                server.dispatch("/speak", data)

    @patch("server.settings",return_value=("fake",dict(model="test",voices=dict(mr="example"))))
    @patch("server.urllib.request.build_opener")
    def test_request(self, opener, settings):
        failure = HTTPError("test",401,"private",{},None)
        opener.return_value.open.side_effect = failure
        d = server.dispatch("/diagnose", {"log":"private ENOSPC"})
        self.assertNotIn("private", json.dumps(d))
        with self.assertRaisesRegex(server.VoiceError,"^auth$"):
            server.dispatch("/speak",dict(kind=d["kind"],lang="mr"))
        req = opener.return_value.open.call_args.args[0]
        self.assertEqual(json.loads(req.data),dict(model="test",language_code="mr-IN",
                         speaker="example",text=server.SCRIPTS["disk"]["mr"]))

    def test_loopback(self):
        http = server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        threading.Thread(target=http.serve_forever,daemon=True).start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        for route,status in [("/",200),("/app.js",200),("/style.css",200),("/copybook.json",200),
                             ("/indic.json",200),("/status.json",200),("/api/status",200),("/replay.html",200),
                             ("/key",404),("/settings.json",404),("/diagnose",403)]:
            c = HTTPConnection(*http.server_address)
            c.request("POST" if route=="/diagnose" else "GET",route,headers={"Host":f"localhost:{server.PORT}"})
            r = c.getresponse()
            self.assertEqual(r.status,status, route)
            self.assertEqual(r.getheader("Cache-Control"),"no-store")
            if route == "/replay.html":
                self.assertIn("unsafe-inline", r.getheader("Content-Security-Policy"))
            r.read()
            c.close()

    def test_latin_identifiers_stay_searchable(self):
        self.assertIn("httpx", SCRIPTS["python"]["ta"])
        self.assertIn("TS2305", SCRIPTS["typescript"]["ml"])
        self.assertIn("package.json", SCRIPTS["npm"]["bn"])
        self.assertIn("ENOSPC", SCRIPTS["disk"]["pa"])
        for lang in LANGUAGES:
            self.assertIn("httpx", SCRIPTS["python"][lang])
            self.assertTrue(SCRIPTS["python"][lang].isascii() is False or lang == "en")
