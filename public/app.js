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
  clearChat();
  briefingPending = false;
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
  else clearChat();
};
const errors = {setup:'Save your local key and settings, then retry.',auth:'Check your local key.',access:'Check voice access.',balance:'Check remaining credits.',limit:'Rate limited. Retry later.',request:'Check private voice settings.'};
play.onclick = async ()=>{
  if (!audio.paused) return audio.pause();
  const id = version;
  try {
    if (!audio.src) {
      briefingPending = true;
      controls(busy);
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
    if (version===id) {briefingPending=false;controls(busy);}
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
const prompts = {
  en:['English','What should I check first?','How do I verify the fix?','What if that looks right?'],
  mr:['मराठी','आधी काय तपासू?','दुरुस्ती कशी पडताळू?','ते योग्य असेल तर पुढे काय?'],
  hi:['हिन्दी','पहले क्या जाँचूँ?','सुधार की पुष्टि कैसे करूँ?','अगर सब सही है तो आगे क्या करूँ?']
};
const question = $('question'), preview = $('previewAudio');
let briefingPending=false;
let chat, previous, recorder, timeout, clip, busy, answerAudio;
const note = text => $('notice').textContent = text;
function discard() {
  preview.pause();
  if (preview.src) URL.revokeObjectURL(preview.src);
  preview.removeAttribute('src');
  preview.load();
  clip = null;
  $('review').hidden = true;
}
function controls(working=false) {
  busy = working;
  const canAsk = result && result.line !== null;
  const recording = recorder?.state==='recording';
  $('record').textContent = recording?'■ Stop':'● Record';
  $('record').setAttribute('aria-pressed',String(recording));
  $('record').disabled = !canAsk || working || briefingPending || !!clip || !navigator.mediaDevices?.getUserMedia || !window.MediaRecorder;
  $('ask').disabled = !canAsk || working || recording || !!clip || !question.value.trim();
  question.disabled = !canAsk || working || recording;
  for (const el of document.querySelectorAll('#review button,#prompts button,.listen'))
    el.disabled = working || recording || !!clip && !$('review').contains(el);
  play.disabled = !result || briefingPending || recording || working || !!clip;
}
function clearChat() {
  chat?.abort();
  chat = new AbortController();
  clearTimeout(timeout);
  if (recorder?.state==='recording') recorder.stop();
  recorder?.stream.getTracks().forEach(t=>t.stop());
  recorder = null;
  previous = null;
  question.value = '';
  question.lang = lang;
  question.placeholder = prompts[lang][1];
  discard();
  answerAudio?.pause();
  answerAudio = null;
  for(const el of $('conversation').querySelectorAll('audio')) URL.revokeObjectURL(el.src);
  $('conversation').replaceChildren();
  $('context').textContent = result ? prompts[lang][0]+' · '+(result.line?'First match on line '+result.line:'No match · include the first error to enable chat'):'Analyze a log to start';
  $('prompts').replaceChildren();
  if (result?.line) for(const text of prompts[lang].slice(1)){
    const button = document.createElement('button');
    button.lang = lang;
    button.textContent = text;
    button.onclick = ()=>{question.value=text;controls();question.focus();};
    $('prompts').append(button);
  }
  note('');
  controls();
}
$('clear').onclick = clearChat;
question.oninput = ()=>controls(busy);
const tips = {expired:'This conversation expired. Clear chat to start again.',
  transcript:'Try a shorter, clearer recording or type your question.',
  answer:'The answer was incomplete. Try a shorter question.'};
async function task(label, fn) {
  const signal = chat.signal;
  controls(true);
  note(label);
  try{
    await fn(signal);
  }catch(e){
    if (!signal.aborted) note(tips[e.message] || errors[e.message] || 'Request failed. Retry or use the local transcript.');
  }finally{
    if (!signal.aborted) controls();
  }
}
async function send(path,body,signal) {
  const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal});
  if (!res.ok) throw Error((await res.json()).error);
  return res;
}
function pauseAll(){
  audio.pause();
  answerAudio?.pause();
  preview.pause();
}
audio.addEventListener('play',()=>{answerAudio?.pause();preview.pause();});
preview.onplay=()=>{audio.pause();answerAudio?.pause();};
function appendReply(q,data) {
  const card=document.createElement('article');
  card.lang=lang;
  const title=document.createElement('div'), reply=document.createElement('p'), listen=document.createElement('button');
  title.textContent=q;
  reply.textContent=data.answer;
  listen.className='listen';
  listen.textContent='▶ Listen to answer';
  listen.lang='en';
  listen.onclick=()=>task('Generating speech…',async signal=>{
    pauseAll();
    const blob=await (await send('/listen',{turn:data.turn},signal)).blob();
    if(signal.aborted)return;
    const player=document.createElement('audio');
    player.controls=true;
    player.src=URL.createObjectURL(blob);
    player.onplay=()=>{audio.pause();preview.pause();if(answerAudio!==player)answerAudio?.pause();answerAudio=player;};
    listen.replaceWith(player);
    note('');
    try{await player.play();}catch{if(!signal.aborted)note('Press play on the answer.');}
  });
  card.append(title,reply,listen);
  $('conversation').append(card);
  card.scrollIntoView({block:'nearest'});
}
$('ask').onclick=()=>task('Asking Sarvam…',async signal=>{
  const q=question.value.trim();
  const data=await (await send('/ask',{kind:result.kind,lang,question:q,previous},signal)).json();
  if(signal.aborted)return;
  previous=data.turn;
  appendReply(q,data);
  question.value='';
  note('AI suggestion · Verify against your build. Changing language or logs clears chat.');
});
$('record').onclick=async()=>{
  if(recorder?.state==='recording'){recorder.stop();return;}
  const signal=chat.signal;
  pauseAll();
  controls(true);
  note('Waiting for microphone permission…');
  let stream;
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:true});
    if(signal.aborted){stream.getTracks().forEach(t=>t.stop());return;}
    const chunks=[];
    const rec=recorder=new MediaRecorder(stream,{audioBitsPerSecond:64000});
    rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
    rec.onstop=()=>{
      stream.getTracks().forEach(t=>t.stop());
      if(signal.aborted)return;
      clearTimeout(timeout);
      const blob=new Blob(chunks,{type:rec.mimeType});
      if(!blob.size || blob.size>2000000){
        note('Try a shorter recording.');
      }else{
        clip=blob;
        preview.src=URL.createObjectURL(blob);
        $('review').hidden=false;
        note('Review locally. Transcription will replace the question field.');
      }
      controls();
    };
    rec.start();
    controls();
    note('Recording locally · stops after 15 seconds');
    timeout=setTimeout(()=>{if(rec.state==='recording')rec.stop();},15000);
  }catch{
    stream?.getTracks().forEach(t=>t.stop());
    if(!signal.aborted){controls();note('Microphone unavailable. Type a question instead.');}
  }
};
$('discard').onclick=()=>{discard();controls();note('Recording discarded.');};
$('upload').onclick=()=>task('Transcribing…',async signal=>{
  preview.pause();
  const encoded=await new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(',')[1]);
    reader.onerror=()=>reject(new Error('transcript'));
    reader.readAsDataURL(clip);
  });
  const data=await (await send('/transcribe',{lang,audio:encoded},signal)).json();
  if(signal.aborted)return;
  question.value=data.text;
  discard();
  note('Check the transcript, edit it if needed, then press Ask.');
});
window.addEventListener('pagehide',clearChat);
sample();
