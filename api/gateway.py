"""Shared Vercel request handling for CI Readback."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import copybook  # noqa: F401  # traced into the Vercel Python bundle
import indic  # noqa: F401
import rules  # noqa: F401
import server
import triage  # noqa: F401
from evals import run_eval  # noqa: F401

RATE_LIMIT = 30
RATE_WINDOW = 600
LOCAL_ROUTES = {"/diagnose", "/status", "/eval-summary", "/copybook", "/prism/diagnose",
                "/content-studio/brief", "/transliterate", "/translate-document",
                "/voice-agent/turn", "/cowork", "/stress-test"}
LARGE_ROUTES = {"/transcribe", "/dictate", "/analyze-document", "/doc-parse",
                "/document-ai", "/translate-document", "/voice-agent/turn", "/voice-clone"}
hits = {}
rate_lock = threading.Lock()


def client_ip(headers, fallback="unknown"):
    forwarded = headers.get("X-Forwarded-For") or headers.get("X-Real-Ip") or ""
    if forwarded:
        return forwarded.split(",")[0].strip() or fallback
    return fallback


def payload_limit(route):
    path = server.canonical_route(route)
    if path == "/voice-clone" or route in {"/voice-clone", "/api/voice-clone"}:
        return 14_000_000
    return 2700000 if path in LARGE_ROUTES or route in LARGE_ROUTES else 65536


def allow_live_request(ip, route):
    path = server.canonical_route(route)
    if path in LOCAL_ROUTES and not server.keyed():
        return True
    if path in {"/diagnose", "/status", "/eval-summary", "/copybook"}:
        return True
    if not server.keyed():
        return True
    now = time.monotonic()
    with rate_lock:
        stamps = [stamp for stamp in hits.get(ip, []) if now - stamp < RATE_WINDOW]
        if len(stamps) >= RATE_LIMIT:
            hits[ip] = stamps
            return False
        stamps.append(now)
        hits[ip] = stamps
        if len(hits) > 4096:
            expired = [key for key, values in hits.items()
                       if not values or now - values[-1] >= RATE_WINDOW]
            for key in expired:
                hits.pop(key, None)
        return True


def reset_rate_limit():
    with rate_lock:
        hits.clear()


def allowed_origin(headers):
    origin = headers.get("Origin")
    host = headers.get("Host")
    if not origin:
        return True
    if not host:
        return False
    return origin in {f"https://{host}", f"http://{host}"}


class GatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, value, status=200, mime="application/json", receipt=None):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if receipt is not None:
            self.send_header("X-Readback-Calls", receipt)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def route(self):
        return urlparse(self.path).path

    def do_GET(self):
        path = self.route()
        if path in ("/api/status", "/api", "/status"):
            return self.send_data(server.status_payload())
        if path in ("/api/eval-summary", "/eval-summary"):
            return self.send_data(server.eval_summary())
        if path in ("/api/copybook", "/copybook"):
            return self.send_data(server.public_copy())
        if path in ("/api/voices", "/voices"):
            if not allowed_origin(self.headers):
                return self.send_data({"error": "invalid"}, 403)
            ip = client_ip(self.headers, self.client_address[0] if self.client_address else "unknown")
            if not allow_live_request(ip, path):
                return self.send_data({"error": "limit"}, 429)
            try:
                result, receipt = server.get_with_receipt(path)
            except server.VoiceError as exc:
                code = 429 if str(exc) == "limit" else 503
                return self.send_data({"error": str(exc)}, code)
            except Exception:
                return self.send_data({"error": "service"}, 503)
            return self.send_data(result, receipt=receipt)
        return self.send_data({"error": "invalid"}, 404)

    def do_POST(self):
        if not allowed_origin(self.headers):
            return self.send_data({"error": "invalid"}, 403)
        path = self.route()
        ip = client_ip(self.headers, self.client_address[0] if self.client_address else "unknown")
        if not allow_live_request(ip, path):
            return self.send_data({"error": "limit"}, 429)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0:
                return self.send_data({"error": "request body is required"}, 400)
            if size > payload_limit(path):
                return self.send_data({"error": "request body exceeds the allowed size"}, 400)
            if self.headers.get_content_type() != "application/json":
                return self.send_data({"error": "Content-Type must be application/json"}, 400)
            result, receipt = server.dispatch_with_receipt(path, json.loads(self.rfile.read(size)))
        except json.JSONDecodeError:
            return self.send_data({"error": "request body must be valid JSON"}, 400)
        except (ValueError, TypeError, RecursionError) as exc:
            return self.send_data({"error": server.request_error_message(exc)}, 400)
        except server.VoiceError as exc:
            code = 429 if str(exc) == "limit" else 503
            return self.send_data({"error": str(exc)}, code)
        except Exception:
            return self.send_data({"error": "service"}, 503)
        self.send_data(result, receipt=receipt, mime="audio/wav" if isinstance(result, bytes) else "application/json")
