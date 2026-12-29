# Actions Nurse Voice · CI Readback

A build fails while you’re on call. CI Readback finds the first matching error locally and gives you a briefing in English and 9 Indian languages. The highlighted log line keeps the package name searchable.

## Judges start here (60 seconds)

**Try two failures in one log.** Paste these lines and choose **Analyze log**.

```text
ModuleNotFoundError: No module named 'pandas'
ENOSPC: No space left on device
```

The briefing follows line 1. The browser flags disk space on line 2 in the match banner, incident note and Markdown handoff. Reverse the lines to see the Python import flagged instead. Line order alone cannot establish which failure caused the other. The warning uses only the first later error of a different type.

- Live app: [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/)
- Configuration and 11 supported capabilities (check each run for live calls) — [https://actions-nurse-voice.vercel.app/api/status](https://actions-nurse-voice.vercel.app/api/status)
- In the app, expand **60-Second Judge Check** under the demo controls. The same three steps are listed below.
- Offline interactive replay: [https://actions-nurse-voice.vercel.app/replay.html](https://actions-nurse-voice.vercel.app/replay.html) or [`replay.html`](replay.html)
- [Watch the submitted 1:48 demo with English captions](https://cdn.jsdelivr.net/gh/mangeshraut712/actions-nurse-voice@a799a242f591fe7fe8812effda9592aa119336f2/judge-video/CI-Readback-Judge-Demo.mp4). The walkthrough uses recorded Sarvam speech and saved local results.

**Try the incident on your phone**

1. Choose **हिन्दी** and tap **Run 2:07 AM Live Demo**. The reviewed Hindi script appears while the network requests run.
2. Find `httpx` on line 8. Compare the reviewed wording with the translation when available. In CI, a “job” is a task in a build, so the script uses जॉब to avoid suggesting employment.
3. Open **What ran live**. A pending step shows its route. Editing the log marks the interrupted request as stopped. Check whether the translation and Bulbul audio succeeded. A reviewed script can appear with zero live responses. The typed demo skips the microphone.


**[Watch a 15-second Marathi briefing](briefing-mr.mp4)**. In this earlier recording under the Actions Nurse Voice name, line 7 shows the missing Python module. Watch the language switch and listen for the next checks while the traceback stays visible.

**Demo video:** [Watch the 38-second demo](https://github.com/mangeshraut712/actions-nurse-voice/blob/main/demo.mp4) · [Download the recording](demo.mp4)

**[Download the interactive replay](https://raw.githubusercontent.com/mangeshraut712/actions-nurse-voice/main/replay.html)** and open the saved HTML in your browser. Recorded Sarvam audio is included for English, Hindi and Marathi. The other seven languages show the reviewed briefing text. This replay needs no network or key.

A developer sees an English traceback and wants an explanation in Tamil or Marathi. The module name `httpx` stays in Latin script so they can search for it exactly. Switch languages and the evidence stays put.

This is an AI-assisted build for the Sarvam Year-End Hackathon, Beta Testers track.

## Verify without a key

From the checkout, run `python3 checks/verify_offline.py`. The script ignores configured credentials, rejects Python socket creation and DNS lookups through an audit hook and exercises the same Python handlers the app uses. Follow a synthetic failure from line 2 through the Hindi readback, manual review and Markdown handoff. The check also compares all ten regional codes with their reviewed scripts and runs the offline stress probes. Live model quality and speech require a separate listening test.

For a local HTTP and audio check, install FFmpeg (including ffprobe) and run `python3 checks/offline.py`. It decodes six recorded MP3 clips, checks five synthetic logs over loopback and verifies the keyless speech fallback.

### What happens to a module name during translation?

Try the sentence `Python could not import pandas.` A short name can also be a word in ordinary prose. CI Readback recognizes the Python error phrase and keeps the module name local while Mayura translates the surrounding text. In `The pandas look rich.`, the same words stay in the prose. For unfamiliar sentence structures, quote the module name or check the original log.

Run `python3 -m unittest discover -s tests -p test_translation_imports.py -v` from the repository root. Six examples across nine Indian target languages check the outgoing text and the reassembled result with a simulated translator. This tests identifier handling. A listening test is still needed to assess pronunciation.

## 60-Second Judge Check

[Try the two local agent pilots](AGENT-PILOTS.md) or open **Compare 3 agent draft tests** in the app. The examples are offline excerpts. Hosted text tests are separate from the public run receipt.

Open [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/). Expand **60-Second Judge Check** under the demo controls.

1. Run a sample in English or any of the 9 Indian languages with **Run 2:07 AM Live Demo**.
2. Open **What ran live**. Inspect Token Factory (`gemma4` on `POST /v2/chat/completions`), Prism, the custom 105B voice loop, Content Studio (`GET /voices`), Cowork Managed Agents, Mayura and Bulbul step evidence. Token Factory rows show `prompt_tokens`, `completion_tokens` and `total_tokens` only when Sarvam returns `usage`. Missing usage stays blank rather than estimated.
3. Export the redacted **Download receipt (.json)** or the **Download .md** handoff. The JSON file omits log lines, request bodies, transcripts, audio, API keys and provider output.

### Trace a result back to the code

| Question | What to check | Source |
| --- | --- | --- |
| Who found the failure? | The local parser can find the line even when the receipt shows zero live responses. | [Diagnosis](server.py#L1167) · [Offline checks](checks/verify_offline.py) |
| Who suggested a reviewer? | Compare the Prism response with the routing source. A suggestion leaves the final decision with a human. | [Routing](server.py#L1933) · [Locale tests](tests/test_prism_locales.py) |
| Did a hosted voice agent answer? | The public voice loop calls a conversational model. Only the separate Samvaad pilot tests a hosted audio turn. | [Public loop](server.py#L1466) · [Voice pilot](voice_triage.py) |
| Did Cowork perform a handoff? | An inventory response only establishes that the list request succeeded. The optional pilot sends a synthetic incident to a managed agent. | [Inventory](server.py#L614) · [Handoff pilot](managed_handoff.py) |
| Did the app generate speech? | Look for the speech step separately. A Content Studio voice list contains no generated audio. | [Voice list](server.py#L410) · [Receipt tests](tests/test_run_receipt.py) |

**Did Mayura translate the handoff?** An unchanged handoff can mean CI Readback kept identifiers local or Mayura returned the original prose. The Cowork result tracks whether Mayura responded. Run `python3 -m unittest discover -s tests -p 'test_cowork_attribution.py'` to compare [identifier-only input](tests/test_cowork_attribution.py#L29) with [unchanged translated text](tests/test_cowork_attribution.py#L53). These tests simulate provider replies and require no key.

**Evidence limits.** We verified hosted dashboard text replies. The SDK audio transport test used simulated responses. Neither establishes a deployed audio conversation. [Reproduce the agent checks](AGENT-PILOTS.md) or inspect the [fallback tests](tests/test_pilot_results.py).

[Token Factory](https://docs.sarvam.ai/api/token-factory) serves open-weight models on `POST /v2/chat/completions` (`gemma4`, `glm5.3-flash`, `glm5.3`, `deepseekv4.1-flash-1017`). Live Prism verification defaults to `gemma4` and falls back to `reasoning_content` when a reasoning model leaves `content` null. 105B still uses `sarvam-105b-conversations` on the same chat endpoint, and Prism uses `POST /v2/systemone` (`sarvam-prism`). Chat completions report OpenAI-style `usage.prompt_tokens`, `usage.completion_tokens` and `usage.total_tokens`. Prism reports `usage.input_tokens` and `usage.output_tokens`; the receipt maps those to the same three fields and leaves a count `null` when the provider omitted it. Live Token Factory steps also appear on the JSON body as `token_factory` and `token_usage`. The custom voice loop calls `sarvam-105b-conversations`. Content Studio lists saved voices with `GET /voices` and can clone with `POST /voices/clone`. Cowork checks the Managed Agents inventory with `GET https://chat.sarvamclaw.sarvam.ai/v2/agents`.

## 90-Second Judge Walkthrough

Open [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/).

1. Confirm the header badge reads **Sarvam configured**, **Local server** or **Offline replay**, and the trust bar reads **10 languages · 251/251 offline checks · Live calls labeled per step**.
2. Press **Run 2:07 AM Live Demo**. Inspect the per-step results, keep `httpx` in Latin script, and hear Bulbul when audio is available. In Hindi, compare the readback script with the separate Mayura translation when it succeeds.
3. Drop a `.log` or `.txt` file on the build-log pane, or a `.pdf` to exercise Document AI. The diagnosis telemetry pill shows model ID, latency in ms, and `LIVE` or `OFFLINE`.
4. Open **Cowork**, keep the Python sample, switch to Hindi, and press **Open Cowork workspace**. The telemetry pill reports `sarvam-105b-conversations` on the live path, `httpx` stays Latin, and Python failures recommend `pip` / `pytest` commands rather than `package.json`.
5. Open **Beta-Tester Stress Harness** and press **Run 3-Probe Stress Test**. Confirm three pass pills, Hindi output with Latin `httpx`, and `251/251`. Read the **Beta-Tester Field Report** matrix for `sarvam-105b-conversations`, `mayura:v1`, `bulbul:v4-flash`, `saaras:v4` and `sarvam-m`.
6. Press **Copy Handoff Markdown** or **Download .md** to export the redacted incident brief. Call `POST /api/stress-test` with `{"lang":"hi-IN"}` and check the 11 UI labels in `GET /api/status` (`capability_label_count`).

### What ran live

Run moves keyboard focus to the incident. The player and the reviewed script appear above the receipt, log and patch. The pager sample highlights line 8 and displays the reviewed briefing in your selected language before the first demo request returns. Browser rules handle this diagnosis. The translation comparison and speech arrive separately.

Expand **What ran live** under the pager incident. Choose **Download receipt (.json)** to save a snapshot at any point. A reviewer can match the model and endpoint to [Token Factory’s API reference](https://docs.sarvam.ai/api/token-factory). Prism and 105B each use that service. Its label adds no extra response to the count.

Check `runStatus` before sharing the file. A `running` snapshot is partial even between requests, such as during audio playback. A `stopped` run ended early. A `completed` run reached the end and may include failed, offline or cached steps. Look for `Live` rows to see confirmed responses. The `method` field distinguishes a voice list lookup (`GET /voices`) from synthesis. Older files without a run status have unknown completion.

The `ci-readback/1` file contains the browser’s UTC export time (`timestamp`), demo language, confirmed response count and step metadata. Each step has the same fields, including `provider`, `latency_ms`, `prompt_tokens`, `completion_tokens` and `total_tokens`. A `null` value means unavailable or inapplicable. For example, a pending request has no elapsed time yet, a local step has no provider model, and a Token Factory response without `usage` has no token counts. It omits log lines, request bodies, transcripts, audio, API keys and provider output. Pending steps can change after download. Export again to see the result. A receipt is a browser-generated record and has no provider signature.

To review a download offline, save [the receipt reader](checks/receipt.html) using GitHub’s **Download raw file** button or open it from your checkout. Select **Open receipt** and choose the JSON. The reader totals Live rows and flags a mismatch. It shows speech separately from voice inventory, marks partial runs and never uploads the file. The count cannot establish file authenticity or answer quality. Run `node checks/receipt.cjs` with Playwright and Chromium installed to test the reader against simulated exports.

Each run starts at zero. For a typed Hindi sample, look for Prism routing, 105B, Mayura and Bulbul. The receipt shows model IDs, provider endpoints, app routes and timings. One workflow can call several models. Each translated segment can add a response. Repeat the run to see whether the speech server reused cached audio.

The server adds an `X-Readback-Calls` header to successful instrumented demo GET and POST responses. It counts decoded provider responses and validated speech clips, including responses the app later rejects in favor of a fallback. Token Factory rows also carry `provider: "Sarvam Token Factory"`, `endpoint`, `model`, `latency_ms` and any returned usage counts. Live milliseconds sum the provider time for each model within a step. Other rows show request time. Missing evidence is marked unverified. Custom speech models appear as `custom-tts` to keep local settings private. The receipt omits log text, prompts and answers. The redaction check applies only to the synthetic sample.

## 3-command quickstart

```sh
git clone https://github.com/mangeshraut712/actions-nurse-voice.git
cd actions-nurse-voice
PORT=8787 python3 server.py
```

Open http://127.0.0.1:8787/. The same routes replay deterministic local implementations when `SARVAM_API_KEY` is absent.

## Architecture

```mermaid
flowchart TB
  subgraph client [Browser · public/index.html · public/app.js]
    UI[10-language CI Readback UI]
    Drop[Drag-and-drop .log .txt .pdf]
    StressUI[Beta-Tester Stress Harness]
    Telemetry[Live telemetry pills]
  end
  subgraph vercel [Vercel · api/index.py · api/gateway.py · server.py]
    Diagnose["POST /api/diagnose · rules.py"]
    Ask["POST /api/ask · sarvam-105b-conversations"]
    Prism["POST /api/prism/diagnose · triage.py prism_plan"]
    Studio["POST /api/content-studio/brief · triage.py content_brief"]
    Agent["POST /api/voice-agent/turn"]
    Cowork["POST /api/cowork · triage.py cowork_workspace"]
    Stress["POST /api/stress-test"]
    DocAIRoute["POST /api/document-ai · POST /api/analyze-document"]
    Translate["POST /api/translate · mayura:v1"]
    Speak["POST /api/speak · bulbul:v3 / bulbul:v4-flash"]
    Transcribe["POST /api/transcribe · saaras:v4"]
    Dictate["POST /api/dictate"]
    Eval["GET /api/eval-summary · evals/run_eval.py"]
  end
  subgraph sarvam [Sarvam APIs and CI Readback workflows]
    P105B["Sarvam 105B · POST /v2/chat/completions · sarvam-105b-conversations"]
    TokenFactory["Token Factory · POST /v2/chat/completions · gemma4"]
    PrismP["Sarvam Prism · POST /v2/systemone"]
    Saaras["Saaras · POST /speech-to-text · saaras:v4"]
    Bulbul["Bulbul · POST /text-to-speech · bulbul:v4-flash"]
    DictateP["Dictate · Saaras v4 plus speech-to-text-translate"]
    Mayura["Mayura / Sarvam Translate · POST /translate · mayura:v1"]
    DocAI["Document AI · POST /doc-ai/v1/job/parse · sarvam-vision-v1"]
    VoiceAgents["Custom voice loop · POST /v2/chat/completions · sarvam-105b-conversations"]
    StudioP["Content Studio · GET /voices · POST /voices/clone"]
    CoworkP["Cowork · GET chat.sarvamclaw.sarvam.ai/v2/agents"]
    SarvamM["sarvam-m · listed in the stress-harness model inventory"]
  end
  UI --> Diagnose
  Drop --> Diagnose
  Drop --> DocAIRoute
  StressUI --> Stress
  Diagnose --> Telemetry
  Cowork --> Telemetry
  Stress --> Telemetry
  Ask --> P105B
  Prism --> PrismP
  Studio --> StudioP
  Agent --> VoiceAgents
  Cowork --> CoworkP
  Translate --> Mayura
  Speak --> Bulbul
  Transcribe --> Saaras
  Dictate --> DictateP
  DocAIRoute --> DocAI
  Eval --> OfflineChecks[Local test fixtures]
  Stress --> Mayura
  Stress --> OfflineChecks
  P105B --> TokenFactory
  PrismP --> TokenFactory
```

## Beta Testers Track Field Notes

These are the edge cases this harness actually hit, and the fixes that stayed in the product:

- **Mayura Devanagari placeholder transliteration (`टी.के.एन.`).** Early live translation stashed identifiers as `TKN0TKN`. Mayura rendered those markers as `टी.के.एन.` in Hindi. CI Readback now splits prose from Latin identifiers and translates segment by segment, so Sarvam never sees placeholder tokens. `indic.placeholder_leaked()` still rejects any leaked `TKN` or `टी.के.एन.` form.
- **Code-mixed Latin identifier preservation.** Tracebacks mix English errors with Indian-language briefings. `httpx`, `tests/test_checkout.py`, `TS2305` and `package.json` stay in Latin script in every language so a developer can search the original log.
- **Local secret redaction before Sarvam calls.** Translate and Cowork sanitize `Authorization: Bearer …`, GitHub tokens and credential URLs on this server before any Mayura or 105B request. The stress harness asserts that `sk_test_sentinel_999`, `ghp_sentinel1234567890` and `https://user:p@ss@db.internal/app` never survive that boundary.
- **Timestamped GitHub Actions logs.** Live Cowork now strips `##[group]` / `##[error]` prefixes and ISO timestamps, then keeps a 45s `TRANSLATE_TOTAL_TIMEOUT` budget with JSON fence stripping and one retry so a 10–15s 105B + Mayura round-trip does not fall back to offline by accident.
- **Indic Cowork stayed live when Mayura rejected a glue word.** Live Hindi and Tamil Cowork fell back to offline because segment-safe translation sent the leftover fragment `for` from `ModuleNotFoundError for httpx` to Mayura. A failed glue-word segment now stays in Latin, each Cowork field falls back independently, and a valid `sarvam-105b-conversations` JSON response is no longer discarded.

`api/index.py` defines `class handler(GatewayHandler, BaseHTTPRequestHandler)` so a git-connected Vercel deploy detects the Python function without extra patching. `/api` and `/api/(.*)` rewrite to that entrypoint. Live Sarvam calls run only on the server. The browser never receives `SARVAM_API_KEY`. When the key is absent, the same routes replay deterministic local implementations.

## Eleven Sarvam capabilities and workflow labels

Prism accepts short and regional codes such as `hi` and `hi-IN` through `POST /api/prism/diagnose`. Both identify the same language.

**What actually runs?** The typed pager demo skips the microphone. Text reports use local parsing. Only PDF uploads use Document AI. English skips translation. The evaluation matrix runs offline. A configured key alone never proves an inference ran.

[Token Factory](https://docs.sarvam.ai/api/token-factory) serves open-weight models such as `gemma4` on `POST /v2/chat/completions`. [Prism](https://docs.sarvam.ai/api/token-factory/models/sarvam-prism) still routes with `POST /v2/systemone`. The Prism panel reports a suggested first reviewer and model confidence separately from the local rule score and optional 105B wording. No issue is assigned automatically. When routing fails, the plan asks for human review.

Dictate remains a CI Readback workflow on Saaras. The voice loop orchestrates model calls directly. [Sarvam Voice Agents](https://docs.sarvam.ai/voice-agents/overview) sessions are separate. Cowork checks the [Managed Agents](https://docs.sarvam.ai/managed-agents/quickstart) inventory. It does not start a conversation or execute a turn.

| Product | What CI Readback uses | App endpoint | Code path | Sarvam endpoint |
| --- | --- | --- | --- | --- |
| Sarvam 105B | Follow-up coaching, structured triage and Cowork planning | `POST /api/ask`, `POST /api/prism/diagnose`, `POST /api/cowork` | `server.py` `ask()`, `prism_diagnose()`, `cowork_incident()` | `POST /v2/chat/completions` · `sarvam-105b-conversations` |
| Token Factory | Open-weight fix verification on the live Prism path | `POST /api/prism/diagnose` | `server.py` `token_factory_complete()`, `prism_diagnose()` | `POST /v2/chat/completions` · `gemma4` (also `glm5.3-flash`, `glm5.3`, `deepseekv4.1-flash-1017`) |
| Sarvam Prism | Multi-artifact remediation plan | `POST /api/prism/diagnose` | `triage.py` `prism_plan()`, `server.py` `prism_diagnose()` | `POST /v2/systemone` for routing, optional 105B localization |
| Saaras | Speech to text | `POST /api/transcribe` | `server.py` `transcribe()` | `POST /speech-to-text` · `saaras:v4` |
| Bulbul | Spoken briefings and readback | `POST /api/speak`, `POST /api/listen` | `server.py` `synthesize()`, `speak_text()` | `POST /text-to-speech` · `bulbul:v4-flash` |
| Dictate | Incident-note dictation | `POST /api/dictate` | `server.py` `dictate()` | Saaras v4 plus `POST /speech-to-text-translate` |
| Mayura / Sarvam Translate | Briefing translation and Cowork localization of both `handoff_summary` and `escalation_notes` | `POST /api/translate`, `POST /api/cowork` | `server.py` `translate_text()`, `localize_cowork_text()` | `POST /translate` · `mayura:v1` or `sarvam-translate:v1` |
| Document AI | PDF build-report parse jobs | `POST /api/analyze-document` | `server.py` `parse_pdf()`, `analyze_document()` | `POST /doc-ai/v1/job/parse`, status and results |
| Voice Agents | Hands-free continuous CI triage | `POST /api/voice-agent/turn` | `server.py` `voice_agent_turn()` | `POST /v2/chat/completions` · `sarvam-105b-conversations`, with Saaras v4 and Bulbul v4-flash when audio is used |
| Content Studio | Saved-voice listing and cloned-voice readback, plus the local Markdown brief | `GET /api/voices`, `POST /api/voice-clone`, `POST /api/content-studio/brief` | `server.py` `list_studio_voices()`, `clone_studio_voice()`, `studio_brief()` | `GET /voices` · `POST /voices/clone` |
| Cowork | Collaborative CI-incident workspace plus a read-only agent inventory check | `POST /api/cowork` | `triage.py` `cowork_workspace()`, `server.py` `cowork_incident()`, `managed_agents_status()` | `GET https://chat.sarvamclaw.sarvam.ai/v2/agents`, plus 105B and Mayura for the handoff |

Supporting routes used by the same pipeline: `POST /api/diagnose`, `POST /api/transliterate` (`indic.py` segment conversion around identifiers), `POST /api/translate-document`, `POST /api/detect-language`, `GET /api/status`, `GET /api/copybook`.

`GET /api/status` reports `capability_label_count: 11` and a `capabilities` list with the exact Sarvam endpoint for each product. The legacy fields `products` and `product_count` describe the same UI labels.

This inventory is a list of UI labels. It does not measure API calls or leaderboard credit. Check each response and the Field Report for evidence. Use the replay link above without a key. For an independent check, run `python3 -m unittest discover -s tests` followed by `python3 evals/run_eval.py --offline`.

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
2. Confirm the header badge reads **Sarvam configured**, **Local server** or **Offline replay**.
3. Confirm the trust bar reads **10 languages · 251/251 offline checks · Live calls labeled per step**.
4. Click a product in the 11-node pipeline (`Saaras`, `Dictate`, `Document AI`, `Sarvam 105B`, `Token Factory`, `Sarvam Prism`, `Mayura`, `Bulbul`, `Voice Agents`, `Content Studio`, `Cowork`) and read the role, model and endpoint.
5. Pick a demo language pill, then press **Run 2:07 AM Live Demo**. The pipeline lights up, the failing log and unified diff appear, and Bulbul plays the readback when audio is available.
6. Click a one-click sample such as **Python**. Line 7 stays highlighted and `httpx` remains Latin in every language.
7. Switch among all 10 language buttons.
8. Call `GET /api/status` and confirm `products` lists all 11 names, including `Cowork`, and that `capability_label_count` matches the list length. For live evidence, use **What ran live** in the pager demo.
9. Call `GET /api/eval-summary`, `POST /api/diagnose` with `{"log":"...","lang":"hi-IN"}`, and `POST /api/transliterate` with `pytest` and `tests/test_app.py`.
10. Open the **Cowork** panel, keep the Python sample selected, set owner `on-call`, severity `high` and collaborators `Asha, Ravi`, then press **Open Cowork workspace**. Confirm the checklist, localized handoff, Markdown brief and JSON brief. The same payload can be posted to `POST /api/cowork`.
11. Drop a `.log` file on the build-log pane and confirm diagnosis telemetry. Press **Run 3-Probe Stress Test** and confirm three pass pills plus Latin `httpx` in the Hindi snippet. The same harness is `POST /api/stress-test`. Confirm the Beta-Tester Field Report matrix and export the redacted handoff with **Copy Handoff Markdown** or **Download .md**.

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
8. Use **Document translation** for a `.txt`, `.log` or `.md` note. Without a key the app skips the Sarvam translation job.
9. Use **Hands-free CI triage** for a voice-agent turn. **Cancel turn** stops playback and drops the session.
10. Use **Content Studio** to generate a Markdown postmortem and optional WAV, then **Sarvam Prism** to render the structured remediation plan.
11. Use **Cowork** to open a collaborative incident workspace with an assigned checklist, localized handoff and shareable Markdown/JSON brief.
12. After diagnosis or Cowork, use **Copy Handoff Markdown** or **Download .md** to export the redacted incident brief.
13. For **Listen to answer** and the original briefing, configure speech output below.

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

Remove secrets before pasting or uploading. Hosted analysis sends the input to the app server. Its rules inspect up to 12,000 characters and select the first matching line. For browser-only analysis use static replay. The table distinguishes the app from the Sarvam services it calls.

Try `ModuleNotFoundError: No module named 'pandas'`. The highlighted line preserves the name. Speech uses a fixed missing-module explanation and verification uses `python -m pip list`. Only an exact match for the demo module selects the recorded `httpx` briefing. This avoids reading arbitrary log strings aloud or guessing a distribution name from an import.

| Action | Sent to Sarvam | Handled by the app |
| --- | --- | --- |
| Paste or sample a log | nothing | full log and matched line |
| Upload `.txt` / `.log` / `.json` | nothing | report text |
| Upload `.pdf` with a local key | PDF bytes to Document AI `/doc-ai/v1/job/parse` | diagnosis after text returns |
| Upload `.pdf` with no key | nothing | fallback message shown |
| Translate `.txt` / `.md` / `.log` with a key | document bytes to `/translate/document/jobs` | diagnosis and identifiers restored locally |
| Translate a document with no key | nothing | local transliteration fallback |
| Transliterate | prose segments via `/transliterate`; Latin identifiers stay on the server and are stitched back | raw log |
| Play briefing | Prewritten explanation and speech settings | raw log |
| Transcribe | Reviewed recording and language via Saaras v4 | log text |
| Detect language | Question text via text-lid | log text |
| Translate | Briefing, check or reply via Mayura, with technical tokens restored locally | raw log |
| Dictate | Incident recording via Saaras v4 and speech-to-text-translate | raw log except the already matched evidence line copied into the local note |
| Ask | Question, generic diagnosis, language and at most the last exchange via Sarvam 105B Conversations | raw log |
| Voice-agent turn | Question or reviewed audio, generic diagnosis and session history via Voice Agents `sarvam-105b-conversations` | raw log |
| Content Studio | Optional Bulbul summary; `GET /voices` lists saved Content Studio voices; `POST /voices/clone` synthesizes with a `voice_id` or reference clip | diagnosis, evidence, persona, and any clip the user chooses to upload |
| Prism | Only predefined failure and report categories go to Prism. Optional 105B localization sends a stock briefing and category. Token Factory `gemma4` verifies the first fix | raw identifiers in the JSON plan |
| Cowork | English triage context, redacted evidence line, owner, severity and collaborator names via Sarvam 105B; when the language is not English, Mayura makes two Translate calls for `handoff_summary` and `escalation_notes`. Live Cowork also lists Managed Agents with `GET /v2/agents` | full log; API key |
| Stress harness | Optional live Mayura translation of a synthetic code-mixed `httpx` failure; secret probe and eval matrix stay local | sentinel secrets; API key |
| Drop `.log` / `.txt` | nothing | raw log parsed by the app |
| Drop `.pdf` with a local key | PDF bytes to Document AI `/doc-ai/v1/job/parse` | diagnosis after text returns |
| Listen | Selected AI answer and speech settings | raw log |
| Static demo | nothing | everything |
| Offline evaluation | nothing in `--offline` mode | all fixtures |
| Vercel `/api/*` | only the fields required by the chosen action, using the server-side `SARVAM_API_KEY` | API key, raw unused log text |

Calls use your API key and may consume credits. Audio and chat are not written to disk by the running app. Clear chat resets the browser view. The local server keeps up to 32 exchanges in memory. References expire after ten minutes and expired entries are evicted on the next successful question or process restart. Restart to clear memory immediately. Keep this local service off the public network. Document upload and download URLs are accepted only when they stay on `https://api.sarvam.ai/`.

## Scope and verification

The pre-existing MIT-licensed [Actions Nurse](https://github.com/mangeshraut712/actions-nurse) 0.1.2, originally developed for an earlier hackathon, supplied four matching rules (see ACTIONS-NURSE-LICENSE). The voice interface, localized scripts and service are new. Samples are synthetic. Matches are hints, not proof of root cause. Unknown failures get a local request for more evidence in the selected language. Chat is disabled until a rule matches. No repository access or automated remediation is involved.

```sh
python3 -m unittest discover -s tests -v
python3 evals/run_eval.py --offline
node --check public/app.js
node tests/wave5_frontend.mjs
node tests/wave6_frontend.mjs
```

For optional browser coverage, run a keyless local server on port 8787. With Playwright and Chrome installed, run `node checks/pager.cjs`. The test uses simulated model responses and silent audio to check script selection, translation resets and fallback labels at phone and desktop widths.

On the same keyless server, run `node checks/briefing-layout.cjs` to start the demo with Enter in each language at five screen sizes. The test checks keyboard focus, script text, horizontal overflow and whether the whole briefing fits on screen.

The unit tests make no live speech requests. They cover all 10 languages, Mayura translation, text-lid, dictate, document analysis, Document Translation jobs, transliteration identifier restoration, voice-agent sessions, Content Studio, Prism, Cowork workspaces, the offline eval harness, Vercel handler dispatch for every `/api/*` route, per-IP rate limits, backward-compatible `settings.json`, Latin-script identifier preservation and static-mode fallback.

With Docker, the same tests can run as `docker compose exec -T voice python -m unittest discover -s tests -v`.

For manual verification play the Python sample in English, Hindi and Marathi, pause, seek and switch speed. Check a blank log and a log containing only an exit code. On the static demo, confirm the status line reads `Static demo · no API key` and that language switching still updates the briefing. Open [https://actions-nurse-voice.vercel.app/](https://actions-nurse-voice.vercel.app/) and confirm the app loads at `/`.

With Playwright, Chrome and Playwright WebKit installed and the Docker app running, run `node checks/browser.cjs` from this directory. The check plays the recorded examples, then uses mock chat replies to verify mobile layout, text rendering and conversation isolation without spending credits.
