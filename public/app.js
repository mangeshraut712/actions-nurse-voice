'use strict';
const $ = id => document.getElementById(id);
const samples = {
  python: ['Run python -m pytest','collecting tests…','ERROR collecting tests/test_app.py','Traceback (most recent call last):','  File "tests/test_app.py", line 2','    import httpx',"ModuleNotFoundError: No module named 'httpx'",'Process completed with exit code 2.'],
  typescript: ['Run npm run build','> tsc --noEmit','src/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".','Process completed with exit code 2.'],
  npm: ['Run npm ci','npm error code EUSAGE','npm error Missing: lodash@4.17.21 from lock file','Process completed with exit code 1.'],
  disk: ['Run npm run build','Writing output…','Error: ENOSPC: no space left on device, write','Process completed with exit code 1.'],
  unknown: ['Run ./build.sh','Process completed with exit code 1.']
};
const audio = $('audio'), play = $('play'), seek = $('seek');
let lang = 'en', result, version = 0, controller, rate = 1;
const message = text => $('message').textContent = text;
const bars = Array.from({length:72}, (_, i) => {
  const bar = document.createElementNS('http://www.w3.org/2000/svg','rect');
  const h = 4 + 40 * Math.abs(Math.sin(i*.21)*Math.cos(i*1.75));
  for (const [key,value] of Object.entries({x:i*5,y:24-h/2,height:h,width:3,rx:1.5}))
    bar.setAttribute(key,value);
  $('bars').append(bar);
  return bar;
});
const stamp = s => Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0');
function update() {
  const duration = Number.isFinite(audio.duration) ? audio.duration : 0;
  seek.disabled = !duration;
  seek.max = duration || 1;
  seek.value = audio.currentTime;
  $('clock').textContent = stamp(audio.currentTime)+(duration?' / '+stamp(duration):'');
  bars.forEach((bar,i)=>bar.setAttribute('fill',duration && i/bars.length<audio.currentTime/duration?'#c1fa8e':'#75a697'));
}
function icon() {
  play.textContent = audio.paused?'▶':'Ⅱ';
  play.setAttribute('aria-label',audio.paused?'Play briefing':'Pause briefing');
}
function reset() {
  version++;
  controller?.abort();
  controller = new AbortController();
  audio.pause();
  if (audio.src) URL.revokeObjectURL(audio.src);
  audio.removeAttribute('src');
  audio.load();
  update();
  icon();
  play.disabled = !result;
  $('script').lang = lang;
  $('script').textContent = result?.scripts[lang] || '';
  message(result?'Press play to generate voice':'Waiting for log');
}
async function post(route, body) {
  const res = await fetch(route,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body),signal:controller.signal});
  if (!res.ok) throw Error((await res.json()).error);
  return res;
}
function revealMatch() {
  $('log').scrollTop = Math.max(0,($('log').querySelector('.hit')?.offsetTop || 0) - 60);
}
window.addEventListener('resize',revealMatch);
async function analyze(log) {
  result = null;
  reset();
  const id = version;
  $('match').textContent = 'Analyzing…';
  try {
    const data = await (await post('/diagnose',{log})).json();
    if (id !== version) return;
    result = data;
    $('log').replaceChildren(...log.split(/\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]/).map((line,i)=>{
      const row = document.createElement('div');
      row.dataset.line = i+1;
      row.textContent = line.replace(/\x1b\[[0-9;]*m/g,'');
      if (i+1===result.line) row.className = 'hit';
      return row;
    }));
    $('custom').hidden = true;
    $('log').hidden = false;
    revealMatch();
    $('match').textContent = result.line?'First match · Line '+result.line:'No recognized error · Include the first failure';
    reset();
  } catch {
    if (version===id) $('match').textContent = 'Could not analyze. Check the local server and log size.';
  }
}
function sample() {
  $('sample').hidden = false;
  document.querySelector('label[for=sample]').hidden = false;
  $('edit').textContent = 'Paste log';
  $('raw').value = '';
  analyze(samples[$('sample').value].join('\n'));
}
$('sample').onchange = sample;
$('edit').onclick = ()=>{
  if ($('sample').hidden) return sample();
  result = null;
  reset();
  $('sample').hidden = $('log').hidden = document.querySelector('label[for=sample]').hidden = true;
  $('log').replaceChildren();
  $('edit').textContent = 'Samples';
  $('custom').hidden = false;
  $('match').textContent = '';
  $('raw').focus();
};
$('run').onclick = ()=>{
  if (!$('raw').value.trim()) return $('match').textContent = 'Paste a nonempty log first.';
  analyze($('raw').value);
};
for (const button of $('languages').children) button.onclick = ()=>{
  if (button.lang===lang) return;
  lang = button.lang;
  for (const item of $('languages').children) item.setAttribute('aria-pressed',item===button);
  if (result) reset();
};
const errors = {setup:'Save your local key and settings, then retry.',auth:'Check your local key.',access:'Check voice access.',balance:'Check remaining credits.',limit:'Rate limited. Retry later.',request:'Check private voice settings.'};
play.onclick = async ()=>{
  if (!audio.paused) return audio.pause();
  const id = version;
  try {
    if (!audio.src) {
      play.disabled = true;
      message('Generating speech…');
      const blob = await (await post('/speak',{kind:result.kind,lang})).blob();
      if (version!==id) return;
      audio.src = URL.createObjectURL(blob);
    }
    audio.playbackRate = rate;
    await audio.play();
  } catch (e) {
    if (version===id) message(errors[e.message] || (audio.src?'Press play again to start audio.':'Voice unavailable. Retry or read below.'));
  } finally {
    if (version===id) play.disabled = false;
  }
};
audio.onplaying = ()=>{icon();message('Playing');};
audio.onpause = ()=>{icon();if (audio.src) message('Paused');};
audio.onended = ()=>{icon();message('Replay briefing');};
audio.ontimeupdate = audio.onloadedmetadata = update;
seek.oninput = ()=>audio.currentTime = Number(seek.value);
$('speed').onclick = ()=>{
  rate = ({1:1.25,1.25:1.5,1.5:.75,.75:1})[rate];
  audio.playbackRate = rate;
  $('speed').textContent = rate+'×';
};
fetch('/status').then(r=>r.json()).then(({configured})=>{
  $('status').textContent = configured?'Voice configured':'Voice setup needed';
  $('status').classList.toggle('active',configured);
}).catch(()=>$('status').textContent='Server offline');
sample();
