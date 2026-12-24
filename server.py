"""Loopback-only demo. Raw excerpts never enter the speech client."""
import base64
import io
import json
import os
import threading
import urllib.error
import urllib.request
import wave
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from copybook import SCRIPTS
from rules import diagnose

ROOT = Path(__file__).parent
CONFIG = Path(os.getenv("VOICE_CONFIG", "/run/voice"))
PORT = int(os.getenv("PORT", "8787"))
lock = threading.Lock()


class VoiceError(Exception):
    pass


def settings():
    try:
        key = (CONFIG / "key").read_text().strip()
        data = json.loads((CONFIG / "settings.json").read_text())
        fields = [key, data["model"], *(data["voices"][k] for k in ("en", "mr", "hi"))]
        if all(isinstance(x, str) and x.isascii() and x.isprintable() and x.strip() for x in fields):
            return key, data
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise VoiceError("setup")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


@lru_cache(maxsize=15)
def synthesize(kind, lang):
    key, config = settings()
    payload = dict(text=SCRIPTS[kind][lang], language_code=f"{lang}-IN",
                   model=config["model"], speaker=config["voices"][lang])
    req = urllib.request.Request("https://api.sarvam.ai/text-to-speech",
                                 json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", "api-subscription-key": key})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as res:
            obj = json.loads(res.read(8_000_000))
        clip = base64.b64decode(obj["audios"][0], validate=True)
        with wave.open(io.BytesIO(clip), "rb") as wav:
            frames = wav.getnframes()
            if frames < wav.getframerate() // 3 or len(wav.readframes(frames)) != frames * wav.getsampwidth() * wav.getnchannels():
                raise VoiceError("audio")
        return clip
    except urllib.error.HTTPError as error:
        raise VoiceError({401: "auth", 403: "access", 402: "balance", 429: "limit",
                          400: "request", 422: "request"}.get(error.code, "service")) from None
    except Exception:
        raise VoiceError("service") from None


def dispatch(route, data):
    if not isinstance(data, dict):
        raise ValueError
    if route == "/diagnose" and set(data) == {"log"}:
        log = data["log"]
        if not isinstance(log, str) or not log.strip() or len(log) > 12000:
            raise ValueError
        kind, line = diagnose(log)
        return {"kind": kind, "line": line, "scripts": SCRIPTS[kind]}
    if route == "/speak" and set(data) == {"kind", "lang"}:
        kind, lang = data["kind"], data["lang"]
        if kind not in SCRIPTS or lang not in SCRIPTS[kind]:
            raise ValueError
        with lock:
            return synthesize(kind, lang)
    raise ValueError


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, value, status=200, mime="application/json"):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def local(self):
        return self.headers.get("Host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def do_GET(self):
        if not self.local():
            return self.send_data({}, 403)
        if self.path == "/status":
            try:
                settings()
                ready = True
            except VoiceError:
                ready = False
            return self.send_data({"configured": ready})
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
        if self.path not in files:
            return self.send_data({}, 404)
        name, mime = files[self.path]
        self.send_data((ROOT / "public" / name).read_bytes(), mime=mime)

    def do_POST(self):
        if not self.local() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send_data({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                raise ValueError
            result = dispatch(self.path, json.loads(self.rfile.read(size)))
        except (ValueError, TypeError, RecursionError):
            return self.send_data({"error": "invalid"}, 400)
        except VoiceError as exc:
            return self.send_data({"error": str(exc)}, 503)
        self.send_data(result, mime="audio/wav" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    ThreadingHTTPServer((os.getenv("BIND", "127.0.0.1"), PORT), Handler).serve_forever()
