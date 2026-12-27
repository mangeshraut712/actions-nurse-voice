const {chromium, webkit} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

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

async function checkReset(browser, width) {
  const p = await browser.newPage({viewport:{width,height:800}, reducedMotion:'reduce'});
  const errors = [];
  p.on('pageerror', e => errors.push(e.message));
  await p.route('**/*', route => {
    const url = new URL(route.request().url());
    const name = url.pathname.slice(1) || 'index.html';
    if (url.origin === 'http://localhost' && /^[a-zA-Z0-9._-]+$/.test(name) && fs.existsSync('public/'+name)) {
      return route.fulfill({path:'public/'+name});
    }
    return route.abort();
  });
  await p.goto('http://localhost/');
  p.setDefaultTimeout(8000);
  await p.waitForFunction(()=>document.getElementById("script").textContent.length>0);
  const state = await p.evaluate(async () => {
    const requests = [];
    const audio = $('agentAudio');
    let plays = 0;
    audio.play = async () => {plays++};
    const original = window.fetch;
    const response = () => Response.json({
      mode:'live', answer:'first answer', audio:'AAAA', session:'fixture'
    });
    window.fetch = async path => {requests.push(path); return response()};
    live = true;
    $('agentQuestion').value = 'old incident question';
    await $('agentTurn').onclick();
    const first = audio.src;
    const ready = !$('agentListen').disabled && first.startsWith('data:audio/wav;base64,');
    await $('agentListen').onclick();
    const same = first === audio.src;
    delete audio.play;
    audio.muted = true;
    let release;
    window.fetch = () => new Promise(resolve => {release = resolve});
    const pending = $('agentTurn').onclick();
    live = false;
    await analyze("ModuleNotFoundError: No module named 'numpy'");
    release(response());
    await pending;
    window.fetch = original;
    return {requests, plays, same, ready, empty: !audio.src && !$('agentHistory').textContent &&
      $('agentListen').disabled && $('agentQuestion').value !== 'old incident question' && !agentSession};
  });
  assert.deepEqual(state, {requests:['/api/voice-agent/turn'], plays:2, same:true, ready:true, empty:true});
  const races = await p.evaluate(async b64 => {
    const original = window.fetch;
    const audio = $('agentAudio');
    live = true;
    try {
      let finish;
      window.fetch = () => new Promise(resolve => {finish = resolve});
      const analysis = analyze("ModuleNotFoundError: No module named 'pandas'");
      $('agentQuestion').value = 'What should I install?';
      finish(Response.json({kind:'python', line:1, scripts:copy.scripts.python}));
      await analysis;
      const question = $('agentQuestion').value;
      window.fetch = async () => Response.json({mode:'live', answer:'fixture', audio:b64});
      let rejectFirst;
      audio.play = () => new Promise((_, reject) => {rejectFirst = reject});
      const first = $('agentTurn').onclick();
      for (let i = 0; !rejectFirst && i < 200; i++) await new Promise(resolve => setTimeout(resolve, 5));
      audio.play = async () => {};
      await $('agentTurn').onclick();
      rejectFirst(new Error('superseded'));
      await first;
      return {question, notice:$('agentNotice').textContent};
    } finally {
      window.fetch = original;
      delete audio.play;
      clearAgentTurn();
      live = false;
    }
  }, silence.toString('base64'));
  assert.equal(races.question, 'What should I install?');
  assert.match(races.notice, /Spoken readback ready/);
  const states = await p.evaluate(async () => {
    const original = window.fetch;
    const snapshots = {};
    const capture = () => ({
      cards: $('agentHistory').childElementCount, disabled: $('agentListen').disabled,
      audio: !!$('agentAudio').src, session: !!agentSession
    });
    const turn = () => $('agentTurn').onclick();
    live = true;
    try {
      window.fetch = async () => Response.json({answer:'text', mode:'live', session:'one', audio:null});
      await turn();
      snapshots.text = capture();
      setLang('hi');
      snapshots.language = capture();
      window.fetch = async () => { throw Error('offline'); };
      await turn();
      snapshots.failure = capture();
      let release;
      window.fetch = () => new Promise(resolve => {release=resolve});
      const pending = turn();
      await $('agentCancel').onclick();
      release(Response.json({answer:'late response', session:'old', audio:'AAAA'}));
      await pending;
      snapshots.cancelled = capture();
      window.fetch = async () => Response.json({answer:'valid text', mode:'live', session:'two', audio:'!!!'});
      await turn();
      snapshots.invalidAudio = capture();
      setLang('en');
      window.fetch = async () => Response.json({answer:'valid text', mode:'live', session:'three', audio:'AAAA'});
      const failed = new Promise(resolve => $('agentAudio').addEventListener('error',() => setTimeout(resolve, 0),{once:true}));
      await turn();
      await Promise.race([failed, new Promise(resolve => setTimeout(resolve, 2000))]);
      snapshots.unplayable = capture();
      snapshots.answer = $('agentHistory').textContent;
      snapshots.notice = $('agentNotice').textContent;
      return snapshots;
    } finally {
      window.fetch = original;
      live = false;
    }
  });
  const cleared = {cards:0, disabled:true, audio:false, session:false};
  assert.deepEqual(states.language, cleared);
  assert.deepEqual(states.cancelled, cleared);
  assert.deepEqual(states.failure, {...cleared, cards:1});
  assert.deepEqual(states.text, {...cleared, cards:1, session:true});
  assert.deepEqual(states.invalidAudio, states.text);
  assert.deepEqual(states.unplayable, states.text);
  assert.match(states.answer, /valid text/);
  assert.match(states.notice, /Audio unavailable/);
  await p.evaluate(b64=>{
    live=true;
    $('agentAudio').muted=true;
    window.turns=0;
    window.fetch=async path=>{
      window.turns++;
      return Response.json({mode:'live',answer:'fixture',audio:b64,session:'fixture'});
    };
  },silence.toString('base64'));
  await p.click('#agentTurn');
  await p.waitForFunction(()=>document.querySelector('#agentAudio').ended);
  await p.click('#agentListen');
  await p.waitForFunction(()=>document.querySelector('#agentAudio').currentTime>.05 && !document.querySelector('#agentAudio').ended);
  assert.equal(await p.evaluate(()=>window.turns),1);
  await p.click('#agentCancel');
  assert(await p.evaluate(()=>!document.querySelector('#agentAudio').src && document.querySelector('#agentListen').disabled));
  assert.deepEqual(errors, []);
  console.log(width, 'one simulated turn, two plays, no stale session');
  await p.close();
}

(async () => {
  for (const engine of [chromium, webkit]) {
    const options = engine === chromium ? {channel:process.env.CHROME_CHANNEL} :
      {executablePath:process.env.WEBKIT_PATH};
    const browser = await engine.launch(options);
    try {
      for (const width of [320, 1366]) await checkReset(browser, width);
      console.log(engine.name(), 'WAV playback and cancellation passed');
    } finally { await browser.close(); }
  }
})();
