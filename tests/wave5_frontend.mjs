import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
const css = fs.readFileSync(path.join(root, 'public/style.css'), 'utf8');

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const products = ['saaras','dictate','document-ai','sarvam-105b','token-factory','prism','mayura','bulbul','voice-agents','content-studio','cowork'];
for (const id of products) {
  assert(html.includes('data-product="'+id+'"'), 'missing pipeline node '+id);
  assert(app.includes(id), 'app.js missing product '+id);
}

assert(html.includes('id="heroTitle"'), 'hero title missing');
assert(html.includes('2:07 AM pager incident'), 'pager incident copy missing');
assert(app.includes('function runPagerDemo'), 'demo runner missing');
assert(app.includes('function mountWave5'), 'wave5 mount missing');
assert(app.includes("'/api/analyze-document'"), 'demo should call Document AI text parse');
assert(app.includes("'/api/prism/diagnose'"), 'demo should call Prism');
assert(app.includes("'/api/voice-agent/turn'"), 'demo should call Voice Agents');
assert(app.includes("'/api/content-studio/brief'"), 'demo should call Content Studio');
assert(app.includes("'/api/eval-summary'"), 'demo should call Token Factory eval summary');
assert(app.includes('highlightLog'), 'syntax highlight helper missing');
assert(app.includes('highlightDiff'), 'diff highlight helper missing');
assert(app.includes('startWaveform'), 'waveform helper missing');
assert(app.includes('keyedLive'), 'live badge state missing');
assert(app.includes('evaled.value.score'), 'demo must read eval score, not the boolean passed flag');
assert(!app.includes("classList.add('lit', 'active')"), 'pipeline pulse must not leave every node selected');
assert(app.includes('ensureDemoAudio'), 'demo must resume AudioContext before playback');
assert(app.includes('await demoCtx.resume()') || app.includes('await demoCtx.resume'), 'AudioContext resume must be awaited');
assert(app.includes("demoCtx.state !== 'running'"), 'AudioContext must resume from interrupted as well as suspended');
assert(app.includes('seedPagerAnalysis'), 'pager must start with the local diagnosis');
assert(app.includes("analysisSignal.addEventListener('abort', stopDemo"), 'a new analysis must stop the old pager run');
assert(app.includes("$('log').hidden = false"), 'pager demo must keep the rendered log visible');
assert(app.includes('const playing = player.play()'), 'manual demo play must start inside the click gesture');
assert(app.includes("$('demoAudio')?.pause()"), 'pauseAll must stop demo readback');
assert(app.includes('prepareDemoCowork'), 'demo Cowork fallback must use high severity');
assert(app.includes('showPagerSample'), 'demo must sync the Python sample controls');
assert(app.includes('applyStudioBrief'), 'demo must refresh studio download state');
assert(app.includes("pulseProduct('document-ai', null, 'fallback')"), 'failed Document AI must not look successful');
assert(css.includes('prefers-reduced-motion'), 'reduced motion support missing');
assert(css.includes('@media(max-width:650px)'), 'mobile breakpoint missing');
assert(!app.includes('SARVAM_API_KEY'), 'frontend must not mention the API key name');
assert(app.indexOf('const TECH =') < app.indexOf('function localPrism'), 'static fallback extraction markers moved');
assert(app.indexOf('function localPrism') < app.indexOf('function mountWave5'), 'wave5 helpers must stay after static fallback helpers');

const nodeCount = [...html.matchAll(/class="pipeline-node"/g)].length;
assert(nodeCount === 11, 'expected 11 pipeline nodes, got '+nodeCount);
const langCount = [...html.matchAll(/data-demo-lang="/g)].length;
assert(langCount === 10, 'expected 10 demo language pills, got '+langCount);

console.log('wave5 frontend checks passed');
