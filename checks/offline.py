"""Verify the recorded replay and local app without a key or provider calls."""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server

LANGUAGES = {"en", "mr", "hi"}
CASES = [
    ("python", 2, "Run python -m pytest\nModuleNotFoundError: No module named 'httpx'"),
    ("typescript", 2, 'Run npm run build\nsrc/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".'),
    ("npm", 3, "Run npm ci\nnpm error code EUSAGE\nnpm error Missing: lodash@4.17.21 from lock file"),
    ("disk", 3, "Run npm run build\nWriting output…\nError: ENOSPC: no space left on device, write"),
    ("unknown", None, "Run ./build.sh\nProcess completed with exit code 1."),
]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_replay(folder):
    html = (ROOT / "replay.html").read_text(encoding="utf-8")
    match = re.search(r"const data = (\{.*\});", html)
    require(match is not None, "Replay data missing")
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise RuntimeError("Replay data is invalid JSON") from exc
    require(set(data) == LANGUAGES, "Unexpected replay languages")
    for lang, item in sorted(data.items()):
        for role in ("question", "answer"):
            clip = folder / f"{lang}-{role}.mp3"
            clip.write_bytes(base64.b64decode(item[role], validate=True))
            probe = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries",
                "stream=codec_name:format=duration", "-of", "json", str(clip)
            ], timeout=30))
            streams = probe.get("streams") or []
            duration = float(probe.get("format", {}).get("duration", 0))
            require(bool(streams) and streams[0].get("codec_name") == "mp3" and duration > 0,
                    f"Invalid {lang} {role} clip")
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(clip),
                "-map", "0:a:0", "-f", "null", "-"
            ], check=True, timeout=30)
            print(f"PASS replay {lang} {role}: {duration:.3f}s")


def request(http, route, body=None):
    port = http.server_address[1]
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        if body is None:
            connection.request("GET", route)
        else:
            connection.request("POST", route, json.dumps(body), {
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{port}",
            })
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def check_app(folder):
    config = folder / "empty-config"
    config.mkdir()
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
        with patch.dict(os.environ, {"SARVAM_API_KEY": ""}), \
             patch.object(server, "PORT", http.server_address[1]), \
             patch.object(server, "CONFIG", config), \
             patch("server.urllib.request.build_opener",
                   side_effect=RuntimeError("Provider calls disabled")) as provider:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                for route in ("/", "/app.js", "/style.css"):
                    status, _ = request(http, route)
                    require(status == 200, f"{route}: HTTP {status}")
                status, body = request(http, "/status")
                state = json.loads(body)
                require(status == 200 and state["configured"] is False and state["keyed"] is False,
                        "Expected unconfigured local app")
                print("PASS static assets and keyless status")

                for kind, line, log in CASES:
                    status, body = request(http, "/diagnose", {"log": log})
                    require(status == 200, f"{kind}: HTTP {status}")
                    diagnosis = json.loads(body)
                    require((diagnosis["kind"], diagnosis["line"]) == (kind, line),
                            f"{kind}: unexpected diagnosis {diagnosis['kind']} at {diagnosis['line']}")
                    scripts = diagnosis["scripts"]
                    require(set(scripts) == set(server.LANG_KEYS) and all(scripts.values()),
                            f"{kind}: missing localized script")
                    print(f"PASS diagnose {kind}: line {line}")

                status, body = request(http, "/speak", {"kind": "python", "lang": "mr"})
                require(status == 503 and json.loads(body) == {"error": "setup"},
                        "Expected keyless speech setup response")
                print("PASS keyless speech fallback")
                provider.assert_not_called()
            finally:
                http.shutdown()
                worker.join()


def main():
    with tempfile.TemporaryDirectory(prefix="actions-nurse-offline-") as temporary:
        folder = Path(temporary)
        check_replay(folder)
        check_app(folder)
    print("PASS offline verification: 6 clips, 5 diagnoses, no provider calls")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
