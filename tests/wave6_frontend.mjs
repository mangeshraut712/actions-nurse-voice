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

assert(html.includes('id="runStressTest"'), 'stress button missing');
assert(html.includes('Run 3-Probe Stress Test'), 'stress button label missing');
assert(html.includes('Beta-Tester Stress Harness'), 'stress card title missing');
assert(html.includes('id="stressPills"'), 'stress pills missing');
assert(html.includes('id="stressSnippet"'), 'stress snippet missing');
assert(html.includes('id="logDrop"'), 'drop zone missing');
assert(html.includes('id="diagnoseTelemetry"'), 'diagnose telemetry missing');
assert(html.includes('id="coworkTelemetry"'), 'cowork telemetry missing');
assert(html.includes('id="stressTelemetry"'), 'stress telemetry missing');
assert(index.split('<body>')[1] === html.split('<body>')[1], 'index.html body must match public/index.html');
assert(app.includes('function mountWave6'), 'wave6 mount missing');
assert(app.includes("'/api/stress-test'"), 'stress-test route missing');
assert(app.includes("'/api/document-ai'"), 'document-ai drop route missing');
assert(app.includes("'/api/diagnose'"), 'diagnose route missing');
assert(app.includes('function analyzeDroppedFile'), 'drop analyzer missing');
assert(app.includes("name.endsWith('.pdf')"), 'pdf drop branch missing');
assert(app.includes("name.endsWith('.log')") && app.includes("name.endsWith('.txt')"), 'log/txt drop branch missing');
assert(app.includes('function showTelemetry'), 'telemetry helper missing');
assert(app.includes('function cleanLogLine'), 'GitHub Actions cleaner missing');
assert(app.includes("mode: 'LIVE'") || app.includes("'LIVE'"), 'LIVE telemetry label missing');
assert(app.includes('function runStressTest'), 'stress runner missing');
assert(app.includes('analyze(payload.text)'), 'log drops must reuse analyze so stale results cannot overwrite');
assert(app.includes("fetch('/api/stress-test'"), 'stress test must not share the diagnose abort controller');
assert(!app.includes('if (currentLog) analyze(currentLog)'), 'language switch must keep the cached diagnosis');
assert(!app.includes('data.scripts[lang] = data.script'), 'late diagnose responses must not overwrite the current language briefing');
assert(css.includes('.drop-zone.dragover'), 'drop highlight missing');
assert(css.includes('.stress-pills span.pass'), 'pass pill style missing');
assert(css.includes('.telemetry.live'), 'live telemetry style missing');
assert(!app.includes('SARVAM_API_KEY'), 'frontend must not mention the API key name');
assert(app.indexOf('function mountWave5') < app.indexOf('function mountWave6'), 'wave6 helpers must stay after wave5');

console.log('wave6 frontend checks passed');
