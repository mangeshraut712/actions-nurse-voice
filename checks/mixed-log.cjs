// Exercise the shipped browser rules and Markdown export without any API calls.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync('public/app.js','utf8');
function part(start,end) {
  const a=source.indexOf(start), b=source.indexOf(end,a);
  assert.ok(a>=0 && b>a);
  return source.slice(a,b);
}
const node = {textContent:'Briefing'};
const ctx = vm.createContext({$:()=>node,copy:{languages:{}},lang:'hi',coworkExport:null,redactHandoff:v=>v});
vm.runInContext(part('const SIGNATURES','const audio =')+
  part('function cleanLogLine','let speechModel')+
  part('function buildNote','$(\x27copyNote\x27).onclick')+
  part('function diagnosisHandoffMarkdown','function enableHandoffExport'),ctx);
const widgets = {};
ctx.$ = id => id === 'note' ? node : (widgets[id] ??= {replaceChildren(){}});
ctx.enableHandoffExport=()=>{};
ctx.coworkFile='handoff.md';
vm.runInContext(part('function renderCowork(data)', "$('runCowork').onclick"),ctx);
const errors = ["ModuleNotFoundError: No module named 'httpx'",'ENOSPC: No space left on device'];
for (const pair of [errors,[...errors].reverse()]) {
  ctx.coworkExport=null;
  ctx.currentLog=['Run tests',pair[0],pair[0],'##[error]'+pair[1]+' private-note'].join('\r\n');
  ctx.result=ctx.diagnoseLocal(ctx.currentLog);
  assert.equal(ctx.result.line,2);
  ctx.result.additional=ctx.additionalMatch(ctx.currentLog,ctx.result);
  ctx.buildNote();
  const basic=ctx.diagnosisHandoffMarkdown();
  ctx.renderCowork({markdown:'Reviewed handoff'});
  const workspace=widgets.coworkMarkdown.value;
  assert.equal(workspace,ctx.diagnosisHandoffMarkdown());
  assert.equal(workspace.split('Also check:').length,2);
  for (const output of [node.value,basic,workspace]) {
    assert.match(output,/line 4/i);
    assert.ok(output.includes(pair[1]===errors[1]?'Disk space':'Python import'));
    assert.doesNotMatch(output,/private-note/);
  }
}
for(const log of ['Finished',errors[0]+'\n'+errors[0]]) {
  ctx.currentLog=log;
  ctx.result=ctx.diagnoseLocal(log);
  ctx.result.additional=ctx.additionalMatch(ctx.currentLog,ctx.result);
  ctx.buildNote();
  assert.doesNotMatch(node.value+ctx.diagnosisHandoffMarkdown(),/Also check/);
}
console.log('Both error orders, repeated signatures, evidence privacy and reset passed');
