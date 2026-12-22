// Підстановка сцен серіалу в урок і облік відповідей (site/src/story.js, sync.js). Викликає tests/test_story.py.
import assert from 'node:assert/strict';

const store = new Map();
globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k), key: (i) => [...store.keys()][i] ?? null, get length() { return store.size; } };

const { resolveStory, cueAt, cuesPassed, groupHeard, heardHere } = await import('../site/src/story.js');
const { buildProgress } = await import('../site/src/sync.js');
const { buildPlaylist } = await import('../site/src/timeline.js');

const scene = { id: 'p1-am-1', ok: true, file: 'p1-am-1-ab.mp3', duration: 100, cues: [
  { start: 10, end: 30, answer_start: 15, answer_end: 25, kind: 'question', key: 'name', level: 1, el: 'Q', uk: 'п', answer: 'A' },
  { start: 40, end: 50, kind: 'recall', dir: 'uk-el', hint: 3, el: 'το επώνυμο', uk: 'прізвище' },
  { start: 60, end: 70, kind: 'choice', el: 'Εσύ;', uk: 'А ти?' }] };
const swap = { id: 'p8', type: 'media', title: 'x', bonus: true, media: { src: 'a.mp3', duration: 60 } };
const raw = { parts: [{ id: 's1', type: 'story', title: 'Η Σκιά', story: { id: 'p1-am-1', duration: 100 }, instead: [swap] }, { id: 'p1', type: 'questions', title: 'q', items: [{ el: 'Πού μένετε;', uk: 'Де?', answer: 'Εδώ' }] }] };

// сцена є
const on = await resolveStory(raw, null, async () => scene);
assert.equal(on.parts[0].scene.file, scene.file);
assert.equal(on.parts[0].instead, undefined);
const list = await buildPlaylist(on, {}, null);
assert.match(list[0].segs[0].src, /volta-media\/contents\/story\/audio\/p1-am-1-ab\.mp3$/);
// сцени немає: звичайна частина в ядрі
const off = await resolveStory(raw, null, async () => null);
assert.deepEqual(off.parts.map((p) => [p.id, !!p.bonus]), [['p8', false], ['p1', false]]);
// посеред прогулянки нічого не міняється, навіть якщо сцена щойно з'явилася чи зникла
assert.equal((await resolveStory(raw, off, async () => scene)).parts[0].id, 'p8');
assert.equal((await resolveStory(raw, on, async () => null)).parts[0].scene.id, 'p1-am-1');

assert.deepEqual([cueAt(scene, 5), cueAt(scene, 12), cueAt(scene, 34), cueAt(scene, 38), cueAt(scene, 45)], [-1, 0, 0, -1, 1]);
assert.deepEqual([cuesPassed(scene, 20), cuesPassed(scene, 45), cuesPassed(scene, 99)], [-1, 0, 2]);

// прогрес: без перевірки check немає; після перевірки «важко» лише в позначеного; вибір версії не оцінюється
const w = { started: 'x', finished: 'y', parts: { s1: { status: 'done', heard: 99 }, p1: { status: 'done', heard: 9 } }, hard: [{ part: 's1', item: 1, count: 2 }] };
let p = buildProgress('2026-12-28', 'am', w, on);
assert.equal(p.asks.length, 3);
assert.ok(p.asks.every((a) => !('check' in a)));
assert.equal(p.asks[1].back, 2);
assert.equal(p.parts[0].story, 'p1-am-1');
p = buildProgress('2026-12-28', 'am', { ...w, checked: 'z', ask: { 's1:1': true } }, on);
assert.deepEqual(p.asks.map((a) => a.check), ['ok', 'hard', 'ok']);
assert.ok(!JSON.stringify(p).includes('"answer"'), 'відповіді зі сцени не йдуть у публічний прогрес');
// урок без серіалу: перевірка про запитання не питає, тож і оцінки немає
p = buildProgress('2026-12-24', 'am', { ...w, checked: 'z' }, { parts: [raw.parts[1]] });
assert.deepEqual(p.asks.map((a) => a.check), [undefined]);

// список прослуханого: лише дослухане, за порядком сюжету
store.set('volta.walk.2026-12-29-am', JSON.stringify({ parts: { s1: { status: 'done', story: 'p1-pm-1' }, s2: { status: 'partial', story: 'p1-pm-2' } } }));
store.set('volta.walk.2026-12-28-am', JSON.stringify({ parts: { s1: { status: 'done', story: 'p1-am-1' } } }));
assert.deepEqual(groupHeard(heardHere()).map((g) => [g.name, g.scenes.length]), [['Пролог 1 · ранок', 1], ['Пролог 1 · вечір', 1]]);

// репліка перед записом: запис без вступу й сигналу, із завданням на екрані; якщо репліки немає, запис звичайний
const rec = { id: 'p2', type: 'media', title: 'x', intro: 'Слухай', media: { src: 'b.mp3', duration: 60 } };
const short = { id: 's2', type: 'story', title: 'Η Σκιά', story: { id: 'p1-am-2', duration: 20 }, quiet_next: true, instead: [] };
const duo = { parts: [swap, short, rec] };
const led = await resolveStory(duo, null, async () => ({ ...scene, id: 'p1-am-2', task: 'Де він живе?' }));
assert.deepEqual([led.parts[2].find, led.parts[2].intro, led.parts[2].quiet], ['Де він живе?', undefined, true]);
assert.ok(!(await buildPlaylist(led, {}, null))[2].segs.some((x) => x.role === 'chime' || x.role === 'intro'));
const bare = await resolveStory(duo, null, async () => null);
assert.deepEqual(bare.parts.map((x) => [x.id, x.intro]), [['p8', undefined], ['p2', 'Слухай']]);
// коротка репліка, якої не було на старті, посеред прогулянки не з'являється
assert.equal((await resolveStory(duo, bare, async () => scene)).parts.length, 2);
