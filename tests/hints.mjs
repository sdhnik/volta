// Підказки до проблемних слів: де звучать, з якими паузами і що питає перевірка. Викликає tests/test_vocab.py.
import assert from 'node:assert/strict';

globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
globalThis.window ??= { addEventListener() {} };
globalThis.document ??= { addEventListener() {} };
console.warn = () => {};
const { buildPlaylist, urlsOf } = await import('../site/src/timeline.js');
const { buildProgress } = await import('../site/src/sync.js');

const items = [{ el: 'α', uk: 'а' }, { el: 'β', uk: 'б' }];
const lesson = { parts: [{ id: 'p1', type: 'review', probe: 'd7', pause: 8, items }, { id: 'p2', type: 'review', items }, { id: 'p3', type: 'words', items }] };
const hints = { 'α': { src: 'data:audio/mpeg;base64,AAAA', dur: 0.6 } };
const parts = await buildPlaylist(lesson, {}, null, hints);
const roles = (pi, item) => parts[pi].segs.filter((s) => s.item === item && ['answer', 'hint'].includes(s.role)).map((s) => (s.role === 'hint' ? 'hint' : Math.round(s.dur)));
assert.deepEqual(roles(1, 0), [5, 2, 1, 'hint', 2, 2]); // 8 с, підказка, 4 с
assert.deepEqual([roles(1, 1), roles(0, 0), roles(2, 0)], [[5], [5, 2, 1], [5]]); // інше слово, перевірка через сім днів, нові слова
assert.ok(urlsOf(parts).every((u) => !u.startsWith('data:')));

// «згадав після підказки» не може тихо стати «знаю»: без явної відповіді слово неперевірене
const w = { parts: { p2: { status: 'done', heard: 60 } }, hard: [], checked: 'x', check: {}, answers: {}, hinted: { 'p2:0': true } };
const pick = (x) => buildProgress('2027-01-04', 'pm', { ...w, ...x }, lesson).items.map((i) => [i.el, i.check, i.answer]);
assert.deepEqual(pick({}), [['α', undefined, 'untested'], ['β', 'ok', undefined]]);
assert.deepEqual(pick({ answers: { 'p2:0': 'hint' } })[0], ['α', 'hard', 'hint']);
