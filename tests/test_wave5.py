import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCTS = [
    "Saaras", "Dictate", "Document AI", "Sarvam 105B", "Token Factory",
    "Sarvam Prism", "Mayura", "Bulbul", "Voice Agents", "Content Studio", "Cowork",
]
LANGS = ["हिन्दी", "मराठी", "தமிழ்", "తెలుగు", "ಕನ್ನಡ", "বাংলা", "ગુજરાતી", "മലയാളം", "ਪੰਜਾਬੀ", "English"]
STAGES = ["सुनो · Listen", "सोचो · Think", "बोलो · Speak", "भेजो · Ship"]
PRESERVED_IDS = [
    'id="modeBadge"', 'id="status"', 'id="sample"', 'id="sampleChips"', 'id="log"',
    'id="play"', 'id="languages"', 'id="audio"', 'id="script"', 'id="cowork"',
    'id="runCowork"', 'id="coworkOwner"', 'id="runPrism"', 'id="runStudio"',
]


class Wave5UiTests(unittest.TestCase):
    def test_hero_pipeline_and_demo_markup(self):
        html = (ROOT / "public" / "index.html").read_text()
        root = (ROOT / "index.html").read_text()
        css = (ROOT / "public" / "style.css").read_text()
        app = (ROOT / "public" / "app.js").read_text()
        readme = (ROOT / "README.md").read_text()
        for source in (html, root):
            self.assertIn("11 Sarvam Products Live · 10 Indian Languages · 251/251 Evals Passing", source)
            self.assertIn("Run 2:07 AM Live Demo", source)
            self.assertIn('id="runPagerDemo"', source)
            self.assertIn('id="pipeline"', source)
            self.assertIn('id="pipelineDrawer"', source)
            self.assertIn('id="demoLangs"', source)
            self.assertIn('id="pagerLog"', source)
            self.assertIn('id="pagerDiff"', source)
            self.assertIn('id="demoWave"', source)
            self.assertIn('id="demoAudio"', source)
            for token in PRODUCTS + LANGS + STAGES + PRESERVED_IDS:
                self.assertIn(token, source)
        self.assertIn("mountWave5", app)
        self.assertIn("runPagerDemo", app)
        self.assertIn("/api/diagnose", app)
        self.assertIn("/api/speak", app)
        self.assertIn("/api/cowork", app)
        self.assertIn("/api/translate", app)
        self.assertIn("PAGER_LOG", app)
        self.assertIn("httpx==0.28.1", app)
        self.assertIn("pulseProduct", app)
        self.assertIn("evaled.value.score", app)
        self.assertIn("ensureDemoAudio", app)
        self.assertIn("prepareDemoCowork", app)
        self.assertIn("applyStudioBrief", app)
        self.assertIn("showPagerSample", app)
        self.assertIn("seedPagerAnalysis", app)
        self.assertIn("analysisEpoch", app)
        self.assertIn("demoRun", app)
        self.assertIn("pagerDemoSuperseded", app)
        self.assertIn("pagerAnalysisCurrent", app)
        self.assertIn("AudioContext", app)
        self.assertNotIn("api.sarvam.ai", app)
        self.assertIn("#runPagerDemo", css)
        self.assertIn(".pipeline-node", css)
        self.assertIn("#demoWave", css)
        self.assertIn(".trust-bar", css)
        self.assertNotIn("button,select,textarea,input{", css)
        self.assertIn("Run 2:07 AM Live Demo", readme)
        self.assertIn("251/251 Evals Passing", readme)

    def test_frontend_syntax_and_wave5_script(self):
        checked = subprocess.run(
            ["node", "--check", "public/app.js"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        script = subprocess.run(
            ["node", "tests/wave5_frontend.mjs"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(script.returncode, 0, script.stdout + script.stderr)
        self.assertIn("wave5 frontend checks passed", script.stdout)

    def test_server_hotfix_untouched_by_wave5_contract(self):
        server = (ROOT / "server.py").read_text()
        self.assertIn("def cowork_incident(", server)
        self.assertIn("sarvam-105b-conversations", server)


class Wave5PreservedContractTests(unittest.TestCase):
    def test_existing_panels_remain(self):
        html = (ROOT / "public" / "index.html").read_text()
        for token in [
            "Hands-free CI triage", "Content Studio", "Sarvam Prism",
            "Transliterate identifiers", "Document translation",
            "Dictate incident note", "Auto-detect language",
            'id="detect" type="button" disabled',
            'id="dictateRecord" type="button" disabled',
        ]:
            self.assertIn(token, html)
