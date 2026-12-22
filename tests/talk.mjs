// Розмова на сторінці: команди, чесність підсумку, що їде в публічне репо, імпорт у Volta. Викликає tests/test_talk.py.
import assert from 'node:assert/strict';
import * as C from '../talk-page/core.js';
import { readImport, pageLink } from '../site/src/talk.js';

const say = { 'Πιο αργά, παρακαλώ.': 'slow', 'Μπορείτε να το επαναλάβετε;': 'repeat', 'Τέλος': 'end', 'πιτκάσκα': 'hint', 'Πίτκαζκα': 'hint', 'Подсказка': 'hint', 'Підказка': 'hint', 'Βοήθεια!': 'hint' };
for (const [t, c] of Object.entries(say)) assert.equal(C.command(t), c, t);
for (const t of ['Θέλω βοήθεια με τη διεύθυνση', 'Στο τέλος του δρόμου', 'Πού είναι το φαρμακείο;', 'Πιτσαρία', '']) assert.equal(C.command(t), null, t);
assert.equal(C.support('Δεν καταλαβαίνω'), 'simpler');
assert.equal(C.support('Τι σημαίνει κλειστό;'), 'word');

const talk = { date: '2027-01-05', kind: 'character', title: 'Сюжетна розмова', level: 1, minutes: '5–7', user: { role: 'r', task: 't', items: [{ id: 'g1', label: 'адреса' }, { id: 'g2', label: 'година' }] } };
const card = { name: 'Ζωή', names: ['Ζωή', 'οδός Λευκωσίας'], items: [{ id: 'g1', el: 'Οδός Λευκωσίας πέντε', uk: 'Левкосіас, 5' }, { id: 'g2', el: 'στις οκτώ', uk: 'о восьмій' }], silent: ['ТАЄМНИЦЯ'] };
const turns = [{ who: 'c', text: 'Καλησπέρα. Τι θέλετε;' }, { who: 'u', text: 'που είναι το σπίτι' }, { who: 'c', text: 'Στην οδό Λευκωσίας, πέντε. Πού μένετε;' }, { who: 'u', text: 'εγώ μένω στο Πάφος' }];
const m = C.messages(talk, card, turns, 'вказівка');
assert.equal(m[0].role, 'user');
assert.equal(m.at(-1).role, 'user');
assert.equal(C.hintPrompt(talk, turns).includes('ТАЄМНИЦЯ'), false, 'підказка не бачить картки');

const raw = {
  items: [{ id: 'g1', got: true, quote: 'Στην οδό Λευκωσίας, πέντε' }, { id: 'g2', got: true, quote: 'στις οκτώ το βράδυ' }],
  errors: [
    { was: 'μένω στο Πάφος', right: 'Μένω στην Πάφο.', uk: 'Я живу в Пафосі.', why: 'Назва жіночого роду.' },
    { was: 'είμαι καλά', right: 'Είμαι καλά.', why: 'вигадана репліка' },
    { was: 'που είναι το σπίτι', right: 'Πού είναι το σπίτι;', why: 'неправильна вимова' },
  ],
  hard_words: [{ el: 'το σπίτι', uk: 'дім' }, { el: 'το αεροπλάνο', uk: 'літак' }, { el: 'η Λευκωσία', uk: 'Нікосія' }],
  misunderstood: [{ quote: 'Πού μένετε;', uk: 'Де ви живете?' }, { quote: 'Πόσων χρονών είστε;', uk: 'вигадано' }],
  constructions: [{ quote: 'που είναι το σπίτι', el: 'Πού είναι …;' }], good: ['Питав сам', 'Гарна вимова'], next: ['Повтори στην'], score: 9,
};
const reg = [{ key: 'live', patterns: ['\\bΠού μένε(τε|ις)'] }];
const r = C.verify(raw, talk, card, turns, { hint: 1 }, reg);
assert.deepEqual([r.got, r.missed], [['g1'], ['g2']], 'пункт без справжньої цитати не зараховано');
assert.deepEqual(r.errors.map((e) => e.right), ['Μένω στην Πάφο.'], 'вигадане й вимову відкинуто');
assert.deepEqual(r.hard_words.map((w) => w.el), ['το σπίτι', 'η Λευκωσία']);
assert.deepEqual(r.misunderstood.map((x) => [x.el, x.key]), [['Πού μένετε;', 'live']]);
assert.deepEqual(r.good, ['Питав сам']);
assert.equal(r.score, null);
assert.deepEqual(C.verify(null, talk, card, turns, {}).errors, []);

const pub = C.forVolta(r, 300, card.names);
assert.equal(/Λευκωσ|Левкос|адреса|Пού μένετε/.test(JSON.stringify(pub)), false, 'у публічне не йдуть подробиці');
assert.deepEqual(pub.keys, ['live']);

const code = C.voltaLink(r, 300, card.names).split('/import/')[1];
const back = readImport(code);
assert.equal(back.date, '2027-01-05');
assert.deepEqual(back.summary.got, ['g1']);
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
