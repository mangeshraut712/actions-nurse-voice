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
  const trigger=id=>p.evaluate(id=>document.getElementById(id).click(),id);
  await trigger('runStudio');
  assert.ok(await p.inputValue('#studioMarkdown'));
  assert.equal(await p.isEnabled('#downloadStudio'),true);
  await trigger('runPrism');
  await trigger('runCowork');
  assert.ok(await p.inputValue('#prismPlan'));
  assert.ok(await p.inputValue('#coworkMarkdown'));
  await p.locator('#edit').press('Enter');

  assert.equal(await p.inputValue('#studioMarkdown'),'');
  for (const id of ['downloadStudio','downloadStudioAudio','copyHandoffMarkdown','downloadHandoffMd']) {
    assert.equal(await p.isDisabled('#'+id), true, id);
  }
  for(const [action,notice,output] of [['runPrism','prismNotice','prismPlan'],['runCowork','coworkNotice','coworkMarkdown']]){
    await trigger(action);
    assert.equal(await p.textContent('#'+notice),'Analyze a log first.');
    assert.equal(await p.inputValue('#'+output),'');
  }
  assert.equal(await p.inputValue('#note'),'');
  assert.equal(await p.isDisabled('#copyNote'),true);
  await p.fill('#raw',"ModuleNotFoundError: No module named 'pandas'");
  await p.click('#run');
  assert.equal(await p.isEnabled('#downloadHandoffMd'), true);
  assert.match(await p.inputValue('#note'),/pandas/);
  assert.doesNotMatch(await p.inputValue('#note'),/httpx/);
  assert.equal(await p.isEnabled('#copyNote'),true);
  await trigger('runStudio');
  for (const action of ['downloadStudio','downloadHandoffMd']) {
    const [file] = await Promise.all([p.waitForEvent('download'), trigger(action)]);
    const markdown = fs.readFileSync(await file.path(), 'utf8');
    assert.match(markdown, /pandas/);
    assert.doesNotMatch(markdown, /httpx/);
  }
  // Simulate a response already buffered when the previous incident was aborted.
  for (const outcome of ['success', 'failure', 'abort']) {
    const snapshot = await p.evaluate(async outcome => {
      const original = window.fetch;
      const pending = [];
      window.fetch = (path, options) => new Promise((resolve, reject) => {
        pending.push({path, options, resolve, reject});
      });
      live = true;
      const jobs = [$('runPrism').onclick(), $('runCowork').onclick(), $('runStudio').onclick()];
      live = false;
      await analyze("ModuleNotFoundError: No module named 'numpy'");
      const read = () => [
        $('note').value, $('prismPlan').value, $('coworkMarkdown').value,
        $('prismNotice').textContent, $('coworkNotice').textContent, $('studioNotice').textContent, $('studioMarkdown').value, $('downloadStudio').disabled
      ];
      const before = read();
      for (const item of pending) {
        if (outcome === 'abort') item.reject(new DOMException('Stopped', 'AbortError'));
        else item.resolve(Response.json({
          checklist: [], markdown: 'old incident', mode: 'offline',
          root_cause_category: 'old incident', error: 'obsolete request'
        }, {status: outcome === 'success' ? 200 : 400}));
      }
      await Promise.all(jobs);
      window.fetch = original;
      return {before, after: read(), calls: pending.map(x => [x.path, x.options.signal.aborted])};
    }, outcome);
    assert.deepEqual(snapshot.calls, [['/api/prism/diagnose', true], ['/api/cowork', true], ['/api/content-studio/brief', true]]);
    assert.match(snapshot.before[0], /numpy/);
    assert.deepEqual(snapshot.after, snapshot.before, outcome);
    await p.evaluate(() => analyze("ModuleNotFoundError: No module named 'pandas'"));
  }
  assert.deepEqual(errors,[]);
  console.log(width,'stale note cleared and new note ready');
  await p.close()
}

(async () => {
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL});
  try {
    for (const width of [320, 1366]) await checkReset(browser, width);
  } finally {
    await browser.close();
  }
})();
