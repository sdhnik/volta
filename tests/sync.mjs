// Синхронізація у два репозиторії (site/src/sync.js) на підставному GitHub. Викликає tests/test_vocab.py.
import assert from 'node:assert/strict';

const store = new Map();
globalThis.localStorage = {
  getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k),
  key: (i) => [...store.keys()][i] ?? null, get length() { return store.size; },
};
globalThis.location = new URL('https://example.com/volta/');
globalThis.window ??= { addEventListener() {} };
globalThis.document ??= { addEventListener() {} };
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true }, configurable: true });
console.warn = () => {};

const files = new Map(); // "<репо>/<шлях>" → { sha, data }
let access = true;
let conflict = 0;
let n = 0;
globalThis.fetch = async (url, opts = {}) => {
  const [, repo, path] = String(url).match(/repos\/sdhnik\/([^/]+)\/contents\/([^?]+)/);
  const res = (status, body = {}) => ({ status, ok: status < 300, json: async () => body });
  if (repo === 'lexeis-data' && !access) return res(404);
  const key = `${repo}/${path}`;
  const f = files.get(key);
  if (opts.method !== 'PUT') return f ? res(200, { sha: f.sha, content: Buffer.from(JSON.stringify(f.data)).toString('base64') }) : res(404);
  const b = JSON.parse(opts.body);
  if (repo === 'lexeis-data' && conflict-- > 0) return res(409);
  if ((f?.sha ?? undefined) !== b.sha) return res(f ? 409 : 422);
  files.set(key, { sha: `s${++n}`, data: JSON.parse(Buffer.from(b.content, 'base64').toString()) });
  return res(200, { content: { sha: `s${n}` } });
};

const { pending, syncNow, syncState } = await import('../site/src/sync.js');
const { saveLessonSnap, updateWalk } = await import('../site/src/store.js');
store.set('volta.gh', JSON.stringify({ token: 't' }));
const lesson = { parts: [{ id: 'p1', type: 'review', probe: 'd7', items: [{ el: 'α', uk: 'а' }, { el: 'β', uk: 'б' }] }, { id: 'p2', type: 'lt', lt: { lesson: 1 } }] };
const walk = (date, fn = () => {}) => {
  saveLessonSnap(date, 'am', lesson);
  updateWalk(date, 'am', (w) => {
    Object.assign(w, { started: `${date}T07:00:00Z`, finished: 'x', checked: 'x', check: { 'p1:1': {} }, answers: { 'p1:0': 'self', 'p1:1': 'miss' }, exam: {},
      hard: [{ part: 'p1', item: 0 }, { part: 'p2', t: 40 }], parts: { p1: { status: 'done', heard: 60 }, p2: { status: 'done', heard: 90 } } });
    fn(w);
  });
};
const pub = (k) => files.get(`volta/progress/${k}.json`)?.data;
const priv = (k) => files.get(`lexeis-data/data/volta/progress/${k}.json`)?.data;
const secret = /"(back|check|answer|answers|exam|open|errors|doubts|words|right|wrong|score|good|next|topic)":/;

// доступ є: повний файл приватний, публічний без відповідей
walk('2026-12-28');
await syncNow();
assert.equal(pending().length, 0);
assert.deepEqual(priv('2026-12-28-am').items.map((i) => [i.el, i.check, i.answer, i.back]), [['α', 'ok', 'self', 1], ['β', 'hard', 'miss', undefined]]);
assert.ok(!secret.test(JSON.stringify(pub('2026-12-28-am'))), JSON.stringify(pub('2026-12-28-am')));
assert.equal(pub('2026-12-28-am').parts[0].status, 'done');

// нічого не змінилося: нових записів немає; змінилася відповідь і приватний репозиторій саме зайнятий
let before = n;
await syncNow();
assert.equal(n, before);
conflict = 1;
walk('2026-12-28', (w) => (w.answers['p1:1'] = 'hint'));
await syncNow();
assert.equal(priv('2026-12-28-am').items[1].answer, 'hint');
assert.equal(pending().length, 0);

// доступу немає: публічні файли обох прогулянок ідуть, відповіді чекають, а назовні їх не видно
access = false;
walk('2026-12-29');
walk('2026-12-30');
await syncNow();
assert.equal(syncState().error.kind, 'private');
assert.deepEqual(pending().map((x) => x.key), ['2026-12-29-am', '2026-12-30-am']);
assert.ok(pub('2026-12-29-am').private && pub('2026-12-30-am').private && !secret.test(JSON.stringify(pub('2026-12-30-am'))));
before = n;
await syncNow();
assert.equal(n, before); // публічне вдруге не пишемо

// доступ додали: відповіді дійшли самі
access = true;
await syncNow();
assert.equal(pending().length, 0);
assert.equal(syncState().error, null);
assert.equal(priv('2026-12-30-am').items[0].answer, 'self');

// розмова й робота за столом: помилки й результати лише приватно; вихідний потрібен календарю, він публічний
updateWalk('2026-12-26', 'talk', (w) => Object.assign(w, { started: 'x', opened: 'x', summary: { topic: 'т', errors: [{ right: 'Μένω', why: 'ч' }], words: [{ el: 'α' }] } }));
updateWalk('2027-01-10', 'desk', (w) => Object.assign(w, { started: 'x', checked: 'x', answers: { a: 1 }, result: { total: 5, right: 4, wrong: 1 } }));
updateWalk('2026-12-31', 'off', (w) => Object.assign(w, { started: 'x', off: true }));
await syncNow();
assert.equal(priv('2026-12-26-talk').errors.length, 1);
assert.equal(priv('2027-01-10-desk').right, 4);
assert.ok(!secret.test(JSON.stringify([pub('2026-12-26-talk'), pub('2027-01-10-desk')])));
assert.equal(pub('2026-12-31-off').off, true);
assert.equal(priv('2026-12-31-off'), undefined);

// інша прогулянка на іншому пристрої: поступаємось і приватного файлу не чіпаємо
files.set('volta/progress/2027-01-05-am.json', { sha: 'z', data: { started: 'x', device: 'other', parts: [{ heard: 900, status: 'done' }] } });
walk('2027-01-05');
await syncNow();
assert.equal(priv('2027-01-05-am'), undefined);
assert.equal(pending().length, 0);
