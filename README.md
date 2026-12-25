# Actions Nurse Voice · CI Readback

Ask why a build failed in 10 Indian languages. Actions Nurse finds the first matching line locally. Sarvam transcribes, translates, transliterates, triages, and reads the answer aloud.

**Live demo:** [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/)

**Demo video:** [Watch the 38-second demo](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/demo.mp4) · [Download the recording](demo.mp4)

**[Download the interactive replay](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/replay.html)** and open the saved HTML in your browser. Recorded Sarvam audio is included for English, Hindi and Marathi. The other seven languages show the reviewed briefing text. This replay needs no network or key.

A developer sees an English traceback and wants an explanation in Tamil or Marathi. The module name `httpx` stays in Latin script so they can search for it exactly. Switch languages and the evidence stays put.

This is an AI-assisted build for the Sarvam Year-End Hackathon, Beta Testers track.

## Architecture

```mermaid
flowchart LR
  subgraph client [Browser]
    UI[10-language CI Readback UI]
    Samples[One-click sample CI logs]
    Badge[Live or offline mode badge]
  end
  subgraph vercel [Vercel Python function]
    Entry["api/index.py class handler"]
    API["/api/*"]
    Copybook[Reviewed copybook]
    Prism[Sarvam Prism planner]
    Studio[Content Studio briefs]
    Agent[Voice Agent sessions]
    Cowork[Cowork incident workspace]
  end
  subgraph sarvam [Sarvam AI]
    Chat["Sarvam 105B /v2/chat/completions"]
    STT["Saaras v4 /speech-to-text"]
    TTS["Bulbul v4-flash /text-to-speech"]
    Mayura["Mayura /translate"]
    DocAI["Document AI /doc-ai/v1/job/parse"]
    Translit["/transliterate"]
  end
  UI --> Samples
  UI --> Badge
  UI --> Entry
  Entry --> API
  API --> Copybook
  API --> Prism
  API --> Studio
  API --> Agent
  API --> Cowork
  API --> Chat
  API --> STT
  API --> TTS
  API --> Mayura
  API --> DocAI
  API --> Translit
```

`api/index.py` defines `class handler(GatewayHandler, BaseHTTPRequestHandler)` so a git-connected Vercel deploy detects the Python function without extra patching. `/api` and `/api/(.*)` rewrite to that entrypoint. Live Sarvam calls run only on the server. The browser never receives `SARVAM_API_KEY`. When the key is absent, the same routes replay deterministic local implementations.

## Eleven Sarvam capabilities

| Product | What CI Readback uses | App endpoint | Code path | Sarvam endpoint |
| --- | --- | --- | --- | --- |
| Sarvam 105B | Follow-up coaching, structured triage and Cowork planning | `POST /api/ask`, `POST /api/voice-agent/turn`, `POST /api/prism/diagnose`, `POST /api/cowork` | `server.py` `ask()`, `voice_agent_turn()`, `prism_diagnose()`, `cowork_incident()` | `POST /v2/chat/completions` · `sarvam-105b` / `sarvam-105b-conversations` |
| Token Factory | 10-language evaluation and token budgets | `GET /api/eval-summary` | `evals/run_eval.py`, `triage.py` `estimate_tokens()` | Offline harness; optional `--live` |
| Sarvam Prism | Multi-artifact remediation plan | `POST /api/prism/diagnose` | `triage.py` `prism_plan()`, `server.py` `prism_diagnose()` | Local rules plus optional 105B localization |
| Saaras | Speech to text | `POST /api/transcribe` | `server.py` `transcribe()` | `POST /speech-to-text` · `saaras:v4` |
| Bulbul | Spoken briefings and readback | `POST /api/speak`, `POST /api/listen` | `server.py` `synthesize()`, `speak_text()` | `POST /text-to-speech` · `bulbul:v4-flash` |
| Dictate | Incident-note dictation | `POST /api/dictate` | `server.py` `dictate()` | Saaras v4 plus `POST /speech-to-text-translate` |
| Mayura / Sarvam Translate | Briefing translation and Cowork localization of both `handoff_summary` and `escalation_notes` | `POST /api/translate`, `POST /api/cowork` | `server.py` `translate_text()`, `localize_cowork_text()` | `POST /translate` · `mayura:v1` or `sarvam-translate:v1` |
| Document AI | PDF build-report parse jobs | `POST /api/analyze-document` | `server.py` `parse_pdf()`, `analyze_document()` | `POST /doc-ai/v1/job/parse`, status and results |
| Voice Agents | Hands-free continuous CI triage | `POST /api/voice-agent/turn` | `server.py` `voice_agent_turn()` | Saaras v4 → 105B Conversations → Bulbul v4-flash |
| Content Studio | Multilingual incident brief and postmortem | `POST /api/content-studio/brief` | `triage.py` `content_brief()`, `server.py` `studio_brief()` | Local brief plus optional Bulbul WAV |
| Cowork | Collaborative CI-incident workspace, checklist and team handoff | `POST /api/cowork` | `triage.py` `cowork_workspace()`, `server.py` `cowork_incident()` | Sarvam 105B `POST /v2/chat/completions` plus Mayura `POST /translate` |

