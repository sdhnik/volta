// Файл прогресу з трьома відповідями (site/src/sync.js). Викликає tests/test_vocab.py.
import assert from 'node:assert/strict';

globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
globalThis.window ??= { addEventListener() {} };
globalThis.document ??= { addEventListener() {} };
const { buildProgress } = await import('../site/src/sync.js');

const items = ['α', 'β', 'γ', 'δ'].map((el) => ({ el, uk: '' }));
const lesson = { parts: [
  { id: 'p1', type: 'review', probe: 'd7', items },
  { id: 'p2', type: 'review', items: [{ el: 'ε', uk: '' }, { el: 'ζ', uk: '', target: 'active' }, { el: 'η', uk: '' }] },
] };
const done = { p1: { status: 'done', heard: 60 }, p2: { status: 'done', heard: 60 } };
const pick = (w) => buildProgress('2027-01-04', 'am', { parts: done, hard: [], ...w }, lesson).items.map((i) => [i.el, i.check, i.answer]);

assert.deepEqual(pick({ checked: 'x', check: { 'p2:2': {} }, answers: { 'p1:0': 'self', 'p1:1': 'hint', 'p1:2': 'miss' } }), [
  ['α', 'ok', 'self'], ['β', 'hard', 'hint'], ['γ', 'hard', 'miss'], ['δ', undefined, 'untested'],
  ['ε', 'ok', undefined], ['ζ', undefined, 'untested'], ['η', 'hard', undefined],
]);
// перевірку пропущено: жодної відповіді
assert.ok(pick({ checkSkipped: true }).every(([, c, a]) => c === undefined && a === undefined));
// прогулянка, перевірена старим екраном
assert.deepEqual(pick({ checked: 'x', check: { 'p1:0': {} } }).slice(0, 2), [['α', 'hard', undefined], ['β', 'ok', undefined]]);

// «Назад» у дорозі: окремий лічильник, жодної самооцінки. Повторене слово теж чекає явної відповіді
const again = { hard: [{ part: 'p1', item: 3, count: 2 }, { part: 'p2', item: 0 }] };
const row = (w, el) => buildProgress('2027-01-04', 'am', { parts: done, ...again, ...w }, lesson).items.find((i) => i.el === el);
assert.deepEqual([row({ checked: 'x', answers: {}, check: {} }, 'δ'), row({ checked: 'x', answers: {}, check: {} }, 'ε')].map((i) => [i.back, i.check, i.answer]), [[2, undefined, 'untested'], [1, undefined, 'untested']]);
assert.deepEqual([row({ checkSkipped: true }, 'δ')].map((i) => [i.back, i.check, i.answer]), [[2, undefined, undefined]]);
assert.deepEqual([row({ checked: 'x', answers: { 'p1:3': 'self' } }, 'δ')].map((i) => [i.back, i.check, i.answer]), [[2, 'ok', 'self']]);
