import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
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
assert(app.includes('seedPagerAnalysis'), 'failed pager analysis must seed the local pager diagnosis');
assert(app.includes('analysisEpoch'), 'pager fallback must track log-analysis generations separately from language resets');
assert(app.includes('let demoLang = \'en\', demoAbort = null, demoRun = 0'), 'pager demo must keep a run token');
assert(app.includes('function pagerDemoSuperseded'), 'superseded demo runs must have a staleness check');
assert(app.includes('function pagerAnalysisCurrent'), 'pager fallback must check the analysis generation before rendering');
assert(!app.includes('version !== pagerVersion'), 'language switches must not look like a newer log analysis');
assert(app.includes('Demo stopped because another log analysis started.'), 'a stopped demo must clear the in-progress status');
assert(app.includes('const pagerEpoch = await analyze(PAGER_LOG)'), 'pager epoch must be the generation started by the pager analysis');
assert(!app.includes('await analyze(PAGER_LOG);\n    const pagerEpoch = analysisEpoch'), 'pager epoch must not be snapshotted after analyze returns');
{
  const editStart = app.indexOf("$('edit').onclick");
  const editEnd = app.indexOf("$('run').onclick");
  assert(editStart >= 0 && editEnd > editStart, 'could not extract paste-log handler');
  assert(app.slice(editStart, editEnd).includes('analysisEpoch++'), 'opening paste log must supersede the pager demo');
}
{
  const analyzeStart = app.indexOf('async function analyze(log)');
  const analyzeEnd = app.indexOf('function sample()');
  assert(analyzeStart >= 0 && analyzeEnd > analyzeStart, 'could not extract analyze');
  const analyzeSource = app.slice(analyzeStart, analyzeEnd);
  assert(analyzeSource.includes('const epoch = ++analysisEpoch'), 'analyze must capture its generation before awaiting');
  assert(analyzeSource.includes('return epoch'), 'analyze must return the generation it started');
}

{
  const seedStart = app.indexOf('function seedPagerAnalysis');
  const seedEnd = app.indexOf('function prepareDemoCowork');
  assert(seedStart >= 0 && seedEnd > seedStart, 'could not extract seedPagerAnalysis');
  const seedSource = app.slice(seedStart, seedEnd);
  assert(seedSource.indexOf('pagerAnalysisCurrent') < seedSource.indexOf('renderLog'),
    'seedPagerAnalysis must check the run token before renderLog');
  assert(seedSource.indexOf('pagerAnalysisCurrent') < seedSource.lastIndexOf('pagerAnalysisCurrent'),
    'seedPagerAnalysis must recheck staleness immediately before renderLog');

  let renders = 0;
  let aborts = 0;
  const context = {
    demoRun: 1,
    analysisEpoch: 4,
    result: null,
    currentLog: 'Run npm run build\nsrc/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".',
    PAGER_LOG: 'pager',
    diagnoseLocal: () => ({kind: 'python', line: 8}),
    copy: {scripts: {python: {en: 'brief'}}},
    renderLog: () => { renders += 1; aborts += 1; },
  };
  vm.createContext(context);
  vm.runInContext(
    'function pagerDemoCurrent(run){return run===demoRun}' +
    'function pagerAnalysisCurrent(run, expectedEpoch){return pagerDemoCurrent(run)&&analysisEpoch===expectedEpoch}' +
    seedSource,
    context
  );
  assert(context.seedPagerAnalysis(1, 3) === false, 'stale pager fallback must refuse a superseded analysis generation');
  assert(renders === 0 && aborts === 0, 'stale pager fallback must not render or abort the newer controller');
  context.analysisEpoch = 3;
  context.result = null;
  context.currentLog = 'Run npm run build\nsrc/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".';
  assert(context.seedPagerAnalysis(1, 3) === true, 'failed pager analysis must seed even if the previous sample log is still displayed');
  assert(renders === 1, 'current pager fallback should render the pager log once');
  renders = 0;
  context.analysisEpoch = 3;
  context.result = {kind: 'typescript'};
  context.currentLog = 'typescript log';
  assert(context.seedPagerAnalysis(1, 3) === false, 'pager fallback must not replace a newer rendered analysis');
  assert(renders === 0, 'pager fallback must not abort a newer rendered analysis');
  renders = 0;
  context.demoRun = 2;
  context.analysisEpoch = 3;
  context.result = null;
  assert(context.seedPagerAnalysis(1, 3) === false, 'an older demo run token must not seed');
  assert(renders === 0, 'an older demo run must not touch the DOM');
  context.demoRun = 1;
  context.analysisEpoch = 4;
  assert(context.seedPagerAnalysis(1, 3) === false, 'an in-flight upload generation must block the pager fallback');
  assert(renders === 0, 'pager fallback must not abort an in-flight upload');
  renders = 0;
  context.analysisEpoch = 4;
  context.result = null;
  context.currentLog = 'pager';
  assert(context.seedPagerAnalysis(1, 3) === false, 'opening paste log must block the pager fallback');
  assert(renders === 0, 'paste mode must not be overwritten by the pager fallback');
}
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