Supporting routes used by the same 11-product loop: `POST /api/diagnose`, `POST /api/transliterate` (`indic.py` segment conversion around identifiers), `POST /api/translate-document`, `POST /api/detect-language`, `GET /api/status`, `GET /api/copybook`.

`GET /api/status` lists all 11 products in `products` and reports `product_count: 11`.

Each product has two verified paths:

- Live: `SARVAM_API_KEY` is configured, `/api/status` reports `keyed: true`, and the handler calls the official Sarvam endpoint.
- Replay: no key, or a live call fails. The same function returns the reviewed copybook, local transliteration, Prism JSON, Content Studio Markdown, voice-agent briefing, or Cowork workspace.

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

Technical identifiers such as `httpx`, `pytest`, `TS2305`, `ENOSPC`, `package.json` and `tests/test_app.py` stay in Latin script in every briefing. Live transliteration converts prose segment by segment so Sarvam never receives placeholder tokens.

## Offline 10-language evaluation

Verified with `python evals/run_eval.py --offline`:

| Language | Checks | Score | Identifiers | Prism | Studio | Voice agent |
| --- | --- | --- | --- | --- | --- | --- |
| en | 26 | 26/26 | pass | pass | pass | pass |
| hi | 25 | 25/25 | pass | pass | pass | pass |
| mr | 25 | 25/25 | pass | pass | pass | pass |
| bn | 25 | 25/25 | pass | pass | pass | pass |
| ta | 25 | 25/25 | pass | pass | pass | pass |
| te | 25 | 25/25 | pass | pass | pass | pass |
| gu | 25 | 25/25 | pass | pass | pass | pass |
| kn | 25 | 25/25 | pass | pass | pass | pass |
| ml | 25 | 25/25 | pass | pass | pass | pass |
| pa | 25 | 25/25 | pass | pass | pass | pass |

251/251 checks passed in offline mode. Optional live mode: `SARVAM_API_KEY=... python evals/run_eval.py --live`.

## Judge verification on the live site

