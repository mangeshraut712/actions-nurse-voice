# CI Readback · local agent pilots

Default to offline samples with `python3 managed_handoff.py` and `python3 voice_triage.py`. Neither pilot is part of the public live receipt. The dashboard chat checks and simulated tests do not prove deployed sessions.

Use only a verified free balance with paid fallback disabled. Keep configuration in private local environment variables. Do not put keys or session IDs into source, receipts or screenshots.

* [Cowork](https://docs.sarvam.ai/managed-agents/quickstart) requires the deployed tool-free CI Readback Handoff version. Set CI_READBACK_AGENT_ID and SARVAM_API_KEY locally. Running `python3 managed_handoff.py --live` requests one synthetic handoff. Compare the suggested reviewer against the supplied CODEOWNERS fixture. The three string checks do not establish correctness. No repository changes are executed.
* [Samvaad](https://docs.sarvam.ai/voice-agents/deploy/sdks/python) requires the optional sarvam-conv-ai-sdk package and a committed CI Readback Voice version configured for the line 8 httpx incident. Set SAMVAAD_ORG_ID, SAMVAAD_WORKSPACE_ID, SAMVAAD_APP_ID and SAMVAAD_API_KEY locally. Use a synthetic voice asking “कौन सा पैकेज नहीं मिला?” in a mono 16 kHz PCM16 WAV up to ten seconds. Running `python3 voice_triage.py --live sample.wav` transmits that file to the agent. The test checks for httpx in a bot transcript after user speech. It does not measure playback quality. No microphone or outbound phone call is used.

## What we verified on 27 December

The Voice Agents draft answered a Hindi follow-up with line 8, `httpx` and `python -m pip show httpx`. It explicitly denied changing the build. Cowork Playground first proposed the owner named in a synthetic CODEOWNERS fixture. On a different synthetic incident at `src/payroll.py:19`, it preserved `rich` and left the reviewer unassigned. These were hosted dashboard text turns. The CLI transports have only been tested with simulations. Neither audio quality nor deployed execution is verified.

For the voice pilot install the headless SDK with `python3 -m pip install sarvam-conv-ai-sdk==1.1.1` in a Python 3.11+ environment. Configure the voice agent with the synthetic Python import failure on line 8 and ask it to preserve httpx and suggest one read-only check. Configure the handoff agent to use only supplied evidence, quote the source location, suggest one reversible check and defer to a human when the owner is missing. Disable external tools.

## Reading the exit status

Without arguments, both commands print a local example and exit 0. With `--live`, a fallback prints the offline example and exits 1. A successful live check requires a matching transcript or handoff. For example, httpx-socks alone cannot satisfy the httpx check. Always inspect the answer for meaning. A matching response cannot establish audio quality or leaderboard credit.
