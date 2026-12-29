// Run against a local keyless server. Provider responses below are fixtures.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
// A short silent PCM fixture exercises audio decoding without provider access.
const silence = Buffer.alloc(44 + 8000);
silence.write('RIFF');
silence.writeUInt32LE(silence.length - 8, 4);
silence.write('WAVEfmt ', 8);
silence.writeUInt32LE(16, 16);
silence.writeUInt16LE(1, 20);
silence.writeUInt16LE(1, 22);
silence.writeUInt32LE(8000, 24);
silence.writeUInt32LE(16000, 28);
silence.writeUInt16LE(2, 32);
silence.writeUInt16LE(16, 34);
silence.write('data', 36);
silence.writeUInt32LE(silence.length - 44, 40);

const base = 'http://127.0.0.1:' + (process.env.PORT || '8787');

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width, height:850}, bypassCSP:true});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const status = await (await page.request.get(base+'/api/status')).json();
  assert.equal(status.keyed, false, 'Use a keyless server');
  const scripts = (await (await page.request.get(base+'/copybook.json')).json()).scripts.python;
  let translation = 'देखें कि नौकरी किस फ़ोल्डर में चलती है। पहले httpx जाँचें।';
  let speech;
  let speechId = 'bulbul:v4-flash';
  const headers = calls => ({'X-Readback-Calls': JSON.stringify(calls)});
  const prismCalls = usage => ({'v2/systemone':{'sarvam-prism':{count:1,ms:15,provider:'fixture-key',...usage}}});
  const chatCalls = usage => ({'v2/chat/completions':{'sarvam-105b-conversations':{count:1,ms:23,...usage}}});
  await page.route('**/api/status', r => r.fulfill({json:{...status, keyed:true, configured:true, speech_model:'bulbul:v4-flash'}}));
  await page.route('**/api/translate', r => r.fulfill({json:translation === null ? null : {translated_text:translation}}));
  await page.route('**/api/prism/diagnose', r => r.fulfill({
    headers:headers(prismCalls({prompt_tokens:153, completion_tokens:0, total_tokens:153})),json:{
    mode:'local', root_cause_category:'missing-python-module', confidence:1,
    routing:{mode:'live', choice:'dependencies', confidence:0.9, latency_ms:15}
  }}));
  await page.route('**/api/ask', r => r.fulfill({status:503, json:{error:'unavailable'}}));
  await page.route('**/api/speak', r => {
    speech = r.request().postDataJSON();
    const calls = speech.lang === 'en' ? {} : {'text-to-speech':{[speechId]:{count:1,ms:120}}};
    return r.fulfill({headers:headers(calls),contentType:'audio/wav', body:silence});
  });
  await page.goto(base);
  await page.waitForFunction(() => document.querySelector('#modeBadge').innerText.includes('configured'));
  assert.match(await page.innerText('#trustBar'), /Live calls labeled per step/);
  const pill = id => page.innerText('[data-product="'+id+'"] [data-pill]');
  await page.waitForFunction(() => document.querySelector('#script').textContent.includes('httpx'));
  let diagnoses = 0;
  page.on('request', req => {
    if (new URL(req.url()).pathname === '/api/diagnose') diagnoses++;
  });
  async function receiptFile() {
    const [file] = await Promise.all([
      page.waitForEvent('download', {timeout:5000}),
      page.click('#downloadReceipt', {timeout:3000})
    ]);
    const data = JSON.parse(await require('node:fs/promises').readFile(await file.path(), 'utf8'));
    assert.deepEqual(Object.keys(data).sort(), ['confirmedResponses','language','runStatus','schema','steps','timestamp']);
    assert.equal(await page.getAttribute('#receiptStatus', 'data-status'), data.runStatus);
    assert.equal(data.schema, 'ci-readback/1');
    assert.equal(new Date(data.timestamp).toISOString(), data.timestamp);
    for (const step of data.steps) {
      assert.deepEqual(Object.keys(step).sort(), [
        'completion_tokens','endpoint','label','latency_ms','method','model','prompt_tokens','provider',
        'providerMs','requestMs','responses','route','service','state','total_tokens'
      ]);
      if (step.label !== null) {
        assert.equal(step.route, null);
        assert.equal(step.requestMs, null);
      } else {
        assert.match(step.route, /^\/api\//);
      }
      if (step.state !== 'Live') {
        for (const key of ['service','model','method','endpoint','responses','providerMs','provider','latency_ms','prompt_tokens','completion_tokens','total_tokens']) {
          assert.equal(step[key], null);
        }
      }
    }
    assert.doesNotMatch(JSON.stringify(data), /httpx|pandas|ModuleNotFoundError|unavailable|नौकरी|SARVAM_API_KEY|fixture-key/);
    return data;
  }
  const run = async lang => {
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    const waiting = page.waitForRequest(req => req.url().endsWith('/api/analyze-document'));
    await page.route('**/api/analyze-document', async route => {
      await gate;
      await route.continue();
    }, {times:1});
    await page.click('[data-demo-lang="'+lang+'"]');
    await page.click('#runPagerDemo');
    await waiting;
    try {
      assert.equal(diagnoses, 0);
      assert.equal(await page.innerText('#pagerReadback'), scripts[lang]);
      assert.equal(await page.innerText('#pagerDemoBadge'), 'running');
      assert.equal(await page.innerText('#receiptCount'), '0 confirmed live responses');
      assert.match(await page.textContent('#receiptRows'), /Browser rules/);
      assert.match(await page.innerText('#diagnoseTelemetry'), /OFFLINE/);
      assert.match(await page.innerText('#log .hit'), /ModuleNotFoundError.*httpx/);
    } finally { release(); }
    await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
    assert.equal(diagnoses, 0);
    await page.waitForFunction(() => document.querySelector('#demoAudio').currentTime > 0);
    assert.match(await page.innerText('#readbackSource'), speechId === 'custom-tts' ? /Custom TTS · live/ : /Bulbul/);
    await page.click('#receiptDetails summary');
    const receipt = await page.innerText('#receiptRows');
    assert.match(receipt, /sarvam-prism · POST \/v2\/systemone/);
    assert.match(receipt, /15 ms/);
    assert.match(receipt, /Token Factory/);
    assert.match(receipt, /153 tokens/);
    const snapshot = await receiptFile();
    assert.equal(snapshot.language, lang);
    assert.equal(snapshot.runStatus, 'completed');
    assert.equal(snapshot.confirmedResponses, lang === 'en' ? 1 : 2);
    const prismRows = snapshot.steps.filter(x => x.model === 'sarvam-prism');
    assert.deepEqual(prismRows, [{state:'Live', label:null, requestMs:null, route:'/api/prism/diagnose', service:'Token Factory',
      model:'sarvam-prism', method:'POST', endpoint:'/v2/systemone', responses:1, providerMs:15, provider:'Sarvam Token Factory',
      latency_ms:15, prompt_tokens:153, completion_tokens:0, total_tokens:153}]);
    assert(!snapshot.steps.some(x => x.state === 'Pending'));
    assert.match(receipt, /Failed/);
    assert.doesNotMatch(receipt, /Pending|Stopped/);
    assert.doesNotMatch(receipt, /httpx|ModuleNotFoundError|unavailable/);
    assert.match(await page.innerText('#receiptPrivacy'), /redaction check/);
    assert.equal(await page.innerText('#receiptCount'), lang === 'en' ?
      '1 confirmed live response' : '2 confirmed live responses');
    if (lang === 'en') {
      assert.match(receipt, /Cached/);
      assert.doesNotMatch(receipt, /bulbul:v4-flash|api\/translate/);
    } else {
      assert(receipt.includes(speechId));
      assert.match(receipt, /Unverified/);
    }
    assert.deepEqual(speech, {kind:'python', lang});
    assert.equal(await page.innerText('#pagerReadback'), scripts[lang]);
    assert.equal(await pill('saaras'), 'skipped');
    assert.equal(await pill('dictate'), 'skipped');
    assert.match(await pill('prism'), /^live/);
    assert.match(await pill('sarvam-105b'), /^fallback/);
    assert.match(await pill('token-factory'), /^live/);
    assert.equal(await page.isDisabled('[data-demo-lang="hi"]'), false);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  };
  // One route per Token Factory model. The shared service adds no extra count.
  await page.route('**/api/ask', r => r.fulfill({
    headers:headers(chatCalls({prompt_tokens:40, completion_tokens:12, total_tokens:52})),
    json:{answer:'Check httpx',mode:'live'}
  }), {times:1});
  await page.click('[data-demo-lang="en"]');
  await page.click('#runPagerDemo');
  await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
  await page.click('#receiptDetails summary');
  const pair = await receiptFile();
  assert.equal(pair.confirmedResponses, 2);
  assert.deepEqual(pair.steps.filter(step => step.service === 'Token Factory')
    .map(step => [step.model, step.endpoint, step.responses, step.providerMs, step.provider, step.total_tokens]), [
    ['sarvam-prism', '/v2/systemone', 1, 15, 'Sarvam Token Factory', 153],
    ['sarvam-105b-conversations', '/v2/chat/completions', 1, 23, 'Sarvam Token Factory', 52]
  ]);
  assert.match(await page.innerText('#receiptRows'), /52 tokens/);
  assert.equal(await page.locator('#judgeCheck').count(), 1);
  assert.match(await page.innerText('#judgeCheck summary'), /60-Second Judge Check/);
  assert.equal(await page.innerText('#receiptCount'), '2 confirmed live responses');
  await run('hi');
  assert(await page.isVisible('#jobTermNotice'));
  assert.match(await page.innerText('#jobTermNotice'), /नौकरी.*जॉब/);
  await page.click('#translationComparison summary');
  assert.equal(await page.innerText('#pagerTranslation'), translation);
  translation = 'पहले httpx जाँचें।';
  await run('hi');
  assert(await page.isHidden('#jobTermNotice'));
  await run('en');
  assert(await page.isHidden('#jobTermNotice'));
  assert.equal(await pill('mayura'), 'skipped');
  assert(await page.isHidden('#translationComparison'));
  assert(await page.isHidden('#jobTermNotice'));
  assert.equal(await page.textContent('#pagerTranslation'), '');
  translation = 'नाम नहीं मिला।';
  await run('hi');
  assert.match(await pill('mayura'), /^fallback/);
  assert(await page.isHidden('#translationComparison'));
  assert(await page.isHidden('#jobTermNotice'));
  speechId = 'custom-tts';
  translation = null;
  await run('hi');
  assert.match(await pill('mayura'), /^fallback/);
  assert(await page.isHidden('#translationComparison'));
  assert(await page.isHidden('#jobTermNotice'));
  // A direct chat turn and inventory lookup do not establish hosted sessions.
  await page.route('**/api/voice-agent/turn', r => r.fulfill({
    headers:headers(chatCalls({})), json:{mode:'live', answer:'Check the dependency'}
  }), {times:1});
  await page.route('**/api/cowork', r => r.fulfill({
    headers:headers({'v2/agents':{'managed-agents':{count:1,ms:5}}}),
    json:{mode:"offline", managed_agents_connected:true, managed_agents_count:0}
  }), {times:1});
  // A list lookup does not synthesize a voice.
  await page.route('**/api/voices', r => r.fulfill({
    headers:headers({voices:{'content-studio':{count:1,ms:11}}}),
    json:{mode:'live', voices:[]}
  }), {times:1});
  await page.click('#runPagerDemo');
  await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
  await page.click('#receiptDetails summary');
  const evidence = (await receiptFile()).steps;
  assert.equal(evidence.find(x => x.route === '/api/voice-agent/turn').service, 'Token Factory');
  assert.equal(evidence.find(x => x.endpoint === '/v2/agents').service, 'Managed Agents inventory');
  assert.match(await pill('voice-agents'), /^105B loop/);
  const voicePill = page.locator('[data-product="voice-agents"] [data-pill]');
  assert(await voicePill.evaluate(el => el.classList.contains('live') && !el.classList.contains('offline')));
  assert(await page.locator('[data-product="cowork"] [data-pill].offline').count());
  const lookup = evidence.find(step => step.endpoint === '/voices');
  assert.equal(lookup.method, 'GET');
  assert.equal(lookup.provider, 'Sarvam Content Studio');
  await page.route('**/api/cowork', r => r.fulfill({
    headers:headers(chatCalls({})), json:{mode:'live', handoff:'Check httpx', lang:'en'}
  }), {times:1});
  await page.click('#runPagerDemo');
  await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
  assert.match(await pill('cowork'), /^handoff/);
  const coworkPill = page.locator('[data-product="cowork"] [data-pill]');
  assert(await coworkPill.evaluate(el => el.classList.contains('live') && !el.classList.contains('offline')));
  // Keep play() unsettled after pause to verify that stopping is synchronous.
  await page.evaluate(() => {
    const player = document.querySelector('#demoAudio');
    player.play = () => new Promise((resolve, reject) => {
      player.pause = () => {
        delete player.pause;
        delete player.play;
        window.finishPlayback = () => reject(new DOMException('Interrupted', 'AbortError'));
      };
    });
  });
  await page.click('#runPagerDemo');
  await page.waitForFunction(() => Object.hasOwn(document.querySelector('#demoAudio'), 'pause'));
  await page.click('#receiptDetails summary');
  const playing = await receiptFile();
  assert.equal(playing.runStatus, 'running');
  assert(!playing.steps.some(step => step.state === 'Pending'));
  await page.click('#edit');
  assert(await page.isDisabled('#runPagerDemo'));
  assert.equal((await receiptFile()).runStatus, 'stopped');
  await page.evaluate(() => {
    window.finishPlayback();
    delete window.finishPlayback;
  });
  await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
  assert.equal((await receiptFile()).runStatus, 'stopped');
  assert.match(await page.innerText('#pagerDemoNotice'), /stopped because the log changed/);
  assert(await page.isDisabled('#demoPlay'));
  await page.click('#edit');
  await page.waitForFunction(() => document.querySelector('#script').textContent.includes('httpx'));
  // A new log must stop the demo even while its first request is pending.
  let finishLate;
  const lateFinished = new Promise(resolve => { finishLate = resolve; });
  let releasePending;
  const pending = new Promise(resolve => { releasePending = resolve; });
  await page.route('**/api/analyze-document', async route => {
    await pending;
    try { await route.abort(); } finally { finishLate(); }
  }, {times:1});
  const started = page.waitForRequest(req => req.url().endsWith('/api/analyze-document'));
  await page.click('#runPagerDemo');
  await started;
  try {
    await page.click('#receiptDetails summary');
    const waitingReceipt = await receiptFile();
    assert.equal(waitingReceipt.runStatus, 'running');
    assert.equal(waitingReceipt.confirmedResponses, 0);
    assert.equal(waitingReceipt.steps.at(-1).state, 'Pending');
    assert.match(await page.innerText('#receiptRows'), /Pending\s+\/api\/analyze-document/);
    assert.equal(await page.innerText('#receiptCount'), '0 confirmed live responses');
    await page.click('#edit');
    await page.fill('#raw', "ModuleNotFoundError: No module named 'pandas'");
    await page.click('#run');
    await page.waitForFunction(() => document.querySelector('#log .hit')?.textContent.includes('pandas'));
    await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled, null, {timeout:5000});
    assert.equal(await page.innerText('#pagerDemoBadge'), 'stopped');
    const interrupted = await receiptFile();
    assert.equal(interrupted.runStatus, 'stopped');
    assert.equal(interrupted.confirmedResponses, 0);
    assert.equal(interrupted.steps.at(-1).state, 'Stopped');
    assert(Number.isInteger(interrupted.steps.at(-1).requestMs));
    const stopped = await page.textContent('#receiptRows');
    assert.match(stopped, /Stopped\/api\/analyze-document\d+ ms/);
    assert.doesNotMatch(stopped, /Pending|pandas|httpx/);
    assert.equal(await page.textContent('#receiptCount'), '0 confirmed live responses');
    assert.equal(await page.isDisabled('[data-demo-lang="hi"]'), false);
    assert.doesNotMatch(await page.innerText('#script'), /httpx/);
  } finally { releasePending(); }
  // A delayed failure from the old demo must never restore the pager sample.
  await lateFinished;
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  assert.match(await page.innerText('#log .hit'), /pandas/);
  assert.equal(await page.innerText('#pagerDemoBadge'), 'stopped');
  assert.doesNotMatch(await page.innerText('#script'), /httpx/);
  for (const online of [true, false]) {
    if (!online) {
      await page.route('**/api/status', r => r.fulfill({json:{...status, live:false}}));
    }
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#script').textContent.includes('httpx'));
    await page.click('#edit');
    await page.fill('#raw', "collecting\nModuleNotFoundError: No module named 'pandas'");
    await page.click('#run');
    await page.waitForFunction(() => document.querySelector('#log .hit')?.textContent.includes('pandas'));
    assert.match(await page.innerText('#script'), /highlighted line/);
    assert.doesNotMatch(await page.innerText('#script'), /httpx|pandas/);
    speech = null;
    if (online) {
      const sent = page.waitForRequest(r => r.url().endsWith('/api/speak'));
      await page.click('#play');
      assert.deepEqual((await sent).postDataJSON(), {kind:'python-module', lang:'en'});
    } else {
      assert.equal(await page.evaluate(() => recordedClip()), null);
      assert.equal(speech, null);
    }
    await page.click('#edit');
    await page.waitForFunction(() => document.querySelector('#script').textContent.includes('httpx'));
  }
  assert.deepEqual(errors, []);
  await page.close();
  console.log(width, 'pager script, translation, reset and partial fallback and module evidence passed');
}

(async () => {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    for (const width of [375,1366]) await check(browser, width);
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
