"""Test the CI Readback Samvaad agent with a short, synthetic Hindi question."""
import asyncio
import re
import sys
import os
import uuid
import wave

from pilot_markers import plain_markers


def mentions_httpx(text):
    return bool(re.search(r"(?<![\w.-])httpx(?![\w\[-]|\.\w)", plain_markers(text), re.IGNORECASE))


def question(path):
    with wave.open(path, "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise ValueError("Expected mono PCM16 at 16 kHz")
        n = wav.getnframes()
        if not 0 < n <= 160000:
            raise ValueError("Expected at most ten seconds")
        data = wav.readframes(n)
        if len(data) != 2 * n:
            raise ValueError("Truncated question")
        return data


async def run(agent, data, answered, timeout=30):
    try:
        async with asyncio.timeout(timeout):
            await agent.start()
            await agent.wait_for_connect(timeout=5.0)
            for i in range(0, len(data), 640):
                await agent.send_audio(data[i:i+640].ljust(640, b'\0'))
                await asyncio.sleep(.02)
            for _ in range(500):
                if answered.is_set():
                    return True
                await agent.send_audio(bytes(640))
                await asyncio.sleep(.02)
            return answered.is_set()
    finally:
        try:
            await asyncio.wait_for(agent.stop(), 3)
        except Exception:
            print("Voice session shutdown unconfirmed. Check the agent console.", file=sys.stderr)


async def triage(data):
    from pydantic import SecretStr
    from sarvam_conv_ai_sdk import AsyncSamvaadAgent, InteractionConfig, InteractionType, Role
    from sarvam_conv_ai_sdk.messages.types import UserIdentifierType
    config = InteractionConfig(user_identifier_type=UserIdentifierType.CUSTOM,
        user_identifier="ci-sample-" + uuid.uuid4().hex, org_id=os.environ["SAMVAAD_ORG_ID"],
        workspace_id=os.environ["SAMVAAD_WORKSPACE_ID"], app_id=os.environ["SAMVAAD_APP_ID"],
        interaction_type=InteractionType.CALL, sample_rate=16000)
    answered = asyncio.Event()
    heard = False

    async def transcript(msg):
        nonlocal heard
        if msg.role == Role.USER and msg.content.strip():
            heard = True
        elif heard and msg.role == Role.BOT and mentions_httpx(msg.content):
            answered.set()

    agent = AsyncSamvaadAgent(api_key=SecretStr(os.environ["SAMVAAD_API_KEY"]),
        config=config, transcript_callback=transcript)
    return await run(agent, data, answered)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", metavar="SYNTHETIC_WAV", help="Send the sample to Samvaad. Uses provider credits.")
    args = parser.parse_args()
    ok = False
    if args.live is not None:
        try:
            ok = asyncio.run(triage(question(args.live)))
        except Exception:
            print("Voice test unavailable. Check SDK, configuration and WAV format.")
    print("Samvaad transcript mentioned httpx after user speech. Audio quality unverified." if ok
          else "Offline sample · line 8 is missing httpx. Check python -m pip show httpx.")
    if args.live is not None and not ok:
        sys.exit(1)