1. Open [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/).
2. Confirm the header badge reads **Live Sarvam** or **Offline replay**.
3. Confirm the trust bar reads **11 Sarvam Products Live · 10 Indian Languages · 251/251 Evals Passing**.
4. Click a product in the 11-node pipeline (`Saaras`, `Dictate`, `Document AI`, `Sarvam 105B`, `Token Factory`, `Sarvam Prism`, `Mayura`, `Bulbul`, `Voice Agents`, `Content Studio`, `Cowork`) and read the role, model and endpoint.
5. Pick a demo language pill, then press **Run 2:07 AM Live Demo**. The pipeline lights up, the failing log and unified diff appear, and Bulbul plays the readback when audio is available.
6. Click a one-click sample such as **Python**. Line 7 stays highlighted and `httpx` remains Latin in every language.
7. Switch among all 10 language buttons.
8. Call `GET /api/status` and confirm `products` lists all 11 names, including `Cowork`, and that `product_count` is 11.
9. Call `GET /api/eval-summary`, `POST /api/diagnose` with `{"log":"...","lang":"hi-IN"}`, and `POST /api/transliterate` with `pytest` and `tests/test_app.py`.
10. Open the **Cowork** panel, keep the Python sample selected, set owner `on-call`, severity `high` and collaborators `Asha, Ravi`, then press **Open Cowork workspace**. Confirm the checklist, localized handoff, Markdown brief and JSON brief. The same payload can be posted to `POST /api/cowork`.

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

The Vercel site serves `public/` at `/` through `vercel.json` rewrites and sends `/api/*` to `api/index.py`. `https://actions-nurse-voice.vercel.app/` loads the app without a `/public/index.html` redirect. If `SARVAM_API_KEY` is configured on Vercel, `/api/status` reports `keyed: true` and the UI uses live server-side Sarvam calls. Each visitor IP may make 30 live Sarvam requests per 10 minutes. If the key is absent, the static UI stays keyless:

- pastes or samples a CI log
- runs the same deterministic rules in the browser
- switches among all 10 briefings
- plays the recorded Sarvam replay for the Python sample in English, Hindi and Marathi
- builds a copyable incident note
- transliterates locally while preserving Latin identifiers
- runs a voice-agent turn, Content Studio Markdown brief, Prism JSON plan and Cowork workspace from the reviewed copybook

Keyless mode does not call Sarvam. Live buttons that spend credits stay disabled until `/api/status` reports a configured key, or the local Docker server is running. If a live Sarvam call fails, transliteration, document translation and voice-agent turns fall back to those local implementations so identifiers such as `httpx` stay visible.

## Try a live conversation

1. Save your Sarvam API key as plain text in `~/.config/actions-nurse-voice/key` with mode 600. This enables speech recognition, chat, translation, transliteration, language identification, dictate, Document AI, Document Translation, voice-agent turns and optional Bulbul exports. Keep credentials outside this repository.
2. Select a briefing language. Under **Ask about this failure**, pick a starter question or record up to 15 seconds. Use localhost or 127.0.0.1 and allow microphone access if prompted.
3. Play back the recording locally. Discard it or press **Transcribe with Sarvam**. Correct any recognition errors, then press **Ask**. Avoid pasting any log content or secrets into a question.
4. Use **Auto-detect language** on a typed or dictated question, or **Translate briefing** to render the current explanation in another supported language.
5. Use **Dictate incident note** to turn a short recording into a GitHub-ready summary beside the matched evidence line.
6. Upload a `.txt`, `.log` or `.json` report for local parsing. Upload a `.pdf` only if you intend to send that file to Sarvam Document AI.
7. Use **Transliterate identifiers** to convert a briefing or question between Indic scripts and Romanized Latin.
8. Use **Document translation** for a `.txt`, `.log` or `.md` note. Without a key the file stays on this device.
9. Use **Hands-free CI triage** for a voice-agent turn. **Cancel turn** stops playback and drops the session.
10. Use **Content Studio** to generate a Markdown postmortem and optional WAV, then **Sarvam Prism** to render the structured remediation plan.
11. Use **Cowork** to open a collaborative incident workspace with an assigned checklist, localized handoff and shareable Markdown/JSON brief.
12. For **Listen to answer** and the original briefing, configure speech output below.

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

## Privacy and security

The local Python service reads up to 12,000 characters and selects the first matching line. The app never automatically forwards log text, filenames or matched identifiers. Sarvam receives only the following on the indicated actions.

