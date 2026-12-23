// Розмова на сторінці: команди, чесність підсумку, що їде в публічне репо, імпорт у Volta. Викликає tests/test_talk.py.
import assert from 'node:assert/strict';
import * as C from '../talk-page/core.js';
import { readImport, pageLink } from '../site/src/talk.js';

const say = { 'Πιο αργά, παρακαλώ.': 'slow', 'Μπορείτε να το επαναλάβετε;': 'repeat', 'Τέλος': 'end', 'πιτκάσκα': 'hint', 'Πίτκαζκα': 'hint', 'Подсказка': 'hint', 'Підказка': 'hint', 'Βοήθεια!': 'hint' };
for (const [t, c] of Object.entries(say)) assert.equal(C.command(t), c, t);
for (const t of ['Θέλω βοήθεια με τη διεύθυνση', 'Στο τέλος του δρόμου', 'Πού είναι το φαρμακείο;', 'Πιτσαρία', '']) assert.equal(C.command(t), null, t);
assert.equal(C.support('Δεν καταλαβαίνω'), 'simpler');
assert.equal(C.support('Τι σημαίνει κλειστό;'), 'word');

const talk = { date: '2027-01-05', kind: 'exam', title: 'Знайомство', level: 1, minutes: '5–7', user: { parts: [{ kind: 'about', title: 'Про тебе' }, { kind: 'scene', title: 'Сценка' }] } };
const card = { names: ['οδός Λευκωσίας'], surprise: 'швидка репліка', parts: [{ kind: 'about', questions: ['Πού μένετε;'] }, { kind: 'scene', role: 'друг', goal: 'ТАЄМНИЦЯ', limits: [] }] };
const turns = [{ who: 'c', text: 'Καλησπέρα. Τι θέλετε;' }, { who: 'u', text: 'που είναι το σπίτι' }, { who: 'c', text: 'Στην οδό Λευκωσίας, πέντε. Πού μένετε;' }, { who: 'u', text: 'εγώ μένω στο Πάφος' }];
const m = C.messages(talk, card, turns, 'вказівка');
assert.equal(m[0].role, 'user');
assert.equal(m.at(-1).role, 'user');
assert.match(m[0].content, /1\. about[^]*2\. scene/);
assert.equal(C.hintPrompt(talk, turns).includes('ТАЄМНИЦЯ'), false, 'підказка не бачить картки');

const raw = {
  parts: [{ n: 1, done: true, quote: 'εγώ μένω στο Πάφος' }, { n: 2, done: true, quote: 'Θέλω βουνό' }], recovery: 'так',
  errors: [
    { was: 'μένω στο Πάφος', right: 'Μένω στην Πάφο.', uk: 'Я живу в Пафосі.', why: 'Назва жіночого роду.' },
    { was: 'είμαι καλά', right: 'Είμαι καλά.', why: 'вигадана репліка' },
    { was: 'που είναι το σπίτι', right: 'Πού είναι το σπίτι;', why: 'неправильна вимова' },
  ],
  hard_words: [{ el: 'το σπίτι', uk: 'дім' }, { el: 'το αεροπλάνο', uk: 'літак' }, { el: 'η Λευκωσία', uk: 'Нікосія' }],
  misunderstood: [{ quote: 'Πού μένετε;', uk: 'Де ви живете?' }, { quote: 'Πόσων χρονών είστε;', uk: 'вигадано' }],
  constructions: [{ quote: 'που είναι το σπίτι', el: 'Πού είναι …;' }], good: ['Питав сам', 'Гарна вимова'], next: ['Повтори στην'], score: 9,
};
const r = C.verify(raw, talk, card, turns, { hint: 1 });
assert.deepEqual([r.parts, r.recovery], [[1, 2], 'так'], 'частину без справжньої цитати не зараховано');
assert.equal(C.verify(raw, talk, { ...card, surprise: null }, turns, {}).recovery, 'не було');
assert.deepEqual(r.errors.map((e) => e.right), ['Μένω στην Πάφο.'], 'вигадане й вимову відкинуто');
assert.deepEqual(r.hard_words.map((w) => w.el), ['το σπίτι', 'η Λευκωσία']);
assert.deepEqual(r.misunderstood.map((x) => x.el), ['Πού μένετε;']);
assert.deepEqual(r.good, ['Питав сам']);
assert.equal(r.score, null);
assert.deepEqual(C.verify(null, talk, card, turns, {}).errors, []);

const pub = C.forVolta(r, 300, card.names);
assert.equal(/Λευκωσ|Левкос|Πού μένετε/.test(JSON.stringify(pub)), false, 'у публічне не йдуть особисті дані й репліки');
assert.equal(pub.unclear, 1);

const code = C.voltaLink(r, 300, card.names).split('/import/')[1];
const back = readImport(code);
assert.equal(back.date, '2027-01-05');
assert.deepEqual([back.summary.partsN, back.summary.topic, back.summary.recovery], [[1, 2], 'Знайомство', 'так']);
assert.equal(back.summary.errors[0].uk, 'Я живу в Пафосі.');
assert.equal(readImport('сміття'), null);
assert.equal(readImport(C.b64url(JSON.stringify({ v: 1, date: '../x', kind: 'exam' }))), null);
assert.match(pageLink('2027-01-05', true), /^intent:\/\/claude\.ai\/.+#talk-2027-01-05#Intent;scheme=https;package=com\.android\.chrome;/);
assert.match(pageLink('_sample', false), /#talk-sample$/);

const store = new Map();
globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k), key: (i) => [...store.keys()][i] ?? null, get length() { return store.size; } };
const { buildProgress } = await import('../site/src/sync.js');
const built = buildProgress('2027-01-05', 'talk', { summary: back.summary, mine: [], saved: 'x' });
console.log(JSON.stringify({ pub, built }));
