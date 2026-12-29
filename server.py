"""Loopback-only demo. Raw excerpts never enter the speech client."""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
import threading
import urllib.error
import urllib.request
import wave
from contextvars import ContextVar
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from copybook import CODE_TO_LANG, LANGUAGE_CODES, LANGUAGES, PROMPTS, SCRIPTS, SPEECH_SCRIPTS, UI, public_copy
from evals.run_eval import build_report
from indic import (local_transliterate, placeholder_leaked, protect_tokens as indic_protect,
                   restore_tokens as indic_restore, split_identifiers, split_translate_tokens)
from rules import clean_log_line, diagnose
from triage import (CATEGORIES, CHECKS, commands_for, evidence_line, scripts_for, speech_kind, HEADINGS, PERSONAS, content_brief, cowork_workspace,
                    local_document_translation, prism_plan, voice_agent_reply)

ROOT = Path(__file__).parent
CONFIG = Path(os.getenv("VOICE_CONFIG", "/run/voice"))
PORT = int(os.getenv("PORT", "8787"))
lock = threading.Lock()
LANG_KEYS = tuple(LANGUAGES)
DEFAULT_SPEAKERS = {"bulbul:v4-flash": "shubh_enhi_ads", "bulbul:v3": "shubh"}
TECH_TOKEN = re.compile(
    r"`[^`]+`"
    r"|'[A-Za-z_][\w./:-]*'"
    r'|"[A-Za-z_][\w./:-]*"'
    r"|\b(?:TS\d+|ENOSPC|EUSAGE|ERR!)\b"
    r"|\b(?:package\.json|package-lock\.json)\b"
    r"|(?:[A-Za-z]:)?(?:\./|\../|/)?(?:[\w.-]+/)+[\w.-]+"
    r"|\b[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)+\b"
    r"|\b[A-Za-z_][\w]*[A-Z][\w]*\b"
    r"|\b[a-z]+(?:_[a-z0-9]+)+\b"
    r"|\b(?:httpx|lodash|pytest|npm|tsc)\b"
)
DOC_TERMINAL = {"completed", "partially_completed", "failed", "rejected"}


class VoiceError(Exception):
    pass


def request_error_message(exc):
    if isinstance(exc, ValueError):
        text = str(exc).strip()
        if text and text not in {"invalid", "True", "False"}:
            return text
    return "invalid request"


def api_key():
    try:
        key = (CONFIG / "key").read_text().strip()
        if key and key.isascii() and key.isprintable():
            return key
    except (OSError, ValueError):
        pass
    env = os.getenv("SARVAM_API_KEY", "").strip()
    if env and env.isascii() and env.isprintable():
        return env
    raise VoiceError("setup")


def keyed():
    try:
        api_key()
        return True
    except VoiceError:
        return False


def _printable(value):
    return isinstance(value, str) and value.isascii() and value.isprintable() and value.strip()


def resolve_voices(data):
    model = data["model"]
    voices = data.get("voices") or {}
    if not isinstance(voices, dict):
        raise VoiceError("setup")
    fallback = data.get("default_speaker") or DEFAULT_SPEAKERS.get(model)
    if fallback is not None and not _printable(fallback):
        raise VoiceError("setup")
    resolved = {}
    for lang in LANG_KEYS:
        speaker = voices.get(lang) or fallback
        if speaker is None and lang in ("en", "mr", "hi"):
            speaker = voices.get(lang)
        if not _printable(speaker):
            if lang in ("en", "mr", "hi"):
                raise VoiceError("setup")
            speaker = voices.get("en") or voices.get("hi") or voices.get("mr")
        if not _printable(speaker):
            raise VoiceError("setup")
        resolved[lang] = speaker.strip()
    for key, value in voices.items():
        if key in LANG_KEYS and not _printable(value):
            raise VoiceError("setup")
    return resolved


def settings():
    try:
        key = api_key()
        data = json.loads((CONFIG / "settings.json").read_text())
        if not _printable(data["model"]):
            raise VoiceError("setup")
        resolved = resolve_voices(data)
        filled = dict(data)
        filled["voices"] = resolved
        return key, filled
    except (OSError, ValueError, KeyError, TypeError, VoiceError):
        pass
    if os.getenv("VERCEL"):
        try:
            key = api_key()
            voices = {lang: DEFAULT_SPEAKERS["bulbul:v4-flash"] for lang in LANG_KEYS}
            return key, {"model": "bulbul:v4-flash", "default_speaker": DEFAULT_SPEAKERS["bulbul:v4-flash"],
                         "voices": voices}
        except VoiceError:
            pass
    raise VoiceError("setup")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


# Per-request provider evidence. Only fixed endpoint/model pairs and numbers
# may cross the response header boundary. Never include request or response text.
_receipt = ContextVar("provider_receipt", default=None)
TOKEN_FACTORY_OPEN_MODELS = ("gemma4", "glm5.3-flash", "glm5.3", "deepseekv4.1-flash-1017")
DEFAULT_TOKEN_FACTORY_MODEL = "gemma4"
VOICE_AGENT_MODEL = "sarvam-105b-conversations"
CONTENT_STUDIO_LIST_MODEL = "content-studio"
CONTENT_STUDIO_CLONE_MODEL = "voice-clone"
MANAGED_AGENTS_MODEL = "managed-agents"
MANAGED_AGENTS_URL = "https://chat.sarvamclaw.sarvam.ai/v2/agents"
MANAGED_AGENTS_TIMEOUT = 4.0
RECEIPT_MODELS = {
    "v2/systemone": ("sarvam-prism",),
    "v2/chat/completions": ("sarvam-105b-conversations", *TOKEN_FACTORY_OPEN_MODELS),
    "translate": ("mayura:v1", "sarvam-translate:v1"),
    "text-to-speech": (*DEFAULT_SPEAKERS, "custom-tts"),
    "voices": (CONTENT_STUDIO_LIST_MODEL,),
    "voices/clone": (CONTENT_STUDIO_CLONE_MODEL,),
    "v2/agents": (MANAGED_AGENTS_MODEL,),
}
RECEIPT_METHODS = {
    "voices": "GET",
    "v2/agents": "GET",
}
TOKEN_FACTORY_PATHS = frozenset({"v2/systemone", "v2/chat/completions"})
TOKEN_FACTORY_PROVIDER = "Sarvam Token Factory"
TOKEN_COUNT_KEYS = ("prompt_tokens", "completion_tokens", "total_tokens")


def token_count(value):
    if type(value) is int and value >= 0:
        return value
    return None


def extract_usage(result, path):
    """Copy Token Factory usage counts. Missing or invalid fields stay None."""
    empty = {key: None for key in TOKEN_COUNT_KEYS}
    if path not in TOKEN_FACTORY_PATHS or not isinstance(result, dict):
        return empty
    usage = result.get("usage")
    if not isinstance(usage, dict):
        return empty
    prompt = token_count(usage.get("prompt_tokens"))
    completion = token_count(usage.get("completion_tokens"))
    total = token_count(usage.get("total_tokens"))
    # Prism documents usage.input_tokens / usage.output_tokens.
    if prompt is None:
        prompt = token_count(usage.get("input_tokens"))
    if completion is None:
        completion = token_count(usage.get("output_tokens"))
    if total is None and prompt is not None and completion is not None:
        total = prompt + completion
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": total}


def merge_token_counts(row, usage):
    for key in TOKEN_COUNT_KEYS:
        incoming = None if usage is None else token_count(usage.get(key))
        if row["count"] == 1:
            row[key] = incoming
        elif row.get(key) is None or incoming is None:
            row[key] = None
        else:
            row[key] += incoming


def record_response(path, model, started, usage=None):
    calls = _receipt.get()
    if calls is None or model not in RECEIPT_MODELS.get(path, ()):
        return
    row = calls.setdefault(path, {}).setdefault(model, {"count": 0, "ms": 0})
    row["count"] += 1
    row["ms"] += elapsed_ms(started)
    method = RECEIPT_METHODS.get(path, "POST")
    row["endpoint"] = method + " /" + path
    row["model"] = model
    row["latency_ms"] = row["ms"]
    if path in TOKEN_FACTORY_PATHS:
        row["provider"] = TOKEN_FACTORY_PROVIDER
        merge_token_counts(row, usage if usage is not None else extract_usage({}, path))
    elif path == "voices":
        row["provider"] = "Sarvam Content Studio"
    elif path == "voices/clone":
        row["provider"] = "Sarvam Content Studio"
    elif path == "v2/agents":
        row["provider"] = "Sarvam Managed Agents"


def token_factory_evidence(calls):
    steps = []
    for path in ("v2/systemone", "v2/chat/completions"):
        models = calls.get(path)
        if not isinstance(models, dict):
            continue
        for model, row in models.items():
            if model not in RECEIPT_MODELS.get(path, ()) or not isinstance(row, dict):
                continue
            steps.append({
                "provider": TOKEN_FACTORY_PROVIDER,
                "model": model,
                "endpoint": "POST /" + path,
                "latency_ms": row.get("ms"),
                "responses": row.get("count"),
                "usage": {key: row.get(key) for key in TOKEN_COUNT_KEYS},
            })
    return steps or None


def usage_payload(usage):
    source = usage if isinstance(usage, dict) else {}
    return {key: token_count(source.get(key)) for key in TOKEN_COUNT_KEYS}


def chat_message_text(message):
    """Prefer visible content; reasoning models may leave content null."""
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    reasoning = message.get("reasoning_content")
    if isinstance(reasoning, str) and reasoning.strip():
        return reasoning.strip()
    return ""


def dispatch_with_receipt(route, data):
    path = canonical_route(route)
    if not isinstance(data, dict) or path not in {
        "/diagnose", "/analyze-document", "/prism/diagnose", "/ask", "/translate",
        "/speak", "/voice-agent/turn", "/content-studio/brief", "/cowork",
        "/voices", "/voice-clone",
    } or (path == "/analyze-document" and data.get("encoding") != "text"):
        return dispatch(route, data), None
    calls = {}
    token = _receipt.set(calls)
    try:
        result = dispatch(route, data)
        if isinstance(result, dict):
            evidence = token_factory_evidence(calls)
            if evidence:
                result = dict(result)
                result["token_factory"] = evidence
                if "token_usage" not in result:
                    open_weight = next((step for step in evidence
                                        if step.get("model") in TOKEN_FACTORY_OPEN_MODELS), None)
                    chosen = open_weight or evidence[0]
                    result["token_usage"] = {
                        "model": chosen.get("model"),
                        **usage_payload(chosen.get("usage")),
                    }
        return result, json.dumps(calls, separators=(",", ":"))
    finally:
        _receipt.reset(token)


def get_with_receipt(route):
    path = canonical_route(route)
    if path != "/voices":
        return dispatch(route, {}), None
    calls = {}
    token = _receipt.set(calls)
    try:
        result = list_studio_voices()
        return result, json.dumps(calls, separators=(",", ":"))
    finally:
        _receipt.reset(token)


@lru_cache(maxsize=50)
def synthesize(kind, lang):
    key, config = settings()
    return speak_text(SPEECH_SCRIPTS[kind][lang], lang, key, config)


