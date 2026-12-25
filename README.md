# Actions Nurse Voice

Ask why a build failed in 10 Indian languages. Actions Nurse finds the first matching line locally. Sarvam transcribes a question, translates a briefing, dictates an incident note and reads answers aloud.

**Live static demo (no API key):** [https://actions-nurse-voice.vercel.app](https://actions-nurse-voice.vercel.app)

**[Download the interactive replay](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/replay.html)** and open the saved HTML in your browser. Recorded Sarvam audio is included for English, Hindi and Marathi. The other seven languages show the reviewed briefing text. This offline example needs no network or key. The Docker app below handles new conversations.

[Watch the 38-second demo](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/demo.mp4) · [Download the recording](demo.mp4)

A developer sees an English traceback and wants an explanation in Tamil or Marathi. The module name `httpx` stays in Latin script so they can search for it exactly. Switch languages and the evidence stays put.

This is an AI-assisted build for the Sarvam Year-End Hackathon, Beta Testers track.

## Architecture

```mermaid
flowchart LR
  subgraph client [Browser]
    UI[10-language CI Readback UI]
    LocalRules[Local rule diagnosis]
    Replay[Recorded Sarvam replay]
  end
  subgraph local [Loopback Python server]
    API["/api/*"]
    Copybook[Reviewed copybook]
  end
  subgraph sarvam [Sarvam AI]
    STT["saaras:v4 speech-to-text"]
    TranslateSTT[speech-to-text-translate]
    Chat[sarvam-105b-conversations]
    TTS[bulbul:v4-flash]
    Mayura[mayura:v1]
    LID[text-lid]
    DocAI[Document AI parse]
  end
  UI --> LocalRules
  UI --> Replay
  UI -->|live Docker only| API
  API --> Copybook
  API --> STT
  API --> TranslateSTT
  API --> Chat
  API --> TTS
  API --> Mayura
  API --> LID
  API --> DocAI
```

When the page is served as static files, diagnosis, language switching, recorded replay and the incident-note builder run in the browser. Live Sarvam calls activate only on the local Docker server.

## Verified Sarvam models

| Capability | Endpoint | Model |
| --- | --- | --- |
| Follow-up coaching | `POST /v2/chat/completions` | `sarvam-105b-conversations` |
| Speech to text | `POST /speech-to-text` | `saaras:v4` |
| Speech translation | `POST /speech-to-text` `mode=translate` and `POST /speech-to-text-translate` | `saaras:v4` for the current STT endpoint; the legacy translate endpoint uses its documented `saaras:v3` payload |
| Text to speech | `POST /text-to-speech` | `bulbul:v4-flash` or `bulbul:v3` |
| Translation | `POST /translate` | `mayura:v1` (optional `sarvam-translate:v1`) |
| Language identification | `POST /text-lid` | text-lid |
| PDF build reports | `POST /doc-ai/v1/job/parse` | Document AI / Sarvam Vision |

## 10-language coverage

| Code | Language | Briefing | Starter questions | TTS `language_code` |
| --- | --- | --- | --- | --- |
| `en` | English | yes | yes | `en-IN` |
| `hi` | Hindi | yes | yes | `hi-IN` |
| `mr` | Marathi | yes | yes | `mr-IN` |
| `bn` | Bengali | yes | yes | `bn-IN` |
| `ta` | Tamil | yes | yes | `ta-IN` |
| `te` | Telugu | yes | yes | `te-IN` |
| `gu` | Gujarati | yes | yes | `gu-IN` |
| `kn` | Kannada | yes | yes | `kn-IN` |
| `ml` | Malayalam | yes | yes | `ml-IN` |
| `pa` | Punjabi | yes | yes | `pa-IN` |

Technical identifiers such as `httpx`, `TS2305`, `ENOSPC`, `package.json` and file paths stay in Latin script in every briefing.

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

## Static demo with zero API key

Serve the repository root or the `public/` directory over HTTPS. `index.html` opens `public/index.html`. The static UI:

- pastes or samples a CI log
- runs the same deterministic rules in the browser
- switches among all 10 briefings
- plays the recorded Sarvam replay for the Python sample in English, Hindi and Marathi
- builds a copyable incident note

It does not call Sarvam. Live buttons stay disabled until the local server reports `live: true`.

## Try a live conversation

1. Save your Sarvam API key as plain text in `~/.config/actions-nurse-voice/key` with mode 600. This alone enables speech recognition, chat, translation, language identification, dictate and PDF Document AI for accounts with access. Keep credentials outside this repository.
2. Select a briefing language. Under **Ask about this failure**, pick a starter question or record up to 15 seconds. Use localhost or 127.0.0.1 and allow microphone access if prompted.
3. Play back the recording locally. Discard it or press **Transcribe with Sarvam**. Correct any recognition errors, then press **Ask**. Avoid pasting any log content or secrets into a question.
4. Use **Auto-detect language** on a typed or dictated question, or **Translate briefing** to render the current explanation in another supported language.
5. Use **Dictate incident note** to turn a short recording into a GitHub-ready summary beside the matched evidence line.
6. Upload a `.txt`, `.log` or `.json` report for local parsing. Upload a `.pdf` only if you intend to send that file to Sarvam Document AI.
7. For **Listen to answer** and the original briefing, configure speech output below.

## Enable Sarvam speech output

Use a compatible Sarvam TTS model and speaker identifiers available to your account. Save a plain text file named `key` containing only your API key and a `settings.json` like this in the configuration directory above. Replace every placeholder privately.

Existing 3-language files still work. Missing voices fall back to `default_speaker`, then to `shubh_enhi_ads` for `bulbul:v4-flash` or `shubh` for `bulbul:v3`.

```json
{"model":"bulbul:v4-flash","default_speaker":"shubh_enhi_ads","voices":{"en":"shubh_enhi_ads","hi":"shubh_enhi_ads","mr":"shubh_enhi_ads"}}
```

Legacy example:

```json
{"model":"YOUR_MODEL","voices":{"mr":"MARATHI_SPEAKER","hi":"HINDI_SPEAKER","en":"ENGLISH_SPEAKER"}}
```

Set both files to mode 600. Press play to request audio. If you lack compatible access, the recording demonstrates speech and all local text features still work.

Restart the container after changing settings to clear its audio cache. Stop with `docker compose down`.

## Privacy boundary

The local Python service reads up to 12,000 characters and selects the first matching line. The app never automatically forwards log text, filenames or matched identifiers. Sarvam receives only the following on the indicated actions.

| Action | Data sent | Stays local |
| --- | --- | --- |
| Paste or sample a log | nothing | full log and matched line |
| Upload `.txt` / `.log` / `.json` | nothing | report text |
| Upload `.pdf` with a local key | PDF bytes to Document AI | diagnosis after text returns |
| Upload `.pdf` with no key | nothing | PDF remains on device; fallback message shown |
| Play briefing | Prewritten explanation and speech settings | raw log |
| Transcribe | Reviewed recording and language via Saaras v4 | log text |
| Detect language | Question text via text-lid | log text |
| Translate | Briefing, check or reply via Mayura, with technical tokens restored locally | raw log |
| Dictate | Incident recording via Saaras v4 and speech-to-text-translate | raw log except the already matched evidence line copied into the local note |
| Ask | Question, generic diagnosis, language and at most the last exchange via Sarvam 105B Conversations | raw log |
| Listen | Selected AI answer and speech settings | raw log |
| Static demo | nothing | everything |

Calls use your API key and may consume credits. Audio and chat are not written to disk by the running app. Clear chat resets the browser view. The local server keeps up to 32 exchanges in memory. References expire after ten minutes and expired entries are evicted on the next successful question or process restart. Restart to clear memory immediately. Keep this local service off the public network.

## Scope and verification

The pre-existing MIT-licensed [Actions Nurse](https://github.com/mangeshraut712/actions-nurse) 0.1.2, originally developed for an earlier hackathon, supplied four matching rules (see ACTIONS-NURSE-LICENSE). The voice interface, localized scripts and service are new. Samples are synthetic. Matches are hints, not proof of root cause. Unknown failures get a local request for more evidence in the selected language. Chat is disabled until a rule matches. No repository access or automated remediation is involved.

```sh
python -m unittest discover -s tests -v
node --check public/app.js
```

The unit tests make no live speech requests. They cover all 10 languages, Mayura translation, text-lid, dictate, document analysis, backward-compatible `settings.json`, Latin-script identifier preservation and static-mode fallback.

With Docker, the same tests can run as `docker compose exec -T voice python -m unittest discover -s tests -v`.

For manual verification play the Python sample in English, Hindi and Marathi, pause, seek and switch speed. Check a blank log and a log containing only an exit code. On the static demo, confirm the status line reads `Static demo · no API key` and that language switching still updates the briefing.

With Playwright, Chrome and Playwright WebKit installed and the Docker app running, run `node checks/browser.cjs` from this directory. The check plays the recorded examples offline, then uses mock chat replies to verify mobile layout, text rendering and conversation isolation without spending credits.
