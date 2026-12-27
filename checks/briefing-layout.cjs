// Run with a keyless server. Test the page as seen immediately after Run.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const base = 'http://127.0.0.1:' + (process.env.PORT || '8787');

async function check(browser, width) {
  const height = width === 320 ? 568 : 800;
  const page = await browser.newPage({viewport:{width, height}, reducedMotion:'reduce'});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const status = await (await page.request.get(base + '/api/status')).json();
  assert.equal(status.keyed, false, 'Use a keyless server');
  const scripts = (await (await page.request.get(base + '/copybook.json')).json()).scripts.python;
  await page.goto(base);
  await page.waitForFunction(() => document.querySelector('#script').textContent.includes('httpx'));
  const studioAudio = await page.locator('#studioCloneAudio').boundingBox();
  assert(studioAudio && studioAudio.width > 0 && studioAudio.x >= 0 &&
    studioAudio.x + studioAudio.width <= width, 'Content Studio audio outside ' + width + 'px viewport');
  const languages = await page.locator('[data-demo-lang]').evaluateAll(nodes => nodes.map(node => node.dataset.demoLang));
  assert.equal(new Set(languages).size, 10);
  for (const lang of languages) {
    await page.click('[data-demo-lang="' + lang + '"]');
    await page.focus('#runPagerDemo');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => !document.querySelector('#runPagerDemo').disabled);
    const state = await page.evaluate(() => {
      const title = document.querySelector('#pagerDemoTitle').getBoundingClientRect();
      const script = document.querySelector('#pagerReadback');
      return {
        top:title.top, bottom:script.getBoundingClientRect().bottom,
        overflow:document.documentElement.scrollWidth - innerWidth,
        focus:document.activeElement.id, lang:script.lang, text:script.innerText
      };
    });
    assert.equal(state.overflow, 0, width + 'px ' + lang);
    assert.equal(state.focus, 'pagerDemo');
    assert.equal(state.lang, lang);
    assert.equal(state.text, scripts[lang]);
    assert(state.top >= 0 && state.bottom <= height, JSON.stringify({width, lang, bottom:state.bottom}));
  }
  assert.deepEqual(errors, []);
  await page.close();
  console.log(width + '×' + height, 'all ten reviewed scripts visible, focus and width passed');
}

(async () => {
  const browser = await chromium.launch({channel:'chrome'});
  try {
    for (const width of [320, 375, 390, 768, 1366]) await check(browser, width);
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
