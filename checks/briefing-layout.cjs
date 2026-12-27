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
  // The demo focuses #pagerDemo. Verify each stop before the receipt.
  const summary = page.locator('#receiptDetails summary');
  for (const selector of ['#demoPlay:enabled', '#translationComparison summary']) {
    const stop = page.locator(selector);
    if (!await stop.isVisible()) continue;
    await page.keyboard.press('Tab');
    assert(await stop.evaluate(el => el === document.activeElement), selector);
  }
  await page.keyboard.press('Tab');
  assert(await summary.evaluate(el => el === document.activeElement), 'Receipt summary unreachable');
  await page.keyboard.press('Enter');
  await page.keyboard.press('Tab');
  const receipt = page.locator('#downloadReceipt');
  assert(await receipt.evaluate(el => el === document.activeElement), 'Download unreachable');
  const contrast = await receipt.evaluate(button => {
    const luminance = rgb => {
      const match = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/.exec(rgb);
      if (!match) throw new Error('Expected opaque RGB, got ' + rgb);
      const channels = match.slice(1).map(value => {
        const c = Number(value) / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
    };
    const style = getComputedStyle(button);
    const a = luminance(style.color);
    const b = luminance(style.backgroundColor);
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
  });
  assert(contrast >= 4.5, 'Receipt download text contrast ' + contrast.toFixed(2));
  const box = await receipt.boundingBox();
  assert(box && box.x >= 0 && box.x + box.width <= width && box.height >= 44);
  const [download] = await Promise.all([page.waitForEvent('download'), page.keyboard.press('Enter')]);
  assert.equal(download.suggestedFilename(), 'ci-readback-receipt.json');
  const data = JSON.parse(await require('node:fs/promises').readFile(await download.path(), 'utf8'));
  assert.equal(data.schema, 'ci-readback/1');
  assert.equal(data.language, languages.at(-1));
  assert.equal(data.confirmedResponses, 0);
  assert(data.steps.length && data.steps.every(step => step.state !== 'Pending'));
  console.log(width, 'receipt contrast', contrast.toFixed(2), 'keyboard download passed');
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
