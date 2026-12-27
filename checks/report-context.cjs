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
  await p.evaluate(async () => {
    const original = window.fetch;
    try {
      live = true;
      window.fetch = async () => { throw new Error('simulated outage'); };
      await $('runPrism').onclick();
    } finally { window.fetch = original; live = false; }
  });
  assert.equal(await p.inputValue('#prismPlan'), '');
  assert.match(await p.textContent('#prismNotice'), /Could not build/);
  await sample('python');
  await sample('unknown');
  const next = await plan();
  assert.equal(next.kind,'unknown');
  assert.doesNotMatch(JSON.stringify(next),/httpx|pandas|numpy/);
  const state = await p.evaluate(async () => {
    const original = window.fetch;
    let release;
    window.fetch = () => new Promise(resolve => {release = resolve});
    live = true;
    const pending = $('runPrism').onclick();
    $('prismReport').value = 'new observation';
    $('prismReport').dispatchEvent(new Event('input'));
    release(Response.json({kind:'python', evidence_line:'obsolete'}));
    await pending;
    window.fetch = original;
    live = false;
    return [$('prismPlan').value, $('prismNotice').textContent];
  });
  assert.equal(state[0], '');
  assert.match(state[1], /Report changed/);
  assert.deepEqual(errors,[]);
  console.log(width,'report retained across language change, isolated across incidents');
  await p.close();
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL});
  try { for(const width of [320,1366]) await checkReset(browser,width); }
  finally { await browser.close(); }
})();
