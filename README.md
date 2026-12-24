# Actions Nurse Voice

Hear a short explanation of a failed build in English, Marathi or Hindi with Sarvam’s latest TTS model.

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

## Enable speech with your own Sarvam access

Use a compatible Sarvam TTS model and language-specific speaker identifiers available to your account. Save a plain text file named `key` containing only your API key and a `settings.json` like this in the configuration directory above. Replace every placeholder privately.

```json
{"model":"YOUR_MODEL","voices":{"mr":"MARATHI_SPEAKER","hi":"HINDI_SPEAKER","en":"ENGLISH_SPEAKER"}}
```

Set both files to mode 600. Press play to request audio. If you lack compatible access, the recording demonstrates speech and all local text features still work.


Restart the container after changing settings to clear its audio cache. Stop with `docker compose down`.

## What leaves your device

The local Python service reads up to 12,000 characters and selects the first matching line. The raw log stays in the browser and local service. Only a fixed explanation, language, voice and model are sent with authentication to Sarvam on a cache miss. A new briefing may consume credits. Playback progress uses a decorative bar display. No recordings are written by the app. Do not expose this demo to the network.

## Scope and verification

The pre-existing MIT-licensed [Actions Nurse](https://github.com/mangeshraut712/actions-nurse) 0.1.2, originally developed for an earlier hackathon, supplied four matching rules (see ACTIONS-NURSE-LICENSE). The voice interface, localized scripts and service are new. Samples are synthetic. Matches are hints, not proof of root cause. Other failures get a request for more evidence. No repository access or automated remediation is involved.

Run `docker compose exec -T voice python -m unittest discover -s tests -v` and `node --check public/app.js`. The unit tests make no live speech requests. For manual verification play the Python sample in all three languages, pause, seek and switch speed. Check a blank log and a log containing only an exit code.
