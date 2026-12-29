// Словник: що в ньому є, що сховано до перевірки, пошук і підхід практики. Викликає tests/test_vocab.py.
import assert from 'node:assert/strict';

globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
globalThis.window ??= { addEventListener() {} };
globalThis.document ??= { addEventListener() {} };
const { buildWords, pick, round, wordAudio } = await import('../site/src/words.js');
const { cardId } = await import('../site/src/data.js');

const cards = { cards: {
  'το επώνυμο': { uk: 'прізвище', kind: 'word', added: '2027-01-01', level: 0, hard: 2 },
  'ζω': { uk: 'живу', kind: 'word', added: '2027-01-08', level: 2, hard: 0 },
  'Πού μένεις;': { uk: 'Де ти живеш?', kind: 'phrase', added: '2027-01-08', level: 0, hard: 1 },
} };
const lesson = { parts: [
  { id: 'p1', type: 'review', probe: 'd7', items: [{ el: 'το επώνυμο', uk: 'прізвище' }] },
  { id: 'p2', type: 'words', items: [{ el: 'ο δρόμος', uk: 'вулиця' }, { el: 'η πόλη', uk: 'місто' }] },
] };
const at = (parts) => ({ am: { date: '2027-01-08', slot: 'am', lesson, walk: { parts } } });
const els = (l) => l.map((w) => w.el);

// ще не почута частина слів не додає; почуте до середини додає лише почуте; картка не дублюється
assert.equal(buildWords(cards, at({})).length, 3);
assert.ok(els(buildWords(cards, at({ p2: { status: 'partial', heard: 9, reached: 0 } }))).includes('ο δρόμος'));
assert.ok(!els(buildWords(cards, at({ p2: { status: 'partial', heard: 9, reached: 0 } }))).includes('η πόλη'));
// слово, яке чекає перевірки через сім днів, сховане, не шукається грецькою і не потрапляє в практику; після частини відкрите
const before = buildWords(cards, at({}));
assert.equal(before.find((w) => w.el === 'το επώνυμο').locked, true);
assert.deepEqual(pick(before, 'words', 'επων', '2027-01-08'), []);
assert.ok(!els(round(before)).includes('το επώνυμο'));
const after = buildWords(cards, at({ p1: { status: 'done' } }));
assert.equal(after.find((w) => w.el === 'το επώνυμο').locked, false);
// групи й пошук без наголосів, обома мовами
assert.deepEqual(els(pick(after, 'hard', '', '2027-01-08')), ['το επώνυμο']);
assert.deepEqual(els(pick(after, 'new', '', '2027-01-08')), ['ζω']);
assert.deepEqual(els(pick(after, 'phrases', '', '2027-01-08')), ['Πού μένεις;']);
assert.deepEqual(els(pick(after, 'phrases', 'ΕΠΩΝΥΜΟ', '2027-01-08')), ['το επώνυμο']);
assert.deepEqual(els(pick(after, 'words', 'живу', '2027-01-08')), ['ζω']);
// підхід: слабші першими, не більше десяти, згадані не повторюються; картки не змінюються
const kept = JSON.stringify(after);
assert.equal(els(round(after)).at(-1), 'ζω');
assert.ok(!els(round(after, new Set(['το επώνυμο']))).includes('το επώνυμο'));
assert.equal(round(Array.from({ length: 30 }, (_, i) => ({ el: `${i}` }))).length, 10);
assert.equal(JSON.stringify(after), kept);
// озвучка: голос персонажа, якщо словникового немає; без запису null
assert.equal(await wordAudio('Πού μένεις;', { [await cardId('f2', 'normal', 'Πού μένεις;')]: { file: 'a.mp3' } }), './audio/cards/a.mp3');
assert.equal(await wordAudio('χ', {}), null);