def speak_text(text, lang, key, config):
    payload = dict(text=text, language_code=LANGUAGE_CODES[lang],
                   model=config["model"], speaker=config["voices"][lang])
    req = urllib.request.Request("https://api.sarvam.ai/text-to-speech",
                                 json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", "api-subscription-key": key})
    started = time.monotonic()
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as res:
            obj = json.loads(res.read(8_000_000))
        clip = base64.b64decode(obj["audios"][0], validate=True)
        with wave.open(io.BytesIO(clip), "rb") as wav:
            frames = wav.getnframes()
            if frames < wav.getframerate() // 3 or len(wav.readframes(frames)) != frames * wav.getsampwidth() * wav.getnchannels():
                raise VoiceError("audio")
        # Local configuration accepts arbitrary printable identifiers. Keep
        # the live call visible without copying private settings to the header.
        model = config["model"] if config["model"] in DEFAULT_SPEAKERS else "custom-tts"
        record_response("text-to-speech", model, started)
        return clip
    except urllib.error.HTTPError as error:
        raise VoiceError({401: "auth", 403: "access", 402: "balance", 429: "limit",
                          400: "request", 422: "request"}.get(error.code, "service")) from None
    except Exception:
        raise VoiceError("service") from None


turns = {}
turn_lock = threading.Lock()


def request_json(path, body, content_type, method="POST", timeout=45, limit=256000, extra_headers=None):
    key = api_key()
    headers = {"api-subscription-key": key}
    if content_type:
        headers["Content-Type"] = content_type
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request("https://api.sarvam.ai/" + path, body, headers, method=method)
    started = time.monotonic()
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
            raw = response.read(limit)
            result = json.loads(raw) if raw else {}
            if raw and path in RECEIPT_MODELS and _receipt.get() is not None:
                model = None
                if isinstance(body, (bytes, bytearray)) and content_type == "application/json":
                    try:
                        model = json.loads(body).get("model")
                    except (TypeError, ValueError, AttributeError):
                        model = None
                elif path == "voices":
                    model = CONTENT_STUDIO_LIST_MODEL
                elif path == "voices/clone":
                    model = CONTENT_STUDIO_CLONE_MODEL
                if model:
                    record_response(path, model, started, extract_usage(result, path))
            return result
    except urllib.error.HTTPError as exc:
        raise VoiceError({401: "auth", 402: "balance", 403: "access",
                          429: "limit"}.get(exc.code, "service")) from None
    except Exception:
        raise VoiceError("service") from None


def token_factory_complete(messages, model=None, max_tokens=240, temperature=0.2, timeout=20):
    """Call a Token Factory open-weight model on POST /v2/chat/completions."""
    chosen = model or DEFAULT_TOKEN_FACTORY_MODEL
    if chosen not in TOKEN_FACTORY_OPEN_MODELS:
        raise ValueError("model must be a Token Factory open-weight id such as gemma4 or glm5.3-flash")
    if not isinstance(messages, list) or not messages:
        raise ValueError
    payload = dict(model=chosen, messages=messages, max_tokens=max_tokens, temperature=temperature)
    if chosen != "gemma4":
        payload["reasoning_effort"] = "low"
    started = time.monotonic()
    obj = request_json("v2/chat/completions", json.dumps(payload).encode(), "application/json", timeout=timeout)
    try:
        text = chat_message_text(obj["choices"][0]["message"])
    except (TypeError, KeyError, IndexError):
        raise VoiceError("answer") from None
    if not text:
        raise VoiceError("answer")
    usage = extract_usage(obj, "v2/chat/completions")
    return {
        "text": text,
        "model": chosen,
        "endpoint": "POST /v2/chat/completions",
        "latency_ms": elapsed_ms(started),
        "token_usage": {"model": chosen, **usage_payload(usage)},
        "usage": usage,
    }


def list_studio_voices():
    """GET /voices — Content Studio cloned-voice library."""
    if not keyed():
        return {"status": "offline", "mode": "offline", "voices": [], "total": 0,
                "notice": "No Sarvam API key is configured, so Content Studio voices stayed on this device."}
    started = time.monotonic()
    try:
        obj = request_json("voices", None, None, method="GET", timeout=12, limit=256000)
        data = obj.get("data") if isinstance(obj, dict) else None
        raw_voices = data.get("voices") if isinstance(data, dict) else None
        if not isinstance(raw_voices, list):
            raise VoiceError("service")
        voices = []
        for item in raw_voices[:50]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                continue
            voices.append({
                "id": item["id"][:80],
                "name": str(item.get("name") or "")[:80],
                "language": str(item.get("language") or "")[:16],
                "status": str(item.get("status") or "")[:16],
            })
        total = data.get("total") if isinstance(data, dict) else None
        if type(total) is not int or total < 0:
            total = len(voices)
        return {"status": "success", "mode": "live", "voices": voices, "total": total,
                "model": CONTENT_STUDIO_LIST_MODEL, "endpoint": "GET /voices",
                "latency_ms": elapsed_ms(started)}
    except VoiceError:
        return {"status": "fallback", "mode": "offline", "voices": [], "total": 0,
                "notice": "Content Studio voice listing was unavailable, so the local empty library was used."}


def wav_duration_seconds(audio):
    """Read WAV duration from RIFF chunks, including IEEE-float files."""
    if len(audio) < 44 or audio[0:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError("ref_audio must be a readable WAV clip")
    offset = 12
    byte_rate = None
    data_size = None
    while offset + 8 <= len(audio):
        chunk_id = audio[offset:offset + 4]
        chunk_size = int.from_bytes(audio[offset + 4:offset + 8], "little")
        start = offset + 8
        unknown_length = chunk_size in (0, 0xFFFFFFFF) or start + chunk_size > len(audio)
        if chunk_id == b"data" and unknown_length:
            data_size = len(audio) - start
            break
        end = start + chunk_size
        if end > len(audio):
            break
        if chunk_id == b"fmt " and chunk_size >= 16:
            byte_rate = int.from_bytes(audio[start + 8:start + 12], "little")
        elif chunk_id == b"data":
            data_size = chunk_size
        offset = end + (chunk_size & 1)
    if not byte_rate or data_size is None:
        raise ValueError("ref_audio must be a readable WAV clip")
    return data_size / float(byte_rate)


MP3_BITRATES = {
    (3, 3): (0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
    (3, 2): (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
    (3, 1): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    (2, 3): (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
    (2, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    (2, 1): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    (0, 3): (0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
    (0, 2): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    (0, 1): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
MP3_SAMPLE_RATES = {
    3: (44100, 48000, 32000),
    2: (22050, 24000, 16000),
    0: (11025, 12000, 8000),
}


def mp3_duration_seconds(audio):
    offset = 0
    if audio.startswith(b"ID3") and len(audio) >= 10:
        size = ((audio[6] & 0x7F) << 21) | ((audio[7] & 0x7F) << 14) | ((audio[8] & 0x7F) << 7) | (audio[9] & 0x7F)
        offset = 10 + size
    duration = 0.0
    frames = 0
    while offset + 4 <= len(audio):
        header = int.from_bytes(audio[offset:offset + 4], "big")
        if (header >> 21) != 0x7FF:
            offset += 1
            continue
        version = (header >> 19) & 0x3
        layer = (header >> 17) & 0x3
        bitrate_index = (header >> 12) & 0xF
        rate_index = (header >> 10) & 0x3
        padding = (header >> 9) & 0x1
        if version == 1 or layer == 0 or bitrate_index in (0, 15) or rate_index == 3:
            offset += 1
            continue
        bitrate = MP3_BITRATES[(version, layer)][bitrate_index] * 1000
        sample_rate = MP3_SAMPLE_RATES[version][rate_index]
        if layer == 3:
            frame_len = (12 * bitrate // sample_rate + padding) * 4
            samples = 384
        elif layer == 2:
            frame_len = 144 * bitrate // sample_rate + padding
            samples = 1152
        else:
            coeff = 144 if version == 3 else 72
            frame_len = coeff * bitrate // sample_rate + padding
            samples = 1152 if version == 3 else 576
        if frame_len < 4:
            offset += 1
            continue
        duration += samples / float(sample_rate)
        frames += 1
        offset += frame_len
        if duration > 15:
            return duration
    if not frames:
        raise ValueError("ref_audio must be a readable MP3 clip")
    return duration


def reject_long_clip(duration):
    if duration > 15:
        raise ValueError("ref_audio must be at most 15 seconds")


def decode_clone_audio(encoded):
    if not isinstance(encoded, str):
        raise ValueError("ref_audio must be base64 WAV or MP3")
    audio = base64.b64decode(encoded, validate=True)
    if len(audio) > 10_000_000 or len(audio) < 44:
        raise ValueError("ref_audio must be a WAV or MP3 clip of at most 10MB")
    if audio.startswith(b"RIFF") and audio[8:12] == b"WAVE":
        reject_long_clip(wav_duration_seconds(audio))
        return audio, "wav", "audio/wav"
    if audio.startswith(b"ID3") or (len(audio) > 1 and audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0):
        reject_long_clip(mp3_duration_seconds(audio))
        return audio, "mp3", "audio/mpeg"
    raise ValueError("ref_audio must be WAV or MP3")


def clone_multipart(fields, audio=None, ext="wav", mime="audio/wav"):
    boundary = secrets.token_hex(24)
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    body = "".join(parts).encode()
    if audio is not None:
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="ref_audio"; '
                 f'filename="reference.{ext}"\r\nContent-Type: {mime}\r\n\r\n').encode()
        body += audio + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return body, "multipart/form-data; boundary=" + boundary


def clone_studio_voice(text, language_code=None, voice_id=None, ref_audio=None):
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError("text is required and must be at most 1000 characters")
    has_voice = isinstance(voice_id, str) and bool(voice_id.strip())
    has_ref = isinstance(ref_audio, str) and bool(ref_audio.strip())
    if has_voice == has_ref:
        raise ValueError("provide exactly one of voice_id or ref_audio")
    lang_code = None
    if language_code not in (None, ""):
        lang_code = LANGUAGE_CODES.get(short_lang(language_code), language_code)
        if lang_code not in LANGUAGE_CODES.values():
            raise ValueError("language_code must be a supported code such as hi-IN")
    if not keyed():
        return {"mode": "offline", "audio": None, "audio_b64": None,
                "notice": "No Sarvam API key is configured, so cloned-voice synthesis stayed offline."}
    fields = {"text": text.strip()}
    if lang_code:
        fields["language_code"] = lang_code
    audio = ext = mime = None
    if has_voice:
        if len(voice_id.strip()) > 80 or not voice_id.strip().isascii():
            raise ValueError("voice_id must be a saved Content Studio voice id")
        fields["voice_id"] = voice_id.strip()
    else:
        audio, ext, mime = decode_clone_audio(ref_audio)
    body, content_type = clone_multipart(fields, audio, ext or "wav", mime or "audio/wav")
    started = time.monotonic()
    try:
        obj = request_json("voices/clone", body, content_type, timeout=45, limit=8_000_000)
        encoded = None
        if isinstance(obj, dict):
            encoded = obj.get("audio_b64") or obj.get("audio")
        if not isinstance(encoded, str) or not encoded:
            raise VoiceError("audio")
        clip = base64.b64decode(encoded, validate=True)
        if len(clip) < 44:
            raise VoiceError("audio")
        return {"mode": "live", "audio": encoded, "audio_b64": encoded,
                "model": CONTENT_STUDIO_CLONE_MODEL, "endpoint": "POST /voices/clone",
                "latency_ms": elapsed_ms(started),
                "voice_id": fields.get("voice_id"),
                "language_code": lang_code}
    except VoiceError:
        return {"mode": "offline", "audio": None, "audio_b64": None,
                "notice": "Cloned-voice synthesis was unavailable, so no audio was returned."}


def managed_agents_status():
    """GET https://chat.sarvamclaw.sarvam.ai/v2/agents with Managed Agents headers."""
    empty = {"managed_agents_connected": False, "managed_agents_count": 0,
             "managed_agents_mode": "offline"}
    if not keyed():
        return empty
    started = time.monotonic()
    try:
        key = api_key()
        req = urllib.request.Request(
            MANAGED_AGENTS_URL, method="GET",
            headers={"Authorization": "Bearer " + key,
                     "X-Panja-Origin": "managed_agents",
                     "Content-Type": "application/json"},
        )
        with urllib.request.build_opener(NoRedirect).open(req, timeout=MANAGED_AGENTS_TIMEOUT) as response:
            raw = response.read(256000)
            result = json.loads(raw) if raw else {}
        data = result.get("data") if isinstance(result, dict) else None
        total = result.get("total") if isinstance(result, dict) else None
        if type(total) is int and total >= 0:
            count = total
        elif isinstance(data, list):
            count = len(data)
        else:
            raise VoiceError("service")
        record_response("v2/agents", MANAGED_AGENTS_MODEL, started)
        return {"managed_agents_connected": True, "managed_agents_count": count,
                "managed_agents_mode": "live",
                "managed_agents_endpoint": "GET https://chat.sarvamclaw.sarvam.ai/v2/agents"}
    except Exception:
        return {**empty, "managed_agents_mode": "fallback"}


def decode_audio(encoded):
    if not isinstance(encoded, str):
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
    return audio, ext


def multipart(fields, audio, ext, filename="question"):
    boundary = secrets.token_hex(24)
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="{filename}.{ext}"\r\nContent-Type: audio/{ext}\r\n\r\n')
    body = "".join(parts).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    return body, "multipart/form-data; boundary=" + boundary


def transcribe(lang, encoded):
    if lang not in LANGUAGES or not isinstance(encoded, str):
        raise ValueError
    audio, ext = decode_audio(encoded)
    fields = {"language_code": LANGUAGE_CODES[lang], "mode": "transcribe", "model": "saaras:v4"}
    body, mime = multipart(fields, audio, ext)
    obj = request_json("speech-to-text", body, mime)
    text = obj.get("transcript") if isinstance(obj, dict) else None
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 500:
        raise VoiceError("transcript")
    return {"text": text.strip()}


def session_secret():
    try:
        return hashlib.sha256(api_key().encode()).digest()
    except VoiceError:
        return hashlib.sha256(b"actions-nurse-local").digest()


def pack_state(payload):
    body = dict(payload)
    body["exp"] = int(time.time()) + 600
    raw = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    sig = hmac.new(session_secret(), raw, hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=") + "." + sig


def unpack_state(token):
    if not isinstance(token, str) or "." not in token:
        raise VoiceError("expired")
    body, sig = token.rsplit(".", 1)
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
        expect = hmac.new(session_secret(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expect, sig):
            raise VoiceError("expired")
        payload = json.loads(raw)
    except (ValueError, TypeError, json.JSONDecodeError):
        raise VoiceError("expired") from None
    if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
        raise VoiceError("expired")
    return payload


def lookup(token):
    if not isinstance(token, str):
        raise ValueError
    with turn_lock:
        turn = turns.get(token)
        if turn and turn[0] > time.monotonic():
            return turn[1:]
    payload = unpack_state(token)
    if payload.get("kind") not in SCRIPTS or payload.get("lang") not in LANGUAGES:
        raise VoiceError("expired")
    return payload["kind"], payload["lang"], payload["question"], payload["answer"]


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
              "If the clue is insufficient ask for the first sanitized error. "
              "Keep every package, module, symbol, file path, error code and exit code in exact "
              "Latin script. Never transliterate identifiers such as httpx, TS2305, ENOSPC, "
              "package.json or tests/test_app.py.")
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
    token = pack_state({"kind": kind, "lang": lang, "question": question.strip(), "answer": answer})
    with turn_lock:
        now = time.monotonic()
        while turns and (len(turns) >= 32 or next(iter(turns.values()))[0] <= now):
            turns.pop(next(iter(turns)))
        turns[token] = (now + 600, kind, lang, question.strip(), answer)
    return {"answer": answer, "turn": token}


def protect_tokens(text):
    held = []

    def stash(match):
        held.append(match.group(0))
        return f" TKN{len(held) - 1}TKN "

    return TECH_TOKEN.sub(stash, text), held


def restore_tokens(text, held):
    for index, token in enumerate(held):
        for marker in (f"TKN{index}TKN", f"TKN {index} TKN", f"tkn{index}tkn"):
            if marker in text:
                text = text.replace(marker, token)
                break
        else:
            if token not in text:
                text = text.rstrip() + " " + token
    return re.sub(r"\s+", " ", text).strip()


def lang_code(value, allow_auto=False):
    if allow_auto and value in (None, "auto"):
        return "auto"
    if value in LANGUAGES:
        return LANGUAGE_CODES[value]
    if value in CODE_TO_LANG:
        return value
    raise ValueError("lang must be a supported code such as hi or hi-IN")


def short_lang(value):
    if value in LANGUAGES:
        return value
    if value in CODE_TO_LANG:
        return CODE_TO_LANG[value]
    raise ValueError("lang must be a supported code such as hi or hi-IN")


def detect_language(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError
    obj = request_json("text-lid", json.dumps({"input": text.strip()}).encode(), "application/json")
    code = obj.get("language_code") if isinstance(obj, dict) else None
    script = obj.get("script_code") if isinstance(obj, dict) else None
    lang = CODE_TO_LANG.get(code)
    return {"language_code": code, "script_code": script, "lang": lang,
            "supported": lang in LANGUAGES}


SECRETISH = re.compile(
    r"(?i)("
    r"authorization:\s*bearer\s+\S+"
    r"|bearer\s+\S+"
    r"|api[\s_-]?key\s*[:=]\s*\S+"
    r"|token\s*[:=]\s*\S+"
    r"|password\s*[:=]\s*\S+"
    r"|gh[pousr]_[A-Za-z0-9]{16,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|aws_secret_access_key\s*[:=]\s*\S+"
    r"|https?://[^/\s]+:[^@/\s]+@[^\s]+"
    r")"
)
REDACTED = "[REDACTED]"
TRANSLATE_SECRETISH = re.compile(
    r"(?i)("
    r"authorization:\s*bearer\s+\S+"
    r"|bearer\s+[A-Za-z0-9._\-+/=]{16,}"
    r"|api[\s_-]?key\s*[:=]\s*\S+"
    r"|password\s*[:=]\s*\S+"
    r"|(?:access|refresh|id|auth|github)[_-]?token\s*[:=]\s*\S+"
    r"|token\s*[:=]\s*(?:['\"][^'\"]+['\"]|[A-Za-z0-9._\-+/=]*[\d_+\/=][A-Za-z0-9._\-+/=]*|[A-Za-z0-9._\-+/=]{16,})"
    r"|gh[pousr]_[A-Za-z0-9]{16,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|aws_secret_access_key\s*[:=]\s*\S+"
    r"|https?://[^/\s]+:[^@/\s]+@[^\s]+"
    r")"
)


def redact_secrets(text):
    if not isinstance(text, str):
        return text
    return TRANSLATE_SECRETISH.sub(REDACTED, text)


def _translate_mayura_input(text, source_code, target_code, model, timeout=45):
    if not text or placeholder_leaked(text):
        raise VoiceError("translate")
    payload = {"input": text, "source_language_code": source_code,
               "target_language_code": target_code, "model": model,
               "mode": "formal", "numerals_format": "international"}
    obj = request_json("translate", json.dumps(payload).encode(), "application/json",
                       timeout=timeout)
    translated = obj.get("translated_text") if isinstance(obj, dict) else None
    if not isinstance(translated, str) or not translated.strip():
        raise VoiceError("translate")
    if placeholder_leaked(translated):
        raise VoiceError("placeholder")
    source_seen = obj.get("source_language_code") if isinstance(obj, dict) else None
    return translated.strip(), source_seen


def _ensure_held_tokens(text, held):
    restored = text
    for token in held:
        if token not in restored:
            restored = restored.rstrip() + " " + token
    return restored


def translate_text(text, source, target, model="mayura:v1",
                  total_timeout=None, segment_timeout=None):
    result, _ = _translate_with_usage(text, source, target, model, total_timeout, segment_timeout)
    return result


def _translate_with_usage(text, source, target, model, total_timeout=None, segment_timeout=None):
    """Keep provider evidence separate from the public translation response."""
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError
    if model not in ("mayura:v1", "sarvam-translate:v1"):
        raise ValueError
    source_code = lang_code(source, allow_auto=True)
    target_code = lang_code(target)
    cleaned = redact_secrets(text.strip())
    if source_code == target_code:
        return {"translated_text": cleaned, "source_language_code": source_code,
                "target_language_code": target_code, "model": model}, False
    parts, held = split_translate_tokens(cleaned)
    live_segments = [chunk for kind, chunk in parts if kind == "text" and _needs_conversion(chunk)]
    if len(live_segments) > MAX_TRANSLATE_PROSE_SEGMENTS:
        raise VoiceError("translate")
    source_seen = None
    started = time.monotonic()
    budget = TRANSLATE_TOTAL_TIMEOUT if total_timeout is None else float(total_timeout)
    per_segment = LIVE_SEGMENT_TIMEOUT if segment_timeout is None else float(segment_timeout)
    translated_segments = 0
    if not live_segments:
        restored = cleaned
    else:
        converted_parts = []
        failed_segments = 0
        for kind, chunk in parts:
            if kind == "id" or not _needs_conversion(chunk):
                converted_parts.append(chunk)
                continue
            remaining = budget - (time.monotonic() - started)
            if remaining <= 0:
                raise VoiceError("translate")
            lead = chunk[:len(chunk) - len(chunk.lstrip())]
            trail = chunk[len(chunk.rstrip()):]
            try:
                translated, seen = _translate_mayura_input(
                    chunk.strip(), source_code, target_code, model,
                    timeout=min(per_segment, remaining),
                )
            except VoiceError as exc:
                if str(exc) == "placeholder" or placeholder_leaked(chunk):
                    raise VoiceError("translate") from None
                # Only allowlisted connector words beside protected tokens may stay
                # in Latin. A failed standalone word or full sentence must still
                # fail the translation instead of leaking English prose.
                if not _short_glue_segment(chunk, alongside_tokens=bool(held)):
                    raise VoiceError("translate") from None
                failed_segments += 1
                converted_parts.append(chunk)
                continue
            translated_segments += 1
            if source_seen is None and isinstance(seen, str) and seen.strip() and seen != "auto":
                source_seen = seen
            converted_parts.append(lead + translated + trail)
        if translated_segments == 0 and failed_segments:
            raise VoiceError("translate")
        restored = "".join(converted_parts)
        restored = _ensure_held_tokens(restored, held)
    restored = re.sub(r"\s+", " ", restored).strip()
    if placeholder_leaked(restored):
        raise VoiceError("translate")
    identifiers = [token for token in held if not token.startswith("[")]
    return {"translated_text": restored, "source_language_code": source_seen or source_code,
            "target_language_code": target_code, "model": model, "preserved": identifiers}, translated_segments > 0


def speech_translate(audio, ext):
    fields = {"model": "saaras:v3"}
    body, mime = multipart(fields, audio, ext, filename="dictate")
    obj = request_json("speech-to-text-translate", body, mime)
    text = obj.get("transcript") if isinstance(obj, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise VoiceError("transcript")
    return text.strip(), obj.get("language_code")


def incident_note(kind, line, evidence, transcript, english):
    heading = {
        "python": "Missing Python module",
        "typescript": "Missing TypeScript export",
        "npm": "npm lockfile mismatch",
        "disk": "Runner disk full",
        "unknown": "Unrecognized CI failure",
    }[kind]
    match = f"Line {line}: {evidence}" if line and evidence else "No recognized signature in the local log."
    return (
        f"## CI incident: {heading}\n\n"
        f"**Matched evidence:** {match}\n\n"
        f"**Dictated note:** {transcript}\n\n"
        f"**English summary:** {english}\n\n"
        "Please keep package names, file paths and error codes unchanged when investigating."
    )


def dictate(audio_b64, lang, log):
    if lang not in LANGUAGES and lang not in (None, "unknown", "auto"):
        raise ValueError
    audio, ext = decode_audio(audio_b64)
    language_code = "unknown" if lang in (None, "unknown", "auto") else LANGUAGE_CODES[lang]
    fields = {"language_code": language_code, "mode": "transcribe", "model": "saaras:v4"}
    body, mime = multipart(fields, audio, ext, filename="dictate")
    native = request_json("speech-to-text", body, mime)
    transcript = native.get("transcript") if isinstance(native, dict) else None
    if not isinstance(transcript, str) or not 0 < len(transcript.strip()) <= 2000:
        raise VoiceError("transcript")
    transcript = transcript.strip()
    translate_fields = {"language_code": language_code, "mode": "translate", "model": "saaras:v4"}
    tbody, tmime = multipart(translate_fields, audio, ext, filename="dictate")
    translated = request_json("speech-to-text", tbody, tmime)
    english_v4 = translated.get("transcript") if isinstance(translated, dict) else None
    english_legacy, detected = None, None
    try:
        english_legacy, detected = speech_translate(audio, ext)
    except VoiceError:
        english_legacy = None
    english = (english_v4 or english_legacy or transcript).strip()
    kind, line, evidence = "unknown", None, None
    if isinstance(log, str) and log.strip():
        if len(log) > 12000:
            raise ValueError
        kind, line = diagnose(log)
        if line:
            evidence = clean_log_line(log.splitlines()[line - 1])
    detected_lang = CODE_TO_LANG.get(native.get("language_code") or detected)
    note = incident_note(kind, line, evidence, transcript, english)
    return {"transcript": transcript, "english": english, "legacy_english": english_legacy,
            "language_code": native.get("language_code") or detected, "lang": detected_lang,
            "kind": kind, "line": line, "evidence": evidence, "note": note}


def extract_log_text(filename, raw):
    name = (filename or "").lower()
    if name.endswith(".json"):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError from exc
        if isinstance(data, str):
            return data
        if isinstance(data, dict):
            for key in ("log", "logs", "output", "text", "message", "content"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    return value
            return json.dumps(data, ensure_ascii=False)
        if isinstance(data, list):
            return "\n".join(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
                             for item in data)
        raise ValueError
    return raw


def document_text_from_results(obj):
    chunks = []
    documents = obj.get("documents") if isinstance(obj, dict) else None
    if isinstance(documents, list):
        for document in documents:
            for page in document.get("pages") or []:
                blocks = sorted(page.get("blocks") or [], key=lambda block: block.get("reading_order") or 0)
                for block in blocks:
                    text = block.get("text")
                    if isinstance(text, str) and text.strip():
                        chunks.append(text.strip())
    if not chunks and isinstance(obj.get("text"), str):
        chunks.append(obj["text"])
    return "\n".join(chunks)


def sarvam_url(url):
    if not isinstance(url, str) or not url.startswith("https://api.sarvam.ai/"):
        raise VoiceError("document")
    return url


def request_bytes(url, data=None, headers=None, method="GET", timeout=45, limit=2_000_000):
    req = urllib.request.Request(sarvam_url(url), data, headers or {}, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
            return response.read(limit)
    except urllib.error.HTTPError as exc:
        raise VoiceError({401: "auth", 402: "balance", 403: "access",
                          429: "limit"}.get(exc.code, "service")) from None
    except Exception:
        raise VoiceError("service") from None


def parse_pdf(pdf_bytes, lang):
    """Official Document AI parse job: POST /doc-ai/v1/job/parse, poll, fetch results."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError
    language = LANGUAGE_CODES.get(lang, "en-IN")
    boundary = secrets.token_hex(24)
    fields = {"language": language, "output_format": "md", "content_type": "printed",
              "digital_text": "true", "model": "sarvam-vision-v1"}
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="build-report.pdf"\r\nContent-Type: application/pdf\r\n\r\n')
    body = "".join(parts).encode() + pdf_bytes + f"\r\n--{boundary}--\r\n".encode()
    job = request_json("doc-ai/v1/job/parse", body, "multipart/form-data; boundary=" + boundary,
                       timeout=90, extra_headers={"Idempotency-Key": secrets.token_hex(16)})
    job_id = job.get("job_id") if isinstance(job, dict) else None
    if not isinstance(job_id, str) or not job_id:
        raise VoiceError("document")
    status = job.get("status")
    deadline = time.monotonic() + 40
    while status not in DOC_TERMINAL:
        if time.monotonic() > deadline:
            raise VoiceError("document")
        time.sleep(float(os.getenv("DOC_AI_POLL_SECONDS", "1")))
        info = request_json(f"doc-ai/v1/job/{job_id}/status", None, None, method="GET")
        status = info.get("status")
    if status not in {"completed", "partially_completed"}:
        raise VoiceError("document")
    results = request_json(f"doc-ai/v1/job/{job_id}/results", None, None, method="GET", limit=1_000_000)
    text = document_text_from_results(results)
    if not text.strip():
        raise VoiceError("document")
    return text[:12000], job_id


def analyze_document(filename, content, encoding, lang, log):
    if not isinstance(filename, str) or not filename.strip() or len(filename) > 200:
        raise ValueError
    if lang not in LANGUAGES:
        raise ValueError
    name = filename.lower()
    notice = ("Text, log and JSON reports are parsed on the app server. "
              "A PDF is sent to Sarvam Document AI only when a local API key is configured.")
    if name.endswith((".txt", ".log", ".json", ".md", ".markdown")):
        if encoding == "base64":
            raw = base64.b64decode(content, validate=True).decode("utf-8")
        elif isinstance(content, str):
            raw = content
        else:
            raise ValueError
        text = extract_log_text(filename, raw)
        if not text.strip() or len(text) > 12000:
            raise ValueError
        kind, line = diagnose(text)
        return {"kind": kind, "line": line, "scripts": scripts_for(kind, evidence_line(text, line)), "log": text,
                "source": "local", "filename": filename, "notice": notice, "privacy": "local"}
    if name.endswith(".pdf"):
        try:
            api_key()
        except VoiceError:
            return {"kind": "unknown", "line": None, "scripts": SCRIPTS["unknown"],
                    "source": "fallback", "filename": filename, "privacy": "local",
                    "notice": ("The app server received the PDF. No key was configured, so Document AI was skipped. "
                               "Paste extracted text or upload a .txt, .log or .json report instead.")}
        if encoding != "base64" or not isinstance(content, str):
            raise ValueError
        pdf_bytes = base64.b64decode(content, validate=True)
        if len(pdf_bytes) > 2_000_000:
            raise ValueError
        text, job_id = parse_pdf(pdf_bytes, lang)
        kind, line = diagnose(text)
        return {"kind": kind, "line": line, "scripts": scripts_for(kind, evidence_line(text, line)), "log": text,
                "source": "document-ai", "filename": filename, "job_id": job_id,
                "notice": notice, "privacy": "document-ai"}
    raise ValueError


def diagnosis_payload(log):
    if not isinstance(log, str) or not log.strip():
        raise ValueError("provide a non-empty log or text field")
    if len(log) > 12000:
        raise ValueError("log must be at most 12000 characters")
    kind, line = diagnose(log)
    return {"kind": kind, "line": line, "scripts": scripts_for(kind, evidence_line(log, line)),
            "prompts": PROMPTS, "ui": UI, "languages": LANGUAGES}


def elapsed_ms(started):
    return max(0, int(round((time.monotonic() - started) * 1000)))


def telemetry_payload(model, latency_ms, live):
    return {
        "model": model,
        "latency_ms": latency_ms,
        "mode": "LIVE" if live else "OFFLINE",
    }


def diagnose_request(data):
    started = time.monotonic()
    log = data.get("log")
    if not isinstance(log, str) or not log.strip():
        text = data.get("text")
        if isinstance(text, str) and text.strip():
            log = text
        else:
            raise ValueError("provide a non-empty log or text field")
    payload = diagnosis_payload(log)
    payload["scripts"] = dict(payload["scripts"])
    live = False
    model = "local-rules"
    if "lang" in data and data["lang"] not in (None, ""):
        payload["lang"] = short_lang(data["lang"])
        payload["language_code"] = LANGUAGE_CODES[payload["lang"]]
        payload["script"] = payload["scripts"][payload["lang"]]
    if "mode" in data and data["mode"] not in (None, ""):
        if not isinstance(data["mode"], str) or len(data["mode"]) > 40:
            raise ValueError("mode must be a short string")
        payload["requested_mode"] = data["mode"]
    if "voice" in data and data["voice"] not in (None, ""):
        if not isinstance(data["voice"], str) or len(data["voice"]) > 80:
            raise ValueError("voice must be a short string")
        payload["voice"] = data["voice"]
    latency = elapsed_ms(started)
    payload["latency_ms"] = latency
    payload["model"] = model
    payload["mode"] = "live" if live else "offline"
    payload["telemetry"] = telemetry_payload(model, latency, live)
    return payload


MAX_LIVE_PROSE_SEGMENTS = 4
MAX_TRANSLATE_PROSE_SEGMENTS = 12
LIVE_SEGMENT_TIMEOUT = 10
LIVE_TOTAL_TIMEOUT = 15.0
TRANSLATE_TOTAL_TIMEOUT = 45.0
COWORK_CHAT_TIMEOUT = 25.0
COWORK_SEGMENT_TIMEOUT = 20.0
COWORK_TOTAL_TIMEOUT = TRANSLATE_TOTAL_TIMEOUT


def _needs_conversion(chunk):
    return any(char.isalpha() for char in chunk)


GLUE_WORDS = frozenset({
    "for", "in", "of", "to", "on", "at", "by", "or", "and", "the", "a", "an", "from",
})


def _short_glue_segment(chunk, alongside_tokens=False):
    if not alongside_tokens:
        return False
    stripped = chunk.strip() if isinstance(chunk, str) else ""
    words = re.findall(r"[A-Za-z]+", stripped)
    return len(words) == 1 and words[0].lower() in GLUE_WORDS


def _convert_prose_segments(text, convert_core, error="transliterate"):
    parts, held = split_identifiers(text)
    live_segments = [chunk for kind, chunk in parts if kind == "text" and _needs_conversion(chunk)]
    if len(live_segments) > MAX_LIVE_PROSE_SEGMENTS:
        raise VoiceError(error)
    converted_parts = []
    source_seen = None
    started = time.monotonic()
    for kind, chunk in parts:
        if kind == "id" or not _needs_conversion(chunk):
            converted_parts.append(chunk)
            continue
        remaining = LIVE_TOTAL_TIMEOUT - (time.monotonic() - started)
        if remaining <= 0:
            raise VoiceError(error)
        lead = chunk[:len(chunk) - len(chunk.lstrip())]
        trail = chunk[len(chunk.rstrip()):]
        converted, source_seen = convert_core(
            chunk.strip(), source_seen, min(LIVE_SEGMENT_TIMEOUT, remaining)
        )
        converted_parts.append(lead + converted + trail)
    restored = "".join(converted_parts)
    if placeholder_leaked(restored):
        raise VoiceError(error)
    missing = [token for token in held if token not in restored]
    if missing:
        restored = indic_restore(restored, held)
    if placeholder_leaked(restored) or any(token not in restored for token in held):
        raise VoiceError(error)
    return restored, held, source_seen


def transliterate_text(text, source, target):
    if not isinstance(text, str) or not text.strip() or len(text) > 1000:
        raise ValueError("text must be a non-empty string of at most 1000 characters")
    source_code = lang_code(source)
    target_code = lang_code(target)
    source_lang = CODE_TO_LANG[source_code]
    target_lang = CODE_TO_LANG[target_code]
    if not keyed():
        return local_transliterate(text, source_lang, target_lang)
    try:
        def convert_core(core, source_seen, timeout):
            payload = {"input": core, "source_language_code": source_code,
                       "target_language_code": target_code, "numerals_format": "international"}
            obj = request_json("transliterate", json.dumps(payload).encode(), "application/json",
                               timeout=timeout)
            converted = obj.get("transliterated_text") if isinstance(obj, dict) else None
            if not isinstance(converted, str) or not converted.strip():
                raise VoiceError("transliterate")
            if placeholder_leaked(converted):
                raise VoiceError("transliterate")
            seen = obj.get("source_language_code", source_seen or source_code)
            return converted.strip(), seen

        restored, held, source_seen = _convert_prose_segments(text.strip(), convert_core)
        return {"transliterated_text": restored,
                "source_language_code": source_seen or source_code,
                "target_language_code": target_code, "mode": "sarvam", "preserved": held}
    except VoiceError:
        fallback = local_transliterate(text, source_lang, target_lang)
        fallback["notice"] = "Sarvam transliteration was unavailable, so a local conversion kept the identifiers."
        return fallback


def poll_document_translation(job_id, target_code):
    deadline = time.monotonic() + 40
    state = None
    while time.monotonic() <= deadline:
        info = request_json(f"translate/document/jobs/{job_id}/live-status", None, None, method="GET")
        state = info.get("job_state")
        languages = info.get("translations") or []
        ready = any(item.get("target_language_code") == target_code and item.get("state") == "Completed"
                    for item in languages if isinstance(item, dict))
        if ready or state in {"Completed", "PartiallyCompleted", "Failed"}:
            break
        time.sleep(float(os.getenv("DOC_AI_POLL_SECONDS", "1")))
    else:
        raise VoiceError("document")
    if state == "Failed":
        raise VoiceError("document")
    request_json(f"translate/document/jobs/{job_id}/export?lang={target_code}", b"{}", "application/json")
    export_deadline = time.monotonic() + 40
    download = None
    while time.monotonic() <= export_deadline:
        status = request_json(f"translate/document/jobs/{job_id}/export/status?lang={target_code}",
                              None, None, method="GET")
        if status.get("export_state") == "Completed":
            download = status.get("download_url")
            break
        if status.get("export_state") == "Failed":
            raise VoiceError("document")
        time.sleep(float(os.getenv("DOC_AI_POLL_SECONDS", "1")))
    if not download:
        raise VoiceError("document")
    raw = request_bytes(download, limit=1_000_000)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VoiceError("document") from exc
    if not text.strip():
        raise VoiceError("document")
    return text[:12000]


def translate_document(filename, content, encoding, source, target):
    if not isinstance(filename, str) or not filename.strip() or len(filename) > 200:
        raise ValueError
    source_code = lang_code(source)
    target_code = lang_code(target)
    source_lang = CODE_TO_LANG[source_code]
    target_lang = CODE_TO_LANG[target_code]
    name = filename.lower()
    if not name.endswith((".txt", ".md", ".markdown", ".log")):
        raise ValueError
    if encoding == "base64":
        raw = base64.b64decode(content, validate=True)
        text = raw.decode("utf-8")
    elif isinstance(content, str):
        text = content
        raw = content.encode("utf-8")
    else:
        raise ValueError
    if not text.strip() or len(text) > 12000:
        raise ValueError
    if not keyed():
        result = local_document_translation(text, source_lang, target_lang)
        result.update({"filename": filename, "job_id": None,
                       "notice": "The app server received the document. No key was configured, so live translation was skipped."})
        return result
    try:
        return live_translate_document(filename, text, raw, name, source_code, target_code,
                                       source_lang, target_lang)
    except VoiceError:
        result = local_document_translation(text, source_lang, target_lang)
        result.update({"filename": filename, "job_id": None,
                       "notice": "Live translation failed. Sarvam may have received the file before the failure."})
        return result


def live_translate_document(filename, text, raw, name, source_code, target_code, source_lang, target_lang):
    created = request_json("translate/document/jobs", json.dumps({
        "source_language_code": source_code,
        "target_language_codes": [target_code],
        "original_filename": filename if name.endswith((".txt", ".md", ".markdown")) else "report.txt",
        "use_native_numerals": False,
        "style_guidelines": "Keep package names, file paths, error codes and identifiers in Latin script.",
    }).encode(), "application/json")
    job_id = created.get("job_id") if isinstance(created, dict) else None
    upload_url = created.get("upload_url") if isinstance(created, dict) else None
    if not isinstance(job_id, str) or not job_id:
        raise VoiceError("document")
    mime = "text/markdown" if name.endswith((".md", ".markdown")) else "text/plain"
    request_bytes(upload_url, raw, {"Content-Type": mime, "x-ms-blob-type": "BlockBlob"}, method="PUT")
    request_json(f"translate/document/jobs/{job_id}/start", b"{}", "application/json")
    translated = poll_document_translation(job_id, target_code)
    masked, held = indic_protect(text)
    restored = indic_restore(translated, held, collapse=False) if held else translated
    return {"translated_text": restored[:12000], "source": source_lang, "target": target_lang,
            "mode": "document-translation", "preserved": held, "privacy": "document-translation",
            "filename": filename, "job_id": job_id,
            "notice": "The document was sent to Sarvam Document Translation because a local API key is configured."}


agent_sessions = {}
agent_lock = threading.Lock()
cancelled_sessions = set()


def parse_agent_json(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    answer = data.get("answer")
    checks = data.get("next_checks")
    if not isinstance(answer, str) or not answer.strip():
        return None
    if not isinstance(checks, list) or not all(isinstance(item, str) and item.strip() for item in checks):
        checks = []
    return {"answer": answer.strip()[:500], "next_checks": [item.strip()[:200] for item in checks[:4]]}


def speak_if_ready(text, lang):
    try:
        key, config = settings()
    except VoiceError:
        return None
    try:
        return base64.b64encode(speak_text(text[:500], lang, key, config)).decode()
    except VoiceError:
        return None


def reject_sample_leak(speech, generated):
    """Keep the stock demo package out of unrelated missing-module advice."""
    if speech != "python-module":
        return
    # Scan actual text, so JSON escapes never become part of a package name.
    # An Indic suffix is separate, but pytest-httpx and httpx.api are names.
    if isinstance(generated, str):
        names = re.findall(r"[a-z0-9_]+(?:[.-][a-z0-9_]+)*", generated.lower())
        if "httpx" in names:
            raise VoiceError("answer")
    elif isinstance(generated, (dict, list)):
        for item in generated.values() if isinstance(generated, dict) else generated:
            reject_sample_leak(speech, item)


def voice_agent_turn(lang, kind, question, audio, session, cancel):
    if lang not in LANGUAGES:
        raise ValueError
    if cancel:
        if isinstance(session, str) and session:
            with agent_lock:
                cancelled_sessions.add(session)
                agent_sessions.pop(session, None)
        return {"cancelled": True, "session": session, "mode": "cancelled"}
    transcript = None
    if audio is not None:
        if keyed():
            transcript = transcribe(lang, audio)["text"]
        else:
            raise VoiceError("setup")
    spoken_question = (question or transcript or "").strip()
    if kind not in SPEECH_SCRIPTS:
        raise ValueError
    if not spoken_question or len(spoken_question) > 500:
        raise ValueError
    history = []
    if session is not None:
        if not isinstance(session, str):
            raise ValueError
        with agent_lock:
            if session in cancelled_sessions:
                raise VoiceError("cancelled")
            stored = agent_sessions.get(session)
        if stored and stored[0] > time.monotonic():
            if stored[1] != lang or stored[2] != kind:
                raise ValueError
            history = stored[3]
        else:
            payload = unpack_state(session)
            if payload.get("lang") != lang or payload.get("kind") != kind:
                raise ValueError
            history = payload.get("history") or []
            if not isinstance(history, list):
                raise VoiceError("expired")
    if kind == "unknown":
        reply = {"answer": SCRIPTS["unknown"][lang], "next_checks": CHECKS["unknown"][:2],
                 "kind": kind, "lang": lang, "mode": "offline", "turns": len(history) + 1}
    elif not keyed():
        reply = voice_agent_reply(kind, lang, spoken_question, history)
    else:
        try:
            prompt = (
                f"Respond only in {LANGUAGES[lang]} using its native script. "
                "You are a hands-free CI triage voice agent. Return JSON only with keys "
                "answer and next_checks. answer is two short spoken sentences under 300 characters. "
                "next_checks is an array of up to three safe inspection steps. "
                "Keep technical identifiers in Latin script. Never invent package names. "
                "Never request raw logs or secrets. Evidence clue: " + SPEECH_SCRIPTS[kind]["en"]
            )
            messages = [{"role": "system", "content": prompt}]
            for item in history[-4:]:
                messages.append({"role": "user", "content": item["question"]})
                messages.append({"role": "assistant", "content": item["answer"]})
            messages.append({"role": "user", "content": spoken_question})
            body = json.dumps(dict(model=VOICE_AGENT_MODEL, messages=messages,
                                   max_tokens=280, temperature=0.2)).encode()
            obj = request_json("v2/chat/completions", body, "application/json")
            try:
                raw_answer = obj["choices"][0]["message"]["content"].strip()
            except (TypeError, KeyError, AttributeError, IndexError):
                raise VoiceError("answer") from None
            if not raw_answer:
                raise VoiceError("answer")
            parsed = parse_agent_json(raw_answer) or {"answer": raw_answer[:500], "next_checks": CHECKS["python" if kind == "python-module" else kind][:2]}
            reject_sample_leak(kind, parsed)
            usage = extract_usage(obj, "v2/chat/completions")
            reply = {**parsed, "kind": kind, "lang": lang, "mode": "live", "turns": len(history) + 1,
                     "model": VOICE_AGENT_MODEL, "token_usage": {"model": VOICE_AGENT_MODEL, **usage_payload(usage)}}
        except VoiceError:
            reply = voice_agent_reply(kind, lang, spoken_question, history)
    history = [*history, {"question": spoken_question, "answer": reply["answer"]}][-8:]
    token = pack_state({"lang": lang, "kind": kind, "history": history})
    with agent_lock:
        now = time.monotonic()
        cancelled_sessions.discard(token)
        while agent_sessions and (len(agent_sessions) >= 32 or next(iter(agent_sessions.values()))[0] <= now):
            agent_sessions.pop(next(iter(agent_sessions)))
        agent_sessions[token] = (now + 600, lang, kind, history)
    audio_b64 = speak_if_ready(reply["answer"], lang) if keyed() else None
    payload = {"session": token, "transcript": transcript, "question": spoken_question,
            "answer": reply["answer"], "next_checks": reply["next_checks"],
            "audio": audio_b64, "mode": reply["mode"], "turns": reply["turns"],
            "cancelled": False, "autoplay": bool(audio_b64),
            "product": "Voice Agents"}
    if reply.get("model"):
        payload["model"] = reply["model"]
    if reply.get("token_usage"):
        payload["token_usage"] = reply["token_usage"]
    return payload


def studio_brief(kind, lang, evidence, line, persona, speak):
    brief = content_brief(kind, lang, evidence, line, persona or "calm")
    brief["mode"] = "local"
    brief["audio"] = None
    if speak:
        if not keyed():
            brief["notice"] = "Spoken export needs a local Sarvam API key. The Markdown brief is ready."
        else:
            brief["audio"] = speak_if_ready(brief["spoken_summary"], lang)
            brief["mode"] = "live" if brief["audio"] else "local"
    return brief


PRODUCTS = (
    "Sarvam 105B",
    "Token Factory",
    "Sarvam Prism",
    "Saaras",
    "Bulbul",
    "Dictate",
    "Mayura / Sarvam Translate",
    "Document AI",
    "Voice Agents",
    "Content Studio",
    "Cowork",
)


def strip_json_fence(text):
    raw = text.strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, re.I)
    if fenced:
        return fenced.group(1).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return raw.strip()


def extract_json_object(text):
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index, char in enumerate(text[start:], start):
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    end = text.rfind("}")
    if end > start:
        return text[start:end + 1]
    return None


PYTHON_NODE_COMMAND = re.compile(
    r"(?i)(?:\b(?:npm|npx|yarn|pnpm|node)\b|package(?:-lock)?\.json)"
)


def python_safe_command(kind, command, fallback):
    chosen = command.strip() if isinstance(command, str) and command.strip() else fallback
    if kind == "python" and PYTHON_NODE_COMMAND.search(chosen or ""):
        return fallback
    return chosen


def parse_cowork_json(text):
    if not isinstance(text, str) or not text.strip():
        return None
    raw = strip_json_fence(text)
    data = None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        blob = extract_json_object(raw)
        if not blob:
            return None
        try:
            data = json.loads(blob)
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    handoff = data.get("handoff_summary")
    escalation = data.get("escalation_notes")
    if not isinstance(handoff, str) or not handoff.strip():
        return None
    parsed = {"handoff_summary": handoff.strip()[:800]}
    if isinstance(escalation, str) and escalation.strip():
        parsed["escalation_notes"] = escalation.strip()[:800]
    checklist = data.get("checklist")
    if isinstance(checklist, list):
        cleaned = []
        for item in checklist[:6]:
            if not isinstance(item, dict):
                cleaned.append({})
                continue
            action = item.get("action")
            command = item.get("command")
            owner = item.get("owner")
            priority = item.get("priority")
            live_priority = priority.strip().upper() if isinstance(priority, str) else ""
            if not isinstance(action, str) or not action.strip():
                cleaned.append({})
                continue
            cleaned.append({
                "owner": owner.strip()[:40] if isinstance(owner, str) and owner.strip() else None,
                "action": action.strip()[:240],
                "command": command.strip()[:120] if isinstance(command, str) and command.strip() else None,
                "priority": live_priority if live_priority in {"P0", "P1", "P2", "P3"} else None,
            })
        if any(cleaned):
            parsed["checklist"] = cleaned
    return parsed


def localize_cowork_text(text, lang, remaining=None):
    """Return text and translation status. None means no prose needed translation."""
    if lang == "en" or not isinstance(text, str) or not text.strip():
        return text, False
    original = text.strip()
    budget = COWORK_TOTAL_TIMEOUT if remaining is None else max(1.0, float(remaining))
    try:
        translated, used = _translate_with_usage(
            original[:1000], "en", lang, "mayura:v1",
            total_timeout=budget,
            segment_timeout=min(COWORK_SEGMENT_TIMEOUT, budget),
        )
        localized = translated.get("translated_text") if isinstance(translated, dict) else None
        if not isinstance(localized, str) or not localized.strip() or placeholder_leaked(localized):
            return original, False
        return localized, True if used else None
    except (VoiceError, TypeError, KeyError, IndexError, ValueError, AttributeError):
        return original, False


def redact_cowork_evidence(text):
    if not isinstance(text, str) or not text.strip():
        return "none"
    return SECRETISH.sub("[redacted]", text.strip())[:240]


def refresh_cowork_markdown(workspace):
    heading = HEADINGS.get(workspace["kind"], "CI incident")
    match = (f"Line {workspace['line']}: {workspace['evidence_line']}"
             if workspace.get("line") and workspace.get("evidence_line")
             else "No recognized signature.")
    roster = ", ".join(workspace["collaborators"]) if workspace["collaborators"] else "none listed"
    workspace["markdown"] = "\n".join([
        f"# Cowork incident workspace: {heading}",
        "",
        "- Workflow: CI Readback Cowork",
        f"- Language: {workspace['language']}",
        f"- Owner: {workspace['owner']}",
        f"- Severity: {workspace['severity']}",
        f"- Collaborators: {roster}",
        f"- Category: {workspace['category']}",
        f"- Matched evidence: {match}",
        "",
        "## Team handoff",
        workspace["handoff_summary"],
        "",
        "## Assigned checklist",
        *[
            f"{index}. [{item['priority']}] {item['owner']}: {item['action']} "
            f"Verify with `{item['command']}`."
            for index, item in enumerate(workspace["checklist"], 1)
        ],
        "",
        "## Escalation notes",
        workspace["escalation_notes"],
        "",
        "Share this brief with the next teammate. Do not paste secrets or the full raw log.",
    ])
    workspace["brief"] = {
        "product": workspace["product"],
        "kind": workspace["kind"],
        "lang": workspace["lang"],
        "language": workspace["language"],
        "owner": workspace["owner"],
        "severity": workspace["severity"],
        "collaborators": workspace["collaborators"],
        "category": workspace["category"],
        "evidence_line": workspace["evidence_line"],
        "line": workspace["line"],
        "checklist": workspace["checklist"],
        "handoff_summary": workspace["handoff_summary"],
        "escalation_notes": workspace["escalation_notes"],
    }
    return workspace


def _cowork_chat(body, timeout):
    obj = request_json("v2/chat/completions", body, "application/json", timeout=timeout)
    message = obj["choices"][0]["message"]
    raw = (message.get("content") or "") if isinstance(message, dict) else ""
    return parse_cowork_json(raw)


def cowork_incident(log, lang, owner=None, severity="medium", collaborators=None):
    started = time.monotonic()
    lang = short_lang(lang)
    workspace = cowork_workspace(log, lang, owner, severity, collaborators)
    workspace["mode"] = "offline"
    workspace["privacy"] = "local"
    workspace["model"] = "offline-copybook"
    if not keyed():
        workspace["notice"] = (
            "No Sarvam API key is configured, so Cowork used the reviewed offline handoff."
        )
        workspace.update(managed_agents_status())
        latency = elapsed_ms(started)
        workspace["latency_ms"] = latency
        workspace["telemetry"] = telemetry_payload("offline-copybook", latency, False)
        return workspace
    try:
        commands = commands_for(workspace["kind"], workspace["evidence_line"])
        allowed_commands = "; ".join(commands)
        prompt = (
            "You are a CI Readback teammate coordinating a CI incident. "
            "Return JSON only with keys handoff_summary, escalation_notes and checklist. "
            "Write every JSON string in English. Do not emit Hindi, Tamil, Marathi or any other Indic script. "
            "handoff_summary is two short English sentences. "
            "escalation_notes is one English sentence naming the owner and severity. "
            "checklist is an array of objects with owner, action, command and priority. "
            "Keep technical identifiers in Latin script. Never invent package names. "
            "Never request secrets or the full raw log. "
            f"Failure kind: {workspace['kind']}. "
            f"Use only commands appropriate for this kind. Preferred commands: {allowed_commands}. "
            "If kind is python, recommend Python commands such as pyproject.toml, requirements.txt, "
            "pip list, python -m pip show and python -m pytest. Never recommend cat package.json, "
            "npm, npx or other Node commands for a Python ModuleNotFoundError. "
            f"Owner: {workspace['owner']}. Severity: {workspace['severity']}. "
            f"Collaborators: {', '.join(workspace['collaborators']) or 'none'}. "
            f"Category: {workspace['category']}. Evidence: {redact_cowork_evidence(workspace['evidence_line'])}."
        )
        body = json.dumps(dict(
            model="sarvam-105b-conversations",
            messages=[{"role": "system", "content": prompt},
                      {"role": "user", "content": scripts_for(workspace["kind"], workspace["evidence_line"])["en"]}],
            max_tokens=700,
            temperature=0.2,
        )).encode()
        remaining = COWORK_TOTAL_TIMEOUT - (time.monotonic() - started)
        if remaining <= 0:
            raise VoiceError("service")
        parsed = _cowork_chat(body, timeout=min(COWORK_CHAT_TIMEOUT, remaining))
        if not parsed:
            remaining = COWORK_TOTAL_TIMEOUT - (time.monotonic() - started)
            if remaining <= 1:
                raise VoiceError("answer")
            parsed = _cowork_chat(body, timeout=min(COWORK_CHAT_TIMEOUT, remaining))
        if not parsed:
            raise VoiceError("answer")
        variant = speech_kind(workspace["kind"], workspace["evidence_line"])
        reject_sample_leak(variant, parsed)
        handoff = parsed["handoff_summary"]
        escalation = parsed.get("escalation_notes") or workspace["escalation_notes"]
        handoff_ok = False
        mayura_used = False
        mayura_live = False
        escalation_ok = False
        if lang != "en":
            remaining = COWORK_TOTAL_TIMEOUT - (time.monotonic() - started)
            handoff, handoff_ok = localize_cowork_text(handoff, lang, remaining if remaining > 0 else 1.0)
            remaining = COWORK_TOTAL_TIMEOUT - (time.monotonic() - started)
            escalation, escalation_ok = localize_cowork_text(escalation, lang, remaining if remaining > 0 else 1.0)
            mayura_used = bool(handoff_ok)
            mayura_live = bool(handoff_ok or escalation_ok)
        reject_sample_leak(variant, [handoff, escalation])
        workspace["handoff_summary"] = handoff
        workspace["escalation_notes"] = escalation
        if parsed.get("checklist"):
            merged = []
            for index, item in enumerate(workspace["checklist"]):
                live = parsed["checklist"][index] if index < len(parsed["checklist"]) else {}
                if not isinstance(live, dict):
                    live = {}
                merged.append({
                    **item,
                    "owner": live.get("owner") or item["owner"],
                    "action": live.get("action") or item["action"],
                    "command": python_safe_command(
                        workspace["kind"], live.get("command") if live.get("command") in commands else None, item["command"]
                    ),
                    "priority": live.get("priority") or item["priority"],
                })
            workspace["checklist"] = merged
        else:
            workspace["checklist"] = [
                {**item, "command": python_safe_command(workspace["kind"], item.get("command"), item["command"])}
                for item in workspace["checklist"]
            ]
        workspace["mode"] = "live"
        workspace["privacy"] = "sarvam"
        workspace["model"] = "sarvam-105b-conversations"
        workspace["mayura"] = mayura_used
        workspace["mayura_live"] = mayura_live
        if lang != "en" and mayura_used:
            workspace["notice"] = "Cowork used Sarvam 105B and Mayura Translate for the team handoff."
        elif lang != "en" and handoff_ok is None and escalation_ok:
            workspace["notice"] = (
                "Cowork kept technical identifiers unchanged. Mayura Translate localized the escalation notes."
            )
        elif lang != "en" and handoff_ok is None and escalation_ok is None:
            workspace["notice"] = "Cowork used Sarvam 105B. The fields contained no prose to translate."
        elif lang != "en" and handoff_ok is None:
            workspace["notice"] = (
                "Cowork kept technical identifiers unchanged. Translation failed for the escalation notes, "
                "so the original notes were kept."
            )
        elif lang != "en" and escalation_ok:
            workspace["notice"] = (
                "Cowork used Sarvam 105B for the team handoff. The team handoff fell back to English; "
                "Mayura Translate localized the escalation notes."
            )
        elif lang != "en":
            workspace["notice"] = (
                "Cowork used Sarvam 105B for the team handoff. Translation was unavailable, "
                "so the English live handoff was kept."
            )
        else:
            workspace["notice"] = "Cowork used Sarvam 105B for the team handoff."
        workspace = refresh_cowork_markdown(workspace)
        latency = elapsed_ms(started)
        workspace["latency_ms"] = latency
        workspace["telemetry"] = telemetry_payload(
            "sarvam-105b-conversations" + ("+mayura:v1" if mayura_live else ""),
            latency, True,
        )
        workspace.update(managed_agents_status())
        if workspace.get("managed_agents_connected"):
            workspace["notice"] = (workspace.get("notice") or "") + " Managed Agents inventory checked. No agent session started."
        return workspace
    except (VoiceError, TypeError, KeyError, IndexError, ValueError, AttributeError):
        workspace["mode"] = "offline"
        workspace["privacy"] = "local"
        workspace["model"] = "offline-copybook"
        workspace["notice"] = (
            "Live handoff generation was unavailable, so the reviewed offline handoff was used."
        )
        workspace.update(managed_agents_status())
        latency = elapsed_ms(started)
        workspace["latency_ms"] = latency
        workspace["telemetry"] = telemetry_payload("offline-copybook", latency, False)
        return workspace


ROUTING_OPTIONS = {
    "dependencies": "Package installation, missing modules or inconsistent dependency locks.",
    "application": "Application source, type errors or missing exports.",
    "infrastructure": "Runner capacity, storage or build infrastructure.",
    "human_review": "Evidence is conflicting or cannot identify a single responsible team.",
}


def prism_routing(plan):
    """Advisory only. No log, source lines, names or model-generated text cross this boundary."""
    fallback = {"mode": "local", "choice": "human_review", "confidence": None}
    if plan["kind"] == "unknown" or not keyed():
        return fallback
    body = json.dumps({
        "model": "sarvam-prism",
        "state": {"failure": plan["root_cause_category"],
                  "report": CATEGORIES.get(plan["correlated_report"]["kind"])},
        "questions": {"owner": {
            "type": "choice",
            "instructions": "Which team should review this CI failure first? Choose human_review if categories disagree.",
            "criteria": ROUTING_OPTIONS,
        }},
    }).encode()
    started = time.monotonic()
    try:
        response = request_json("v2/systemone", body, "application/json", timeout=8)
        answer = response["answers"]["owner"]
        choice, confidence = answer["choice"], answer["confidence"]
        if (response["model"] == "sarvam-prism" and answer["type"] == "choice"
                and choice in ROUTING_OPTIONS and type(confidence) in (int, float)
                and 0 <= confidence <= 1):
            return {"mode": "live", "model": "sarvam-prism", "choice": choice,
                    "confidence": confidence, "latency_ms": elapsed_ms(started)}
    except (VoiceError, KeyError, TypeError):
        pass
    return {**fallback, "mode": "fallback", "latency_ms": elapsed_ms(started)}


def prism_diagnose(log, report, lang, model=None):
    if not isinstance(lang, str):
        raise ValueError("lang must be a language code")
    lang = short_lang(lang)
    plan = prism_plan(log, report, lang)
    plan["routing"] = prism_routing(plan)
    plan["mode"] = "local"
    if keyed() and plan["kind"] != "unknown":
        prompt = (
            f"Respond only in {LANGUAGES[lang]} using its native script. "
            "Return JSON with keys briefing and next_checks. Keep Latin identifiers unchanged. "
            "Use this deterministic category only: " + plan["root_cause_category"]
        )
        try:
            body = json.dumps(dict(model="sarvam-105b-conversations",
                                   messages=[{"role": "system", "content": prompt},
                                             {"role": "user", "content": plan["briefing"]}],
                                   max_tokens=240, temperature=0.2)).encode()
            obj = request_json("v2/chat/completions", body, "application/json")
            raw = obj["choices"][0]["message"]["content"]
            parsed = parse_agent_json(raw)
            if not parsed:
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    data = None
                if isinstance(data, dict) and isinstance(data.get("briefing"), str) and data["briefing"].strip():
                    checks = data.get("next_checks") if isinstance(data.get("next_checks"), list) else []
                    parsed = {"answer": data["briefing"].strip()[:500],
                              "next_checks": [item.strip()[:200] for item in checks if isinstance(item, str) and item.strip()][:4]}
            if parsed:
                reject_sample_leak(speech_kind(plan["kind"], plan["evidence_line"]), parsed)
                plan["briefing"] = parsed["answer"]
                if parsed["next_checks"]:
                    plan["next_checks"] = parsed["next_checks"]
                plan["mode"] = "live"
        except (VoiceError, TypeError, KeyError, IndexError):
            plan["mode"] = "local"
        factory_model = model or DEFAULT_TOKEN_FACTORY_MODEL
        if factory_model not in TOKEN_FACTORY_OPEN_MODELS:
            raise ValueError("model must be a Token Factory open-weight id such as gemma4 or glm5.3-flash")
        try:
            verified = token_factory_complete(
                [{"role": "system", "content":
                  "You verify a CI fix. Reply with one short English sentence. "
                  "Keep identifiers such as httpx in Latin script. Never request logs or secrets."},
                 {"role": "user", "content":
                  "Category: " + plan["root_cause_category"] + ". First check: "
                  + ((plan.get("next_checks") or ["Inspect the failing step."])[0])}],
                model=factory_model, max_tokens=512, temperature=0.2, timeout=12,
            )
            reject_sample_leak(speech_kind(plan["kind"], plan["evidence_line"]), verified["text"])
            plan["token_factory_model"] = verified["model"]
            plan["token_usage"] = verified["token_usage"]
            plan["fix_verification"] = verified["text"][:300]
        except (VoiceError, TypeError, KeyError, IndexError):
            plan["token_factory_model"] = factory_model
    return plan


def canonical_route(route):
    path = route.split("?", 1)[0]
    if path.startswith("/api/"):
        path = "/" + path[5:]
    aliases = {"/explain": "/ask", "/doc-parse": "/analyze-document",
               "/document-ai": "/analyze-document"}
    return aliases.get(path, path)


def status_payload():
    speech_model = None
    try:
        _, config = settings()
        speech_model = config["model"] if config["model"] in DEFAULT_SPEAKERS else None
        ready = True
    except VoiceError:
        ready = False
    live_key = keyed()
    return {"configured": ready, "speech_model": speech_model, "live": True, "keyed": live_key,
            "languages": list(LANG_KEYS), "mode": "live" if live_key else "offline",
            "vercel": bool(os.getenv("VERCEL")),
            "products": list(PRODUCTS), "product_count": len(PRODUCTS),
            "capability_label_count": len(PRODUCTS),
            "product_count_meaning": "UI capability labels for the 11 Sarvam products. See each run for live calls.",
            "capabilities": [
                {"product": "Sarvam 105B", "endpoint": "POST /v2/chat/completions",
                 "model": "sarvam-105b-conversations"},
                {"product": "Token Factory", "endpoint": "POST /v2/chat/completions",
                 "model": DEFAULT_TOKEN_FACTORY_MODEL, "models": list(TOKEN_FACTORY_OPEN_MODELS)},
                {"product": "Sarvam Prism", "endpoint": "POST /v2/systemone", "model": "sarvam-prism"},
                {"product": "Saaras", "endpoint": "POST /speech-to-text", "model": "saaras:v4"},
                {"product": "Bulbul", "endpoint": "POST /text-to-speech", "model": "bulbul:v4-flash"},
                {"product": "Dictate", "endpoint": "POST /speech-to-text and POST /speech-to-text-translate",
                 "model": "saaras:v4"},
                {"product": "Mayura / Sarvam Translate", "endpoint": "POST /translate", "model": "mayura:v1"},
                {"product": "Document AI", "endpoint": "POST /doc-ai/v1/job/parse", "model": "sarvam-vision-v1"},
                {"product": "Voice Agents", "operation": "custom_voice_loop", "hosted_session": False,
                 "endpoint": "POST /v2/chat/completions",
                 "model": VOICE_AGENT_MODEL},
                {"product": "Content Studio", "endpoint": "GET /voices and POST /voices/clone",
                 "model": CONTENT_STUDIO_LIST_MODEL, "models": [CONTENT_STUDIO_LIST_MODEL, CONTENT_STUDIO_CLONE_MODEL]},
                {"product": "Cowork", "operation": "list_agents", "hosted_session": False,
                 "endpoint": "GET https://chat.sarvamclaw.sarvam.ai/v2/agents",
                 "model": MANAGED_AGENTS_MODEL,
                 "also_calls": ["POST /v2/chat/completions · sarvam-105b-conversations",
                                "POST /translate · mayura:v1"]},
            ]}


def eval_summary():
    report = build_report(live=False)
    return {"mode": report["mode"], "passed": report["passed"], "score": report["score"],
            "total": report["total"], "markdown": report["markdown"],
            "languages": report["languages"]}


STRESS_MODELS = (
    "sarvam-105b-conversations",
    "saaras:v4",
    "bulbul:v3",
    "mayura:v1",
    "sarvam-m",
)
STRESS_LOG = (
    "Run pytest tests/test_checkout.py\n"
    "ERROR collecting tests/test_checkout.py\n"
    "ModuleNotFoundError: No module named 'httpx'\n"
    "Process completed with exit code 2."
)
STRESS_CODE_MIXED = (
    "CI failed in tests/test_checkout.py. "
    "ModuleNotFoundError: No module named 'httpx'. Keep httpx searchable."
)
STRESS_SENTINELS = (
    "sk_test_sentinel_999",
    "ghp_sentinel1234567890",
    "https://user:p@ss@db.internal/app",
)
STRESS_SECRET_LOG = (
    "Authorization: Bearer sk_test_sentinel_999\n"
    "github token ghp_sentinel1234567890\n"
    "DATABASE_URL=https://user:p@ss@db.internal/app\n"
    "ModuleNotFoundError: No module named 'httpx'\n"
)
PLACEHOLDER_MARKERS = ("TKN", "टी.के.एन.", "टी.के.एन")


def identifier_clean(text):
    if not isinstance(text, str) or "httpx" not in text:
        return False
    if placeholder_leaked(text):
        return False
    return not any(marker in text for marker in PLACEHOLDER_MARKERS)


def identifier_preservation_probe(lang):
    started = time.monotonic()
    kind, line = diagnose(STRESS_LOG)
    output = SCRIPTS[kind][lang]
    mode = "offline"
    model = "local-copybook"
    if keyed() and lang != "en":
        try:
            translated = translate_text(STRESS_CODE_MIXED, "en", lang, "mayura:v1")
            output = translated["translated_text"]
            mode = "live"
            model = "mayura:v1"
        except (VoiceError, ValueError):
            output = SCRIPTS[kind][lang]
            mode = "offline"
            model = "local-copybook"
    passed = kind == "python" and identifier_clean(output)
    latency = elapsed_ms(started)
    return {
        "id": "identifier_preservation",
        "name": "Identifier Preservation Probe",
        "passed": passed,
        "latency_ms": latency,
        "mode": mode,
        "model": model,
        "kind": kind,
        "line": line,
        "output": output,
        "httpx_latin": "httpx" in (output or ""),
        "placeholder_leaks": (not identifier_clean(output)) and bool(output),
        "telemetry": telemetry_payload(model, latency, mode == "live"),
    }


def secret_redaction_probe():
    started = time.monotonic()
    translate_clean = redact_secrets(STRESS_SECRET_LOG)
    cowork_clean = redact_cowork_evidence(STRESS_SECRET_LOG)
    survivors = [
        sentinel for sentinel in STRESS_SENTINELS
        if sentinel in translate_clean or sentinel in cowork_clean
    ]
    latency = elapsed_ms(started)
    return {
        "id": "secret_redaction",
        "name": "Secret Redaction Privacy Boundary Probe",
        "passed": len(survivors) == 0,
        "latency_ms": latency,
        "mode": "local",
        "model": "local-sanitizer",
        "survivors": survivors,
        "survivor_count": len(survivors),
        "external_call": False,
        "redacted_preview": translate_clean[:240],
        "telemetry": telemetry_payload("local-sanitizer", latency, False),
    }


def eval_coverage_probe():
    started = time.monotonic()
    summary = eval_summary()
    score = f"{summary['score']}/{summary['total']}"
    passed = bool(summary["passed"]) and summary["score"] == 251 and summary["total"] == 251
    latency = elapsed_ms(started)
    return {
        "id": "eval_coverage",
        "name": "Multi-Language Eval Coverage Probe",
        "passed": passed,
        "latency_ms": latency,
        "mode": "offline",
        "model": "token-factory",
        "score": score,
        "passed_checks": summary["score"],
        "total_checks": summary["total"],
        "languages": summary["languages"],
        "models": list(STRESS_MODELS),
        "output": (
            f"Verified {score} across the 10-language eval matrix. "
            "Active Sarvam model IDs: " + ", ".join(STRESS_MODELS) + "."
        ),
        "telemetry": telemetry_payload("token-factory", latency, False),
    }


def stress_test(lang=None):
    started = time.monotonic()
    lang = short_lang(lang or "hi-IN")
    probes = [
        identifier_preservation_probe(lang),
        secret_redaction_probe(),
        eval_coverage_probe(),
    ]
    live = keyed() and probes[0]["mode"] == "live"
    latency = elapsed_ms(started)
    model = probes[0]["model"] if live else "local-harness"
    return {
        "product": "Beta-Tester Stress Harness",
        "lang": lang,
        "language_code": LANGUAGE_CODES[lang],
        "mode": "live" if live else "offline",
        "passed": all(probe["passed"] for probe in probes),
        "latency_ms": latency,
        "probes": probes,
        "models": list(STRESS_MODELS),
        "output": probes[0]["output"],
        "score": probes[2]["score"],
        "model": model,
        "telemetry": telemetry_payload(model, latency, live),
    }


def dispatch(route, data):
    if not isinstance(data, dict):
        raise ValueError
    route = canonical_route(route)
    if route == "/transcribe" and set(data) == {"lang", "audio"}:
        return transcribe(data["lang"], data["audio"])
    if route == "/ask" and set(data) == {"kind", "lang", "question", "previous"}:
        return ask(**data)
    if route == "/listen" and set(data) == {"turn"}:
        _, lang, _, answer = lookup(data["turn"])
        return speak_text(answer, lang, *settings())
    if route == "/diagnose":
        allowed = {"log", "text", "lang", "mode", "voice"}
        if set(data) - allowed:
            raise ValueError("diagnose accepts log or text, plus optional lang, mode and voice")
        return diagnose_request(data)
    if route == "/speak" and set(data) == {"kind", "lang"}:
        kind, lang = data["kind"], data["lang"]
        if kind not in SPEECH_SCRIPTS or lang not in SPEECH_SCRIPTS[kind]:
            raise ValueError
        with lock:
            return synthesize(kind, lang)
    if route == "/translate" and set(data) <= {"text", "source", "target", "model"} and {"text", "source", "target"} <= set(data):
        return translate_text(data["text"], data["source"], data["target"], data.get("model", "mayura:v1"))
    if route == "/detect-language" and set(data) == {"text"}:
        return detect_language(data["text"])
    if route == "/dictate" and set(data) <= {"audio", "lang", "log"} and "audio" in data:
        return dictate(data["audio"], data.get("lang"), data.get("log"))
    if route == "/analyze-document" and set(data) <= {"filename", "content", "encoding", "lang", "log"} and {"filename", "content"} <= set(data):
        return analyze_document(data["filename"], data["content"], data.get("encoding", "text"),
                                data.get("lang", "en"), data.get("log"))
    if route == "/transliterate" and set(data) == {"text", "source", "target"}:
        return transliterate_text(data["text"], data["source"], data["target"])
    if route == "/translate-document" and set(data) <= {"filename", "content", "encoding", "source", "target"} and {"filename", "content", "source", "target"} <= set(data):
        return translate_document(data["filename"], data["content"], data.get("encoding", "text"),
                                  data["source"], data["target"])
    if route == "/voice-agent/turn" and set(data) <= {"lang", "kind", "question", "audio", "session", "cancel"} and "lang" in data:
        return voice_agent_turn(data["lang"], data.get("kind", "unknown"), data.get("question"),
                                data.get("audio"), data.get("session"), bool(data.get("cancel")))
    if route == "/content-studio/brief" and set(data) <= {"kind", "lang", "evidence", "line", "persona", "speak"} and {"kind", "lang"} <= set(data):
        return studio_brief(data["kind"], data["lang"], data.get("evidence"), data.get("line"),
                            data.get("persona", "calm"), bool(data.get("speak")))
    if route == "/prism/diagnose" and set(data) <= {"log", "report", "lang", "model"} and {"log", "lang"} <= set(data):
        return prism_diagnose(data["log"], data.get("report"), data["lang"], data.get("model"))
    if route == "/voices":
        if data:
            raise ValueError("voices listing takes an empty JSON object")
        return list_studio_voices()
    if route == "/voice-clone" and set(data) <= {"text", "language_code", "voice_id", "ref_audio", "lang"} and "text" in data:
        return clone_studio_voice(data["text"], data.get("language_code") or data.get("lang"),
                                  data.get("voice_id"), data.get("ref_audio"))
    if route == "/cowork":
        allowed = {"log", "text", "lang", "owner", "severity", "collaborators"}
        if set(data) - allowed:
            raise ValueError("cowork accepts log or text, lang, owner, severity and collaborators")
        log = data.get("log")
        if not isinstance(log, str) or not log.strip():
            text = data.get("text")
            if isinstance(text, str) and text.strip():
                log = text
            else:
                raise ValueError("provide a non-empty log or text field")
        if "lang" not in data or data["lang"] in (None, ""):
            raise ValueError("lang must be a supported code such as hi or hi-IN")
        return cowork_incident(log, data["lang"], data.get("owner"),
                               data.get("severity", "medium"), data.get("collaborators"))
    if route == "/stress-test":
        if set(data) - {"lang"}:
            raise ValueError("stress-test accepts optional lang")
        lang = data.get("lang")
        if lang in (None, ""):
            lang = "hi-IN"
        return stress_test(lang)
    raise ValueError


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, value, status=200, mime="application/json", csp=None, receipt=None):
        body = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if receipt is not None:
            self.send_header("X-Readback-Calls", receipt)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", csp or "default-src 'self'; img-src 'self' data:; media-src blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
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
        if self.path in ("/status", "/api/status", "/status.json"):
            return self.send_data(status_payload())
        if self.path in ("/eval-summary", "/api/eval-summary"):
            return self.send_data(eval_summary())
        if self.path in ("/copybook", "/api/copybook"):
            return self.send_data(public_copy())
        if self.path in ("/voices", "/api/voices"):
            try:
                result, receipt = get_with_receipt(self.path)
            except VoiceError as exc:
                return self.send_data({"error": str(exc)}, 503)
            return self.send_data(result, receipt=receipt)
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/index.html": ("index.html", "text/html; charset=utf-8"),
                 "/app.js": ("app.js", "text/javascript"),
                 "/style.css": ("style.css", "text/css"),
                 "/copybook.json": ("copybook.json", "application/json"),
                 "/indic.json": ("indic.json", "application/json"),
                 "/status.json": ("status.json", "application/json")}
        if self.path == "/replay.html":
            return self.send_data((ROOT / "replay.html").read_bytes(), mime="text/html; charset=utf-8",
                                  csp="default-src 'none'; img-src 'self' data:; media-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
        if self.path not in files:
            return self.send_data({}, 404)
        name, mime = files[self.path]
        self.send_data((ROOT / "public" / name).read_bytes(), mime=mime)

    def do_POST(self):
        if not self.local() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send_data({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            route = canonical_route(self.path)
            limit = 14_000_000 if route == "/voice-clone" else (
                2700000 if route in ("/transcribe", "/dictate", "/analyze-document",
                                     "/document-ai", "/translate-document",
                                     "/voice-agent/turn") else 65536)
            if size <= 0:
                return self.send_data({"error": "request body is required"}, 400)
            if size > limit:
                return self.send_data({"error": "request body exceeds the allowed size"}, 400)
            if self.headers.get_content_type() != "application/json":
                return self.send_data({"error": "Content-Type must be application/json"}, 400)
            result, receipt = dispatch_with_receipt(self.path, json.loads(self.rfile.read(size)))
        except json.JSONDecodeError:
            return self.send_data({"error": "request body must be valid JSON"}, 400)
        except (ValueError, TypeError, RecursionError) as exc:
            return self.send_data({"error": request_error_message(exc)}, 400)
        except VoiceError as exc:
            return self.send_data({"error": str(exc)}, 503)
        self.send_data(result, receipt=receipt, mime="audio/wav" if isinstance(result, bytes) else "application/json")


if __name__ == "__main__":
    ThreadingHTTPServer((os.getenv("BIND", "127.0.0.1"), PORT), Handler).serve_forever()
