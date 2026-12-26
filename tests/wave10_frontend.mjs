import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
const index = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const readme = fs.readFileSync(path.join(root, 'README.md'), 'utf8');
const css = fs.readFileSync(path.join(root, 'public/style.css'), 'utf8');

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

for (const source of [html, index, readme]) {
  assert(source.includes('60-Second Judge Check'), 'judge check title missing');
  assert(source.includes('Run a sample in English or any of the 9 Indian languages'), 'judge language step missing');
  assert(source.includes('What ran live'), 'judge receipt step missing');
  assert(source.includes('Download receipt (.json)'), 'json receipt export missing');
  assert(source.includes('Download .md'), 'markdown handoff export missing');
}
assert(html.includes('id="judgeCheck"'), 'judge check card missing');
assert(index.split('<body>')[1] === html.split('<body>')[1], 'index.html body must match public/index.html');
assert(css.includes('.judge-check'), 'judge check style missing');
assert(app.includes('function usageLabel'), 'usage label helper missing');
assert(app.includes('prompt_tokens'), 'receipt must carry prompt_tokens');
assert(app.includes('completion_tokens'), 'receipt must carry completion_tokens');
assert(app.includes('total_tokens'), 'receipt must carry total_tokens');
assert(app.includes("provider:step.provider ?? null"), 'download receipt must export provider');
assert(app.includes("latency_ms:step.latency_ms ?? null"), 'download receipt must export latency_ms');
assert(app.includes('Sarvam Token Factory'), 'Token Factory provider attribution missing');
assert(readme.includes('https://docs.sarvam.ai/api/token-factory'), 'Token Factory docs link missing');
assert(readme.includes('gemma4'), 'Token Factory open-weight model missing');
assert(readme.includes('GET /voices'), 'Content Studio voices endpoint missing');
assert(readme.includes('chat.sarvamclaw.sarvam.ai/v2/agents'), 'Managed Agents endpoint missing');
assert(!app.includes('SARVAM_API_KEY'), 'frontend must not mention the API key name');

console.log('wave10 frontend checks passed');
