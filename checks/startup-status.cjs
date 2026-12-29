// Exercise boot with a stalled configuration response. No browser or network required.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync('public/app.js','utf8');
const boot = source.slice(source.indexOf('async function boot()'),source.indexOf('const TECH ='));
async function check(mode) {
  const events = [];
  const noop = () => {};
  const context = {
    AbortSignal, AbortController, setTimeout, clearTimeout,
    location:{port:'',hostname:'example.org'},
    $:()=>({classList:{toggle:noop,add:noop,remove:noop}}),
    loadJson:async()=>({live:false}),
    loadReplay:async()=>events.push('replay'),
    mountLanguages:noop,applyUi:noop,mountWave2:noop,mountWave6:noop,mountWave7:noop,
    mountWave5:()=>events.push('demo'),sample:()=>events.push('sample'),
    fetch:async (url,{signal}={})=>{
      const stall=()=>new Promise((_,reject)=>signal?.addEventListener('abort',()=>reject(signal.reason),{once:true}));
      if(mode==='headers')return stall();
      return {ok:true,json:async()=>mode==='body'?stall():{live:true,keyed:true,configured:true}};
    }
  };
  let timer;
  try {
    await Promise.race([vm.runInNewContext(boot+'; boot()',context),
      new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('Startup stalled at '+mode)),5000)})]);
    assert.deepEqual(events,mode==='healthy'?['sample','demo']:['replay','sample','demo']);
  } finally { clearTimeout(timer); }
}
Promise.all(['healthy','headers','body'].map(check)).then(()=>console.log('Startup paths passed'));
