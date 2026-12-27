const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
for(const engine of [chromium,webkit]){
const b=await engine.launch(engine===chromium?{channel:'chrome'}:{});
try{
 const p=await b.newPage({viewport:{width:360,height:780}});
 p.setDefaultTimeout(6000);
 const errors=[],connections=[];
 p.on('pageerror',e=>errors.push(e.message));
 p.on('request',r=>{if(r.url().startsWith('http'))connections.push(r.url())});
 await p.goto('file://'+process.cwd()+'/replay.html');
 for(const lang of ['mr','hi','en']){
 await p.click('button[lang='+lang+']');
 await p.evaluate(()=>document.querySelector('#question').play());
 await p.waitForFunction(()=>document.querySelector('#question').currentTime>.1);
 await p.click('#show');
 await p.waitForFunction(()=>document.querySelector('#answer').currentTime>.1);
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 }
 for(const lang of ['bn','ta','te','gu','kn','ml','pa']){
   await p.click('button[lang='+lang+']');
   assert(await p.isVisible('#offlineNote'));
   assert(await p.isHidden('#question') && await p.isHidden('#answer'));
   assert(await p.isVisible('#a'));
   assert.match(await p.innerText('#a'), /httpx/);
 }
 assert.deepEqual(connections,[]);
 console.log(engine.name(),'offline clips passed');
 await p.goto('http://127.0.0.1:8787/');
 await p.waitForSelector('.hit');
 let calls=[];
 await p.route('**/ask',async r=>{
 const body=r.request().postDataJSON();calls.push(body);
 await r.fulfill({json:{answer:'<b>Test</b>',turn:'mock'}});
 });
 await p.click('button[lang=mr]');
 await p.locator('#prompts button').first().click();await p.click('#ask');
 await p.waitForSelector('article');
 assert.equal(await p.locator('article b').count(),0);
 await p.fill('#question','Next?');await p.click('#ask');
 await p.waitForSelector('article:nth-child(2)');
 assert.equal(calls[1].previous,'mock');
 await p.click('button[lang=hi]');
 assert.equal(await p.locator('article').count(),0);
 await p.fill('#question','First?');await p.click('#ask');await p.waitForSelector('article');
 assert.equal(calls[2].previous,null);
 assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await p.selectOption('#sample','unknown');
 await p.getByText(/No recognized/).waitFor();
 assert.equal(await p.locator('article').count(),0);
 assert(await p.isDisabled('#record'));
 assert(await p.isDisabled('#question'));
 assert(await p.isDisabled('#ask'));
 assert(!await p.isDisabled('#play'));
 assert.deepEqual(errors,[]);
 console.log(engine.name(),'chat reset, escaping and mobile checks passed');
}finally{await b.close()}
}
})().catch(e=>{console.error(e.message);process.exitCode=1})
