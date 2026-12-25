# Actions Nurse Voice

Ask why a build failed in Marathi, Hindi or English. Actions Nurse finds the first matching line locally. Sarvam transcribes a question, suggests a check and reads the answer aloud.

**[Download the interactive replay](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/replay.html)** and open the saved HTML in your browser. Choose a language, play the question and reveal the answer. This offline example contains recorded Sarvam API responses to synthetic speech. It needs no network or key. The Docker app below handles new conversations.

[Watch the 38-second demo](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/demo.mp4) · [Download the recording](demo.mp4)

A developer sees an English traceback and wants an explanation in Marathi. The module name stays visible on line 7 so they can search for it exactly. Sarvam’s latest TTS model reads the next checks in their chosen language. Switch languages and the evidence stays put.

| Time | What to listen for |
| --- | --- |
| 0:03 | Marathi · missing Python module |
| 0:15 | Hindi · same evidence and suggested checks |
| 0:24 | English · compare the technical terms |
| 0:35 | Exit code alone · the app asks for more context |

The recording uses a synthetic log and real Sarvam audio. It cuts out request latency. The waveform illustrates playback progress. This is an AI-assisted build for the Sarvam Year-End Hackathon, Beta Testers track.

## Try it locally

Clone this repository and enter its directory. Create the configuration directory before starting Compose, even for the free text-only walkthrough.

```sh
mkdir -p "$HOME/.config/actions-nurse-voice"
chmod 700 "$HOME/.config/actions-nurse-voice"
docker compose up -d --build
```

Open http://127.0.0.1:8787/ and choose a failure. Try pasting these two lines and change languages. Only the second line should be highlighted.

```text
Run npm run build
src/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".
```

## Try a live conversation

1. Save your Sarvam API key as plain text in `~/.config/actions-nurse-voice/key` with mode 600. This alone enables speech recognition and chat for accounts with access. Keep credentials outside this repository.
2. Select Marathi, Hindi or English in the briefing. Under **Ask about this failure**, pick a starter question or record up to 15 seconds. Use localhost or 127.0.0.1 and allow microphone access if prompted.
3. Play back the recording locally. Discard it or press **Transcribe with Sarvam**. Correct any recognition errors, then press **Ask**. Avoid pasting any log content or secrets into a question.
4. Try “What if that looks right?” in the same language. The model receives the last exchange as context. Clear chat or change language or log to start over. Check suggestions against the actual build.
5. For **Listen to answer** and the original briefing, configure speech output below.

## Enable Sarvam’s latest TTS model

Use a compatible Sarvam TTS model and language-specific speaker identifiers available to your account. Save a plain text file named `key` containing only your API key and a `settings.json` like this in the configuration directory above. Replace every placeholder privately.

```json
{"model":"YOUR_MODEL","voices":{"mr":"MARATHI_SPEAKER","hi":"HINDI_SPEAKER","en":"ENGLISH_SPEAKER"}}
```

Set both files to mode 600. Press play to request audio. If you lack compatible access, the recording demonstrates speech and all local text features still work.


Restart the container after changing settings to clear its audio cache. Stop with `docker compose down`.

## What leaves your device

The local Python service reads up to 12,000 characters and selects the first matching line. The app never automatically forwards log text, filenames or matched identifiers. Sarvam receives only the following on the indicated actions.

| Action | Data sent |
| --- | --- |
| Play briefing | Prewritten explanation and speech settings |
| Transcribe | Reviewed recording and language via Saaras v4 |
| Ask | Question, generic diagnosis, language and at most the last exchange via Sarvam 105B Conversations |
| Listen | Selected AI answer and speech settings |

Calls use your API key and may consume credits. Audio and chat are not written to disk by the running app. Clear chat resets the browser view. The local server keeps up to 32 exchanges in memory. References expire after ten minutes and expired entries are evicted on the next successful question or process restart. Restart to clear memory immediately. Keep this local service off the public network.

## Scope and verification

The pre-existing MIT-licensed [Actions Nurse](https://github.com/mangeshraut712/actions-nurse) 0.1.2, originally developed for an earlier hackathon, supplied four matching rules (see ACTIONS-NURSE-LICENSE). The voice interface, localized scripts and service are new. Samples are synthetic. Matches are hints, not proof of root cause. Unknown failures get a local request for more evidence in the selected language. Chat is disabled until a rule matches. No repository access or automated remediation is involved.

Run `docker compose exec -T voice python -m unittest discover -s tests -v` and `node --check public/app.js`. The unit tests make no live speech requests. For manual verification play the Python sample in all three languages, pause, seek and switch speed. Check a blank log and a log containing only an exit code.

For a keyless check, run `python checks/offline.py` from this directory with Python, FFmpeg and FFprobe installed. It fully decodes all six recorded audio clips and exercises five synthetic diagnoses and the missing-key fallback through the real local HTTP service. It uses an empty temporary configuration and an ephemeral loopback port, with provider requests disabled. This checks recorded audio integrity and local behavior, not fresh Sarvam responses, browser playback, microphone access or latency.

With Playwright, Chrome and Playwright WebKit installed and the Docker app running, run `node checks/browser.cjs` from this directory. The check plays the recorded examples offline, then uses mock chat replies to verify mobile layout, text rendering and conversation isolation without spending credits.
