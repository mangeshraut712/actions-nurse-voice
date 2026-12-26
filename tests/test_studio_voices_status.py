"""Content Studio GET /voices empty-list wording and README judge path."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StudioVoicesStatusTests(unittest.TestCase):
    def test_empty_live_list_reads_as_success_and_named_voices_stay_listed(self):
        script = subprocess.run(
            ["node", "tests/studio_voices_status.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("studio voices status checks passed", script.stdout)

    def test_readme_opens_with_the_judge_path_and_current_speech_model(self):
        readme = (ROOT / "README.md").read_text()
        self.assertTrue(readme.index("Judges start here (60 seconds)") < readme.index("## Verify without a key"))
        self.assertIn("https://actions-nurse-voice.vercel.app/", readme)
        self.assertIn("https://actions-nurse-voice.vercel.app/api/status", readme)
        self.assertIn("60-Second Judge Check", readme)
        self.assertIn("replay.html", readme)
        self.assertIn("https://github.com/mangeshraut712/actions-nurse-voice/blob/main/demo.mp4", readme)
        walkthrough = readme.split("## 90-Second Judge Walkthrough", 1)[1].split("## ", 1)[0]
        self.assertIn("`bulbul:v4-flash`", walkthrough)
        self.assertNotIn("`bulbul:v3`", walkthrough)
