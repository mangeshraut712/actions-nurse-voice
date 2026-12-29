const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');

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
  const sample = kind => p.locator('[data-sample="'+kind+'"]').press('Enter');
  const report = p.locator('#prismReport');
  const plan = async () => {
    await p.locator('#runPrism').press('Enter');
    return JSON.parse(await p.inputValue('#prismPlan'));
  };
  await sample('unknown');
  await report.fill("ModuleNotFoundError: No module named 'pandas'");
  assert.equal((await plan()).kind, 'python');
  await p.locator('#languages button[lang="hi"]').press('Enter');
  assert.match((await plan()).evidence_line, /pandas/);
  await report.fill("ModuleNotFoundError: No module named 'numpy'");
  assert.equal(await p.inputValue('#prismPlan'), '');
  assert.match((await plan()).evidence_line, /numpy/);
  await p.selectOption('#prismFactoryModel','glm5.3');
  assert.equal(await p.inputValue('#prismPlan'), '');
  assert.match(await p.textContent('#prismNotice'), /Model changed/);
  await plan();
  await sample('python');
  await sample('unknown');
  const next = await plan();
  assert.equal(next.kind,'unknown');
  assert.doesNotMatch(JSON.stringify(next),/httpx|pandas|numpy/);
  // Exercise the configured path through boot, without contacting a provider.
  await p.route('http://localhost/api/status', route => route.fulfill({json:{live:true,keyed:true}}));
  const scripts = JSON.parse(fs.readFileSync('public/copybook.json')).scripts.python;
  await p.route('http://localhost/api/diagnose', route => route.fulfill({json:{kind:'python',line:1,scripts}}));
  await p.reload();
  await p.waitForFunction(() => document.getElementById('script').textContent.length > 0);
  await p.locator('#modeBadge.live').waitFor({state:'attached'});
  const endpoint = 'http://localhost/api/prism/diagnose';
  let calls = 0;
  let release;
  const hold = new Promise(resolve => {release = resolve});
  await p.route(endpoint, async route => {
    calls++;
    if (calls === 2) return route.abort();
    if (calls === 3) await hold;
    await route.fulfill({json:{kind:'python', evidence_line:'mock response'}});
  });
  const run = p.locator('#runPrism');
  const output = p.locator('#prismPlan');
  await run.press('Enter');
  await p.waitForFunction(() => document.getElementById('prismPlan').value.includes('mock response'));
  await run.press('Enter');
  await p.locator('#prismNotice').filter({hasText:'Could not build'}).waitFor({state:'attached'});
  assert.equal(await output.inputValue(), '');
  const request = p.waitForRequest(endpoint);
  const pending = run.evaluate(button => button.onclick());
  assert.equal((await request).method(), 'POST');
  await report.fill('new observation');
  release();
  await pending;
  assert.equal(calls, 3);
  assert.equal(await output.inputValue(), '');
  assert.match(await p.textContent('#prismNotice'), /Report changed/);
  // The previous diagnosis must not hide an edit made during the request.
  await p.locator('#edit').press('Enter');
  const raw = p.locator('#raw');
  const paste = text => raw.evaluate((el,text)=>{
    const clipboardData = new DataTransfer();
    clipboardData.setData('text/plain', text);
    return el.dispatchEvent(new ClipboardEvent('paste',{clipboardData,cancelable:true}));
  },text);
  await raw.fill('keep');
  await raw.evaluate(el=>el.select());
  assert.equal(await paste('x'.repeat(11999)+'\r\n'),true);
  assert.equal(await paste('x'.repeat(12001)),false);
  assert.equal(await raw.inputValue(),'keep');
  assert.match(await p.innerText('#match'),/12,000/);
  assert.ok(await p.locator('#run').isDisabled());
  await raw.fill('edited');
  assert.ok(await p.locator('#run').isEnabled());
  assert.equal(await paste('x'.repeat(12000)),false);
  const diagnose = 'http://localhost/api/diagnose';
  let resume;
  const paused = new Promise(resolve => {resume=resolve});
  await p.route(diagnose, async route => {
    await paused;
    await route.fulfill({json:{kind:'python',line:1,scripts}});
  },{times:1});
  await raw.fill("ModuleNotFoundError: No module named 'httpx'");
  const started = p.waitForRequest(diagnose);
  await p.locator('#run').press('Enter');
  await started;
  const revised = "ModuleNotFoundError: No module named 'pandas'";
  await raw.fill(revised);
  resume();
  await p.waitForFunction(()=>document.getElementById('match').textContent !== 'Analyzing…');
  assert.ok(await raw.isVisible(), 'late diagnosis hid the edited log');
  assert.equal(await raw.inputValue(),revised);
  assert.ok(await p.locator('#downloadHandoffMd').isDisabled());
  assert.ok(await p.locator('#diagnoseTelemetry').isHidden());
  await p.locator('#run').press('Enter');
  await p.locator('#log .hit').waitFor();
  assert.match(await p.innerText('#log .hit'), /pandas/);
  assert.doesNotMatch(await p.innerText('#script'), /httpx/);
  assert.ok(await p.locator('#downloadHandoffMd').isEnabled());
  // The rules and language scripts are already available in the browser.
  for (const failure of ['network', 'gateway', 'invalid', 'badLine']) {
    await p.route(diagnose, r => failure === 'network' ? r.abort() :
      failure === 'badLine' ? r.fulfill({json:{kind:'python',line:999}}) :
      r.fulfill({status:failure === 'gateway' ? 503 : 200,body:'<html>Unavailable</html>'}), {times:1});
    await sample('disk');
    await p.waitForFunction(()=>document.getElementById('match').textContent !== 'Analyzing…');
    assert.match(await p.innerText('#log .hit'), /ENOSPC|No space left/i);
    assert.match(await p.innerText('#diagnoseTelemetry'), /local-rules.*OFFLINE/);
    assert.match(await p.innerText('#match'), /browser/i);
    assert.ok(await p.locator('#downloadHandoffMd').isEnabled());
  }
  // Hold the HTTP reply beyond the browser's diagnosis deadline.
  let releaseStall;
  const stall = new Promise(resolve => {releaseStall=resolve});
  await p.route(diagnose, async r => {
    await stall;
    await r.fulfill({json:{kind:'python',line:1,scripts}});
  },{times:1});
  const stalled = p.waitForRequest(diagnose);
  await sample('typescript');
  await stalled;
  try {
    await p.waitForFunction(()=>document.getElementById('match').textContent.includes('browser'),null,{timeout:5500});
    assert.match(await p.innerText('#log .hit'), /TS2305/);
    assert.match(await p.innerText('#diagnoseTelemetry'), /OFFLINE/);
    assert.ok(await p.locator('#downloadHandoffMd').isEnabled());
  } finally { releaseStall(); }
  await p.route(diagnose, r => r.fulfill({status:400,json:{error:'invalid log'}}),{times:1});
  await sample('python');
  await p.waitForFunction(()=>document.getElementById('match').textContent.startsWith('Could not analyze'));
  assert.ok(await p.locator('#downloadHandoffMd').isDisabled());
  assert.ok(await p.locator('#log .hit').count() === 0);
  assert.deepEqual(errors,[]);
  console.log(width,'report isolation, late edits, offline fallback and input rejection passed');
  await p.close();
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL});
  try { for(const width of [320,1366]) await checkReset(browser,width); }
  finally { await browser.close(); }
})();