| Action | Data sent | Stays local |
| --- | --- | --- |
| Paste or sample a log | nothing | full log and matched line |
| Upload `.txt` / `.log` / `.json` | nothing | report text |
| Upload `.pdf` with a local key | PDF bytes to Document AI `/doc-ai/v1/job/parse` | diagnosis after text returns |
| Upload `.pdf` with no key | nothing | PDF remains on device; fallback message shown |
| Translate `.txt` / `.md` / `.log` with a key | document bytes to `/translate/document/jobs` | diagnosis and identifiers restored locally |
| Translate a document with no key | nothing | local transliteration fallback |
| Transliterate | prose segments via `/transliterate`; Latin identifiers stay on the server and are stitched back | raw log |
| Play briefing | Prewritten explanation and speech settings | raw log |
| Transcribe | Reviewed recording and language via Saaras v4 | log text |
| Detect language | Question text via text-lid | log text |
| Translate | Briefing, check or reply via Mayura, with technical tokens restored locally | raw log |
| Dictate | Incident recording via Saaras v4 and speech-to-text-translate | raw log except the already matched evidence line copied into the local note |
| Ask | Question, generic diagnosis, language and at most the last exchange via Sarvam 105B Conversations | raw log |
| Voice-agent turn | Question or reviewed audio, generic diagnosis and session history | raw log |
| Content Studio | Diagnosis kind, language, evidence line and persona; optional spoken summary to Bulbul | full log |
| Prism | Log and optional report stay on the local server; optional 105B localization sends the briefing only | raw identifiers in the JSON plan |
| Cowork | English triage context, redacted evidence line, owner, severity and collaborator names via Sarvam 105B; when the language is not English, Mayura makes two Translate calls for `handoff_summary` and `escalation_notes` | full log; API key |
| Listen | Selected AI answer and speech settings | raw log |
| Static demo | nothing | everything |
| Token Factory eval | nothing in `--offline` mode | all fixtures |
| Vercel `/api/*` | only the fields required by the chosen action, using the server-side `SARVAM_API_KEY` | API key, raw unused log text |

Calls use your API key and may consume credits. Audio and chat are not written to disk by the running app. Clear chat resets the browser view. The local server keeps up to 32 exchanges in memory. References expire after ten minutes and expired entries are evicted on the next successful question or process restart. Restart to clear memory immediately. Keep this local service off the public network. Document upload and download URLs are accepted only when they stay on `https://api.sarvam.ai/`.

## Scope and verification

The pre-existing MIT-licensed [Actions Nurse](https://github.com/mangeshraut712/actions-nurse) 0.1.2, originally developed for an earlier hackathon, supplied four matching rules (see ACTIONS-NURSE-LICENSE). The voice interface, localized scripts and service are new. Samples are synthetic. Matches are hints, not proof of root cause. Unknown failures get a local request for more evidence in the selected language. Chat is disabled until a rule matches. No repository access or automated remediation is involved.

```sh
python -m unittest discover -s tests -v
python evals/run_eval.py --offline
node --check public/app.js
```

The unit tests make no live speech requests. They cover all 10 languages, Mayura translation, text-lid, dictate, document analysis, Document Translation jobs, transliteration identifier restoration, voice-agent sessions, Content Studio, Prism, Cowork workspaces, the offline eval harness, Vercel handler dispatch for every `/api/*` route, per-IP rate limits, backward-compatible `settings.json`, Latin-script identifier preservation and static-mode fallback.

With Docker, the same tests can run as `docker compose exec -T voice python -m unittest discover -s tests -v`.

For manual verification play the Python sample in English, Hindi and Marathi, pause, seek and switch speed. Check a blank log and a log containing only an exit code. On the static demo, confirm the status line reads `Static demo · no API key` and that language switching still updates the briefing. Open [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/) and confirm the app loads at `/`.

With Playwright, Chrome and Playwright WebKit installed and the Docker app running, run `node checks/browser.cjs` from this directory. The check plays the recorded examples, then uses mock chat replies to verify mobile layout, text rendering and conversation isolation without spending credits.
