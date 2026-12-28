// Run from the project root. Local static files and simulated responses only.
const { chromium, webkit } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

async function exportsFromApp(browser) {
  const page = await browser.newPage();
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    const file = url.pathname.slice(1) || 'index.html';
    if (url.origin !== 'http://localhost') return route.abort();
    if (['index.html','style.css','app.js','copybook.json','indic.json','status.json'].includes(file))
      return route.fulfill({path:'public/' + file});
    if (file === 'api/ask') return route.fulfill({status:503,json:{}});
    const calls = {
      'api/translate': {translate:{'mayura:v1':{count:3,ms:48}}},
      'api/speak': {},
      'api/voices': {voices:{'content-studio':{count:1,ms:4}}}
    };
    const headers = Object.hasOwn(calls,file) ? {'X-Readback-Calls':JSON.stringify(calls[file])} : {};
    return route.fulfill({json:{},headers});
  });
  await page.goto('http://localhost/');
  async function capture() {
    const download = page.waitForEvent('download',{timeout:5000});
    await page.evaluate(() => document.querySelector('#downloadReceipt').click());
    return JSON.parse(await fs.readFile(await (await download).path(),'utf8'));
  }
  await page.evaluate(() => {
    setDemoLang('en');
    startReceipt(new AbortController().signal).setStatus('completed');
  });
  const offline = await capture();
  await page.evaluate(async () => {
    setDemoLang('hi');
    window.run = startReceipt(new AbortController().signal);
    await run.requestStep('/api/translate',{});
    await run.requestStep('/api/speak',{});
    await run.requestStep('/api/voices',null);
    await run.requestStep('/api/ask',{}).catch(() => {});
    await run.requestStep('/api/cowork',{});
  });
  const partial = await capture();
  await page.evaluate(() => run.setStatus('stopped'));
  const stopped = await capture();
  await page.evaluate(() => run.setStatus('completed'));
  const mixed = await capture();
  // Leave a real request pending while exporting, then stop that run.
  let release;
  const hold = new Promise(resolve => { release = resolve; });
  await page.route('**/api/analyze-document', async route => {
    await hold;
    await route.fulfill({json:{}});
  });
  const started = page.waitForRequest('**/api/analyze-document');
  await page.evaluate(() => {
    window.controllerForTest = new AbortController();
    window.run = startReceipt(controllerForTest.signal);
    window.waiting = run.requestStep('/api/analyze-document',{}).catch(() => {});
  });
  await started;
  const pending = await capture();
  await page.evaluate(async () => {
    run.setStatus('stopped');
    controllerForTest.abort();
    await waiting;
  });
  release();
  const interrupted = await capture();
  await page.close();
  return {offline, partial, stopped, mixed, pending, interrupted};
}

async function check(browser, width, {offline, partial, stopped, mixed, pending, interrupted}) {
  const page = await browser.newPage({offline:true,viewport:{width,height:800}});
  const errors = [];
  page.on('pageerror',err => errors.push(err.message));
  page.on('request',r => { if (!r.url().startsWith('file:')) errors.push('Unexpected request'); });
  await page.goto(pathToFileURL(path.join(__dirname,'receipt.html')).href);
  async function load(data) {
    await page.locator('#file').setInputFiles({name:'receipt.json',mimeType:'application/json',
      buffer:Buffer.from(typeof data === 'string' ? data : JSON.stringify(data))});
    await page.waitForFunction(() => !document.querySelector('#summary').hidden ||
      !!document.querySelector('#error').textContent,null,{timeout:3000});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    return page.locator('#summary').innerText();
  }
  assert.match(await load(offline), /0 recorded live responses[\s\S]*Completed[\s\S]*English/);
  assert.match(await load(pending), /Running · Partial/);
  assert.match(await page.innerText('#rows'), /Pending/);
  assert.match(await load(interrupted), /Stopped · Only/);
  assert.match(await page.innerText('#rows'), /Stopped/);
  assert.match(await load(partial), /Running · Partial/);
  assert.match(await load(stopped), /Stopped · Only/);
  assert.match(await load(mixed), /4 recorded live responses[\s\S]*Completed[\s\S]*Hindi · Exported/);
  const rows = await page.locator('li').allTextContents();
  assert(rows.some(x => x.includes('Briefing translationLive ×3') && x.includes('48 ms')));
  assert(rows.some(x => /^Briefing audioCached\d+ ms request time$/.test(x)));
  assert(rows.some(x => x.includes('Voice inventoryLive ×1')));
  assert(rows.some(x => x.includes('Failed')));
  assert(rows.some(x => x.includes('Unverified')));
  await load({...mixed,confirmedResponses:2});
  assert.match(await page.innerText('#error'), /Count mismatch.*4.*2/);
  const invalid = [
    {...pending,runStatus:'completed'}, '{', JSON.stringify(offline) + ' '.repeat(131073), {...mixed,schema:'other'}, {...mixed,extra:'private-text'},
    {...mixed,steps:[]}, {...mixed,timestamp:'yesterday'}, {...mixed,language:'private-text'},
    ...[{responses:-1},{responses:1.5},{route:'private-text'},{state:'Cached'}]
      .map(change => ({...mixed,steps:mixed.steps.map(s => s.state === 'Live' ? {...s,...change} : s)}))
  ];
  for (const data of invalid) {
    assert.equal(await load(data),'');
    assert.match(await page.innerText('#error'), /Cannot read/);
    assert.equal(await page.locator('li').count(),0);
    assert.doesNotMatch(await page.innerText('body'), /private-text/);
  }
  // An older read must never replace a newer file or reveal arbitrary model text.
  await page.evaluate(() => {
    const read = File.prototype.text;
    File.prototype.text = function () {
      File.prototype.text = read;
      return new Promise(resolve => { window.resumeRead = resolve; });
    };
  });
  await page.locator('#file').setInputFiles({name:'older.json',mimeType:'application/json',buffer:Buffer.from('{}')});
  await page.waitForFunction(() => !!window.resumeRead);
  await load({...mixed,steps:mixed.steps.map(s => s.state === 'Live' ? {...s,model:'private-text'} : s)});
  await page.evaluate(file => resumeRead(file),JSON.stringify(offline));
  assert.match(await page.innerText('#summary'), /4 recorded live responses/);
  assert.doesNotMatch(await page.innerText('body'), /private-text/);
  await page.locator('#clear').press('Enter');
  assert(await page.locator('#summary').isHidden());
  assert.equal(await page.locator('li').count(),0);
  assert(await page.locator('#choose').evaluate(el => el === document.activeElement));
  assert.deepEqual(errors,[]);
  await page.close();
  console.log(width, 'offline, partial, stopped, mixed, bad totals and rejected inputs passed');
}

(async () => {
  const engine = process.env.WEBKIT ? webkit : chromium;
  const browser = await engine.launch({executablePath:process.env.RECEIPT_BROWSER});
  try {
    const receipts = await exportsFromApp(browser);
    for (const width of [320,390,1366]) await check(browser,width,receipts);
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
