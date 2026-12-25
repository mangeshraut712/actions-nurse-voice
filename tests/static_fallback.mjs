import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
const start = app.indexOf('const TECH =');
const end = app.indexOf('function localPrism');
if (start < 0 || end < 0 || end <= start) {
  throw new Error('Could not extract static transliteration helpers from public/app.js');
}

const context = {
  indicTables: JSON.parse(fs.readFileSync(path.join(root, 'public/indic.json'), 'utf8')),
};
vm.createContext(context);
vm.runInContext(app.slice(start, end), context);

const {localTransliterate, localDocumentConvert} = context;
const identifiers = ['httpx', 'TS2305', 'fetchUser', 'tests/test_app.py', 'my_module'];

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function assertKept(text, label) {
  for (const token of identifiers) {
    assert(text.includes(token), `${label} dropped ${token}: ${text}`);
  }
}

const english = 'Missing httpx in tests/test_app.py. fetchUser and my_module failed with TS2305.';
const hindi = localTransliterate(english, 'en', 'hi').transliterated_text;
assert(hindi !== english, 'English to Hindi should convert unprotected words');
assertKept(hindi, 'en->hi');

const romanized = localTransliterate('मॉड्यूल httpx नहीं मिला। TS2305 fetchUser tests/test_app.py my_module', 'hi', 'en').transliterated_text;
assertKept(romanized, 'hi->en');
assert(/[A-Za-z]/.test(romanized), 'Hindi to English should romanize');

const tamil = localTransliterate('मॉड्यूल httpx नहीं मिला। fetchUser', 'hi', 'ta').transliterated_text;
assert(tamil !== 'मॉड्यूल httpx नहीं मिला। fetchUser', 'Hindi to Tamil should convert');
assert(tamil.includes('httpx') && tamil.includes('fetchUser'), `hi->ta dropped identifiers: ${tamil}`);

const multiline = [
  'Incident notes',
  'Missing httpx in tests/test_app.py',
  'fetchUser and my_module failed with TS2305',
].join('\n');

for (const [source, target] of [['en', 'hi'], ['hi', 'en'], ['hi', 'ta'], ['en', 'ta']]) {
  const converted = localDocumentConvert(multiline, source, target);
  assert(converted.split('\n').length === 3, `${source}->${target} collapsed document lines: ${JSON.stringify(converted)}`);
  assert(converted.includes('\n'), `${source}->${target} lost newlines`);
}

const hindiDoc = localDocumentConvert('लाइन एक\nhttpx tests/test_app.py\nलाइन तीन', 'hi', 'en');
assert(hindiDoc.split('\n').length === 3, `hi->en document lost lines: ${JSON.stringify(hindiDoc)}`);
assert(hindiDoc.includes('httpx') && hindiDoc.includes('tests/test_app.py'), `hi->en document dropped identifiers: ${hindiDoc}`);

const englishToHindiDoc = localDocumentConvert(multiline, 'en', 'hi');
assert(englishToHindiDoc !== multiline, 'static English to Hindi document translation skipped conversion');
assertKept(englishToHindiDoc, 'document en->hi');

const same = localDocumentConvert(multiline, 'en', 'en');
assert(same === multiline, 'same-language document conversion should keep the source');

assert(app.includes('localDocumentConvert(text, $(\'docSource\').value, $(\'docTarget\').value)'),
  'static and fallback document translation should convert every mismatched language pair');

console.log('static fallback checks passed');
