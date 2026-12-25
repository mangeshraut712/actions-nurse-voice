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
const pathIdentifiers = ['node_modules/typescript', 'my_module/config'];

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function assertKept(text, label) {
  for (const token of identifiers) {
    assert(text.includes(token), `${label} dropped ${token}: ${text}`);
  }
}

const english = 'Missing httpx in tests/test_app.py. fetchUser and my_module failed with TS2305. See node_modules/typescript and my_module/config.';
const hindi = localTransliterate(english, 'en', 'hi').transliterated_text;
assert(hindi !== english, 'English to Hindi should convert unprotected words');
assertKept(hindi, 'en->hi');
for (const token of pathIdentifiers) {
  assert(hindi.includes(token), `en->hi dropped ${token}: ${hindi}`);
}

const romanized = localTransliterate('मॉड्यूल httpx नहीं मिला। TS2305 fetchUser tests/test_app.py my_module node_modules/typescript my_module/config', 'hi', 'en').transliterated_text;
assertKept(romanized, 'hi->en');
for (const token of pathIdentifiers) {
  assert(romanized.includes(token), `hi->en dropped ${token}: ${romanized}`);
}
assert(/[A-Za-z]/.test(romanized), 'Hindi to English should romanize');

const tamil = localTransliterate('मॉड्यूल httpx नहीं मिला। fetchUser', 'hi', 'ta').transliterated_text;
assert(tamil !== 'मॉड्यूल httpx नहीं मिला। fetchUser', 'Hindi to Tamil should convert');
assert(tamil.includes('httpx') && tamil.includes('fetchUser'), `hi->ta dropped identifiers: ${tamil}`);

const multiline = [
  'Incident notes',
  'Missing httpx in tests/test_app.py',
  'fetchUser and my_module failed with TS2305 in node_modules/typescript and my_module/config',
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
for (const token of pathIdentifiers) {
  assert(englishToHindiDoc.includes(token), `document en->hi dropped ${token}: ${englishToHindiDoc}`);
}

const same = localDocumentConvert(multiline, 'en', 'en');
assert(same === multiline, 'same-language document conversion should keep the source');

assert(app.includes('localDocumentConvert(text, $(\'docSource\').value, $(\'docTarget\').value)'),
  'static and fallback document translation should convert every mismatched language pair');

const pathSource = app.slice(app.indexOf('const TECH ='), app.indexOf('const CHECKS'));
assert(pathSource.indexOf('(?:[\\w.-]+\\/)+[\\w.-]+') < pathSource.indexOf('[A-Za-z_][\\w]*[A-Z][\\w]*'),
  'path protection must run before camelCase so node_modules/typescript stays intact');
assert(pathSource.indexOf('(?:[\\w.-]+\\/)+[\\w.-]+') < pathSource.indexOf('[a-z]+(?:_[a-z0-9]+)+'),
  'path protection must run before snake_case so my_module/config stays intact');

console.log('static fallback checks passed');
