"""Keyless judge checks for independent routing and localization evidence."""
import json
import unittest
from unittest.mock import patch

import server

LOG = "private-team-42\nModuleNotFoundError: No module named 'private_module'"


class RoutingTests(unittest.TestCase):
    def test_prism_sends_only_categories_and_keeps_the_evidence_local(self):
        def fake(path, body, content_type, **kwargs):
            self.assertNotIn(b"private", body)
            if path == "v2/chat/completions":
                raise server.VoiceError("service")
            self.assertEqual(path, "v2/systemone")
            payload = json.loads(body)
            self.assertEqual(payload["model"], "sarvam-prism")
            self.assertEqual(payload["state"], {"failure": "missing-python-module", "report": None})
            self.assertIn("dependencies", payload["questions"]["owner"]["criteria"])
            return {"model": "sarvam-prism", "answers": {"owner": {
                "type": "choice", "choice": "dependencies", "confidence": 0.91}}}

        with patch("server.keyed", return_value=True), patch("server.request_json", side_effect=fake):
            plan = server.prism_diagnose(LOG, "", "hi")
        self.assertEqual(plan["routing"]["mode"], "live")
        self.assertEqual(plan["routing"]["choice"], "dependencies")
        self.assertEqual(plan["mode"], "local")
        self.assertEqual(plan["line"], 2)

    def test_bad_decision_cannot_become_a_live_route(self):
        for choice, confidence in [("execute", 1), ("dependencies", True),
                                   ("dependencies", 2), ("dependencies", float("nan"))]:
            response = {"model": "sarvam-prism", "answers": {"owner": {
                "type": "choice", "choice": choice, "confidence": confidence}}}
            with patch("server.keyed", return_value=True), patch("server.request_json", return_value=response):
                plan = server.prism_diagnose(LOG, "", "en")
            self.assertEqual(plan["routing"]["mode"], "fallback")
            self.assertEqual(plan["routing"]["choice"], "human_review")

    def test_no_key_or_no_match_makes_no_calls(self):
        for keyed, log in [(False, LOG), (True, "unrecognized failure")]:
            with patch("server.keyed", return_value=keyed), patch("server.request_json") as call:
                plan = server.prism_diagnose(log, "", "en")
            call.assert_not_called()
            self.assertEqual(plan["routing"]["mode"], "local")
