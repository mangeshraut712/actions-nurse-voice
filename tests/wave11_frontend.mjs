import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
const index = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const readme = fs.readFileSync(path.join(root, 'README.md'), 'utf8');

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

assert(html.split('<body>')[1] === index.split('<body>')[1], 'index.html body must match public/index.html');
for (const source of [html, index, readme]) {
  assert(source.includes('gemma4'), 'Token Factory gemma4 copy missing');
  assert(source.includes('GET /voices') || source.includes('/api/voices') || source.includes('List saved voices'), 'Content Studio voices copy missing');
}
assert(html.includes('id="listStudioVoices"'), 'list voices control missing');
assert(html.includes('id="cloneStudioVoice"'), 'clone control missing');
assert(html.includes('id="prismFactoryModel"'), 'Token Factory model selector missing');
assert(html.includes('id="studioVoiceId"'), 'voice id field missing');
assert(html.includes('id="studioRefAudio"'), 'reference clip field missing');
assert(app.includes("'/api/voices'"), 'frontend must call /api/voices');
assert(app.includes("'/api/voice-clone'"), 'frontend must call /api/voice-clone');
assert(app.includes('gemma4'), 'frontend must name gemma4');
assert(app.includes('Voice Agents'), 'frontend must label Voice Agents receipts');
assert(app.includes('managed-agents'), 'frontend must accept Managed Agents receipts');
assert(app.includes('content-studio'), 'frontend must accept Content Studio receipts');
assert(readme.includes('POST /v2/chat/completions'), 'README must name chat completions');
assert(readme.includes('sarvam-105b-conversations'), 'README must name Voice Agents model');
assert(readme.includes('POST /voices/clone'), 'README must name clone endpoint');
assert(readme.includes('chat.sarvamclaw.sarvam.ai/v2/agents'), 'README must name Managed Agents endpoint');
assert(!readme.includes('Voice Agents, Content Studio and Cowork are local workflows'), 'README still calls the three products local workflows');
assert(!app.includes('SARVAM_API_KEY'), 'frontend must not mention the API key name');

console.log('wave11 frontend checks passed');
