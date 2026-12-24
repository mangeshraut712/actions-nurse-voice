"""Loopback-only demo. Raw excerpts never enter the speech client."""
import base64
import io
import json
import os
import secrets
import time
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


def api_key():
    try:
        key = (CONFIG / "key").read_text().strip()
        if key and key.isascii() and key.isprintable():
            return key
    except (OSError, ValueError):
        pass
    raise VoiceError("setup")


def settings():
    try:
        key = api_key()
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
    return speak_text(SCRIPTS[kind][lang], lang, key, config)


def speak_text(text, lang, key, config):
    payload = dict(text=text, language_code=f"{lang}-IN",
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



LANGUAGES = {"mr": "Marathi", "hi": "Hindi", "en": "English"}
turns = {}
turn_lock = threading.Lock()


def request_json(path, body, content_type):
    key = api_key()
    req = urllib.request.Request("https://api.sarvam.ai/" + path, body,
                                 {"api-subscription-key": key, "Content-Type": content_type})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=45) as response:
            return json.loads(response.read(256000))
    except urllib.error.HTTPError as exc:
        raise VoiceError({401: "auth", 402: "balance", 403: "access",
                          429: "limit"}.get(exc.code, "service")) from None
    except Exception:
        raise VoiceError("service") from None


def transcribe(lang, encoded):
    if lang not in LANGUAGES or not isinstance(encoded, str):
        raise ValueError
    audio = base64.b64decode(encoded, validate=True)
    if len(audio) > 2_000_000 or len(audio) < 44:
        raise ValueError
    if audio.startswith(b"\x1aE\xdf\xa3"):
        ext = "webm"
    elif audio[4:8] == b"ftyp":
        ext = "mp4"
    elif audio.startswith(b"RIFF") and audio[8:12] == b"WAVE":
        ext = "wav"
    else:
        raise ValueError
    boundary = secrets.token_hex(24)
    fields = {"language_code": lang + "-IN", "mode": "transcribe", "model": "saaras:v4"}
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="question.{ext}"\r\nContent-Type: audio/{ext}\r\n\r\n')
    body = "".join(parts).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    obj = request_json("speech-to-text", body, "multipart/form-data; boundary=" + boundary)
    text = obj.get("transcript") if isinstance(obj, dict) else None
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 500:
        raise VoiceError("transcript")
    return {"text": text.strip()}


def lookup(token):
    if not isinstance(token, str):
        raise ValueError
    with turn_lock:
        turn = turns.get(token)
        if not turn or turn[0] <= time.monotonic():
            raise VoiceError("expired")
        return turn[1:]


def ask(kind, lang, question, previous):
    if kind not in SCRIPTS or kind == "unknown" or lang not in LANGUAGES or not isinstance(question, str):
        raise ValueError
    if not question.strip() or len(question) > 500:
        raise ValueError
    clues = {"python": "Python raised ModuleNotFoundError during a CI run.",
             "typescript": "TypeScript reported a missing named export.",
             "npm": "The npm lockfile and project manifest may differ.",
             "disk": "The runner reported no space left."}
    prompt = (f"Respond only in {LANGUAGES[lang]} using its native script. "
              "You are a CI debugging coach. Your only evidence is this generic clue: "
              + clues[kind] +
              " Answer only related questions in two short spoken sentences under 300 characters. "
              "Offer one safe inspection and how to interpret it. No commands, code, formatting, "
              "links or secrets. Never assume a specific cause, file, name or access to the log. "
              "If the clue is insufficient ask for the first sanitized error.")
    prompt += " Focus on ONE check. Use at most 30 words. Never request raw logs."
    if lang == "mr":
        prompt += " In Marathi use बिल्ड or जॉब for a CI job, never नोकरी."
    if kind == "python":
        prompt += " Compare the package installation environment with the test interpreter."
    messages = [{"role": "system", "content": prompt}]
    if previous is not None:
        last_kind, last_lang, q, a = lookup(previous)
        if (last_kind, last_lang) != (kind, lang):
            raise ValueError
        messages.extend([{"role": "user", "content": q}, {"role": "assistant", "content": a}])
    messages.append({"role": "user", "content": question.strip()})
    body = json.dumps(dict(model="sarvam-105b-conversations", messages=messages,
                           max_tokens=240, temperature=0.2)).encode()
    obj = request_json("v2/chat/completions", body, "application/json")
    try:
        choice = obj["choices"][0]
        answer = choice["message"]["content"].strip()
        if not 0 < len(answer) <= 500 or choice.get("finish_reason") == "length":
            raise VoiceError("answer")
    except (TypeError, KeyError, AttributeError, IndexError):
        raise VoiceError("answer") from None
    token = secrets.token_urlsafe(24)
    with turn_lock:
        now = time.monotonic()
        while turns and (len(turns) >= 32 or next(iter(turns.values()))[0] <= now):
            turns.pop(next(iter(turns)))
        turns[token] = (now + 600, kind, lang, question.strip(), answer)
    return {"answer": answer, "turn": token}


def dispatch(route, data):
    if not isinstance(data, dict):
        raise ValueError
    if route == "/transcribe" and set(data) == {"lang", "audio"}:
        return transcribe(data["lang"], data["audio"])
    if route == "/ask" and set(data) == {"kind", "lang", "question", "previous"}:
        return ask(**data)
    if route == "/listen" and set(data) == {"turn"}:
        _, lang, _, answer = lookup(data["turn"])
        return speak_text(answer, lang, *settings())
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
            if not 0 < size <= (2700000 if self.path == "/transcribe" else 65536) or self.headers.get_content_type() != "application/json":
                raise ValueError
            result = dispatch(self.path, json.loads(self.rfile.read(size)))
        except (ValueError, TypeError, RecursionError):
            return self.send_data({"error": "invalid"}, 400)
        except VoiceError as exc:
            return self.send_data({"error": str(exc)}, 503)
        self.send_data(result, mime="audio/wav" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    ThreadingHTTPServer((os.getenv("BIND", "127.0.0.1"), PORT), Handler).serve_forever()
