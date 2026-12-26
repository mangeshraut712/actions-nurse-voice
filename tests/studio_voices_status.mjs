import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const start = app.indexOf('function studioVoicesStatusText');
const end = app.indexOf('async function listStudioVoices');
if (start < 0 || end < 0 || end <= start) {
  throw new Error('Could not extract studioVoicesStatusText from public/app.js');
}

const context = {};
vm.createContext(context);
vm.runInContext(app.slice(start, end), context);
const {studioVoicesStatusText} = context;

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const emptyLive = studioVoicesStatusText({
  status: 'success', mode: 'live', voices: [], total: 0, latency_ms: 184,
}, 200);
assert(
  emptyLive === 'Live Content Studio GET /voices succeeded in 184 ms · 0 saved voices on this account',
  'empty live list should read as a timed GET /voices success: ' + emptyLive,
);
assert(!emptyLive.includes('Saved Content Studio voices: 0'), 'empty live list must not look like a failed count');

const emptyLiveNoLatency = studioVoicesStatusText({
  status: 'success', mode: 'live', voices: [], total: 0,
}, 200);
assert(
  emptyLiveNoLatency === 'Live Content Studio GET /voices succeeded · 0 saved voices on this account',
  'missing latency_ms should omit the timing clause: ' + emptyLiveNoLatency,
);

const named = studioVoicesStatusText({
  status: 'success', mode: 'live', total: 2, latency_ms: 91,
  voices: [{id: 'svc-123', name: 'on-call'}, {id: 'svc-456', name: 'night-shift'}],
}, 200);
assert(
  named === 'Saved Content Studio voices: 2 · on-call, night-shift',
  'non-empty live list wording must stay unchanged: ' + named,
);

const unnamed = studioVoicesStatusText({
  mode: 'live', total: 1, voices: [{id: 'svc-789'}],
}, 200);
assert(
  unnamed === 'Saved Content Studio voices: 1 · svc-789',
  'voice ids should still render when names are absent: ' + unnamed,
);

const offline = studioVoicesStatusText({
  status: 'offline', mode: 'offline', voices: [], total: 0,
  notice: 'No Sarvam API key is configured, so Content Studio voices stayed on this device.',
}, 200);
assert(
  offline === 'No Sarvam API key is configured, so Content Studio voices stayed on this device.',
  'offline listing should keep the notice: ' + offline,
);

assert(app.includes("studioVoicesStatusText(data, res.status)"), 'listStudioVoices must render through studioVoicesStatusText');
assert(app.includes("'/api/voices'"), 'frontend must still call /api/voices');

console.log('studio voices status checks passed');
