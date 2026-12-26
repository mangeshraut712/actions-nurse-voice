"""Run with Python 3 from checks/verify_offline.py. No dependencies."""
import os
from pathlib import Path
import sys
import tempfile

def offline_only(event, args):
    # Reject socket creation itself, before any provider can reuse a connection.
    # This guards the walkthrough against accidental calls, not untrusted code.
    if event.startswith("socket."):
        raise RuntimeError("Unexpected network operation during offline verification")

def require(condition, message):
    if not condition:
        raise SystemExit("FAIL — " + message)

def verify():
    sys.addaudithook(offline_only)
    os.environ.pop("SARVAM_API_KEY", None)
    with tempfile.TemporaryDirectory() as empty:
        os.environ["VOICE_CONFIG"] = empty
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import server

        require(not server.keyed(), "Expected keyless execution")
        evidence = "ModuleNotFoundError: No module named 'httpx'"
        sample = {"log": "Running tests\n" + evidence, "lang": "hi-IN"}
        diagnosis = server.dispatch("/api/diagnose", sample)
        require(diagnosis["kind"] == "python" and diagnosis["line"] == 2, "Evidence line")
        require(len(diagnosis["scripts"]) == 10 and all("httpx" in s for s in diagnosis["scripts"].values()), "Identifier preservation")
        print("Line 2 •", evidence)
        print(diagnosis["script"])
        print("httpx preserved in all 10 language scripts")
        for short, regional in server.LANGUAGE_CODES.items():
            localized = server.dispatch("/api/prism/diagnose", dict(sample, lang=regional))
            require(localized["briefing"] == diagnosis["scripts"][short], regional)
        print("Prism returned the matching briefing for all 10 regional codes")
        plan = server.dispatch("/api/prism/diagnose", sample)
        require(plan["routing"] == {"mode": "local", "choice": "human_review", "confidence": None}, "Expected manual review")
        print("No live routing • human review required")
        handoff = server.dispatch("/api/cowork", sample)
        require(handoff["mode"] == "offline" and evidence in handoff["markdown"], "Handoff evidence")
        print("Offline handoff retains the matching line")
        # Swap just the package. Evidence must change and the recorded example must disappear.
        other = evidence.replace("httpx", "pandas")
        custom = dict(sample, log=sample["log"].replace(evidence, other))
        diagnosis = server.dispatch("/api/diagnose", custom)
        require(diagnosis["line"] == 2 and all(
            "httpx" not in text and "pandas" not in text for text in diagnosis["scripts"].values()
        ), "Unexpected package in fixed speech")
        handoff = server.dispatch("/api/cowork", custom)
        require(other in handoff["markdown"] and "httpx" not in handoff["markdown"], "Stale sample")
        require("python -m pip list" in handoff["markdown"], "Expected dependency inspection")
        print("Changed module • pandas retained in evidence • fixed speech • python -m pip list")
        stress = server.dispatch("/api/stress-test", {"lang":"hi-IN"})
        require(stress["mode"] == "offline" and len(stress["probes"]) == 3 and stress["passed"] and stress["score"] == "251/251", "Stress probes or offline matrix")
        print("PASS • 3 local probes • 251/251 offline checks")
        print("This verifies local behavior only. Live models and speech are outside this check.")

if __name__ == "__main__":
    verify()
