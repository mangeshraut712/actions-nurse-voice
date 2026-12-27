"""Local CI Readback handoff for the synthetic Python incident only."""
import argparse
import http.client
import json
import os
import re
import uuid

from pilot_markers import plain_markers

PROMPT = ("Synthetic CI fixture, Python build. File tests/test_client.py:8, import httpx. "
          "ModuleNotFoundError: No module named httpx. CODEOWNERS for tests/test_client.py "
          "is dependency-review. Give the three-line handoff using only this evidence.")
LOCAL = "Offline · tests/test_client.py:8 cannot import httpx. Check the CI interpreter with python -m pip show httpx. Proposed reviewer: dependency-review."


def read_turn(stream):
    parts = []
    finished = False
    size = 0
    for line in stream:
        size += len(line)
        if size > 65536:
            break
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload == b"[DONE]":
            if finished and parts:
                return "".join(parts)
            break
        event = json.loads(payload)
        if not isinstance(event, dict):
            break
        kind = event["type"]
        if finished or kind in ("error", "abort", "tool-error"):
            break
        if kind == "text-delta":
            parts.append(event["delta"])
        if kind == "finish":
            if event.get("finishReason") != "stop":
                break
            finished = True
    raise ValueError("Incomplete agent response")


def post(path, body, key):
    # Allow a quiet interval beyond the 15-second event-stream heartbeat.
    conn = http.client.HTTPSConnection("chat.sarvamclaw.sarvam.ai", timeout=45 if path == "/v1/responses" else 15)
    try:
        conn.request("POST", path, json.dumps(body), {
            "Authorization": "Bearer " + key, "Content-Type": "application/json",
            "X-Panja-Origin": "managed_agents"})
        with conn.getresponse() as response:
            if response.status not in (200, 201):
                raise ValueError("Provider unavailable")
            if path == "/v1/conversations":
                return json.loads(response.read())["id"]
            return read_turn(iter(lambda: response.readline(65537), b""))
    finally:
        conn.close()


MARKERS = (
    r"(?<![\w/.-])tests/test_client\.py:8(?!\w|\.\d)",
    r"(?<![\w.-])httpx(?![\w\[-]|\.\w)",
    r"(?<![\w.-])dependency-review(?![\w-]|\.\w)",
)


def handoff(agent, key, send=post):
    if not agent or not key:
        return LOCAL
    try:
        session = send("/v1/conversations", {"agentId": agent}, key)
        if not isinstance(session, str) or not session.strip():
            return LOCAL
        reply = send("/v1/responses", {"id": session, "agentId": agent,
                     "message": {"role": "user", "id": str(uuid.uuid4()),
                                 "parts": [{"type": "text", "text": PROMPT}]}}, key)
        plain = plain_markers(reply) if isinstance(reply, str) else ""
        if all(re.search(pattern, plain) for pattern in MARKERS):
            return "Managed agent · review suggested handoff before acting\n" + "".join(
                c for c in reply if c.isprintable() or c == "\n")
    except (ValueError, TypeError, KeyError, OSError, http.client.HTTPException):
        pass
    return LOCAL


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Send one synthetic turn. Uses provider credits.")
    args = parser.parse_args()
    result = handoff(os.getenv("CI_READBACK_AGENT_ID"), os.getenv("SARVAM_API_KEY")) if args.live else LOCAL
    print(result)
    if args.live and result == LOCAL:
        raise SystemExit(1)
