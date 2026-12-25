import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
const index = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(root, 'public/style.css'), 'utf8');

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

assert(html.includes('Beta-Tester Field Report'), 'field report title missing');
assert(html.includes('id="telemetryMatrix"'), 'telemetry matrix missing');
assert(html.includes('sarvam-105b-conversations'), '105b telemetry row missing');
assert(html.includes('mayura:v1'), 'mayura telemetry row missing');
assert(html.includes('bulbul:v3'), 'bulbul telemetry row missing');
assert(html.includes('saaras:v4'), 'saaras telemetry row missing');
assert(html.includes('sarvam-m'), 'sarvam-m telemetry row missing');
assert(html.includes('टी.के.एन.'), 'placeholder finding missing');
assert(html.includes('httpx'), 'identifier finding missing');
assert(html.includes('Copy Handoff Markdown'), 'copy handoff button missing');
assert(html.includes('Download .md'), 'download md button missing');
assert(html.includes('id="copyHandoffMarkdown"'), 'diagnosis copy button missing');
assert(html.includes('id="downloadHandoffMd"'), 'diagnosis download button missing');
assert(html.includes('id="handoffNotice"'), 'diagnosis handoff notice missing');
assert(css.includes('.stress-pills[hidden]'), 'hidden stress pills must stay invisible');
assert(index.split('<body>')[1] === html.split('<body>')[1], 'index.html body must match public/index.html');
assert(app.includes('function mountWave7'), 'wave7 mount missing');
assert(app.includes('function recordModelCall'), 'session telemetry recorder missing');
assert(app.includes('function renderFieldReport'), 'field report renderer missing');
assert(app.includes('function diagnosisHandoffMarkdown'), 'handoff markdown builder missing');
assert(app.includes('function redactHandoff'), 'handoff redaction missing');
assert(app.includes('password'), 'handoff redaction must cover password assignments');
assert(app.includes('SECRET_VALUE'), 'handoff redaction must cover quoted secret values');
assert(app.includes("''"), 'single-quoted secrets must allow doubled apostrophes');
assert(app.includes('secretJsonKey'), 'JSON export must redact secret object keys');
assert(app.includes('clearCoworkExport'), 'stale cowork export must be cleared');
assert(app.includes('function redactHandoffJson'), 'JSON export must redact without breaking quotes');
assert(app.includes("$('coworkChecklist').replaceChildren()"), 'reset must clear the previous Cowork checklist');
assert(app.includes("recordModelCall('bulbul:v3', null, 'OFFLINE')"), 'failed demo speech must clear stale Bulbul LIVE status');
assert(app.includes("recordModelCall('sarvam-m', null, 'listed')"), 'sarvam-m must not be marked live by the stress harness');
assert(app.includes("recordModelCall('mayura:v1', translated.ms, 'LIVE')"), 'pager demo must record Mayura telemetry');
assert(app.includes("recordModelCall('bulbul:v3', spokenRes.ms, 'LIVE')"), 'pager demo must record Bulbul telemetry');
assert(app.includes("downloadText(coworkFile"), 'markdown download missing');
assert(css.includes('.telemetry-matrix'), 'telemetry matrix style missing');
assert(css.includes('.field-report'), 'field report style missing');
assert(!app.includes('SARVAM_API_KEY'), 'frontend must not mention the API key name');
assert(app.indexOf('function mountWave6') < app.indexOf('function mountWave7'), 'wave7 helpers must stay after wave6');

console.log('wave7 frontend checks passed');
