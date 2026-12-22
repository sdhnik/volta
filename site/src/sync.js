// Синхронізація прогресу з репо: progress/<дата>-<am|pm>.json через GitHub API.
// Пише лише телефон, тож файл щоразу перезаписується цілком.
// Кожна зміна прогулянки збільшує walk.rev; прогулянка з rev більшим за відправлений
// чекає в черзі й іде, коли застосунок відкривається чи ховається, після кожної частини, на паузі,
// після кінця прогулянки й після перевірки.

import { loadLesson } from './data.js';
import { allWalks, getLessonSnap, getWalk } from './store.js';

const REPO = 'sdhnik/volta';
const API = `https://api.github.com/repos/${REPO}`;
const BUILD = typeof __BUILD__ !== 'undefined' ? __BUILD__ : 'dev';

// Ідентифікатор пристрою: прогулянку, яку вже пише інший пристрій (телефон), цей не перезаписує
const DEVICE = (() => {
  try {
    let d = localStorage.getItem('volta.device');
    if (!d) localStorage.setItem('volta.device', (d = Math.random().toString(36).slice(2, 10)));
    return d;
  } catch {
    return 'unknown';
  }
})();

// ---- токен ----
// volta.gh = { token, expires: 'YYYY-MM-DD' | null, ok: <час перевірки> }
export function getGh() {
  try {
    return JSON.parse(localStorage.getItem('volta.gh')) || {};
  } catch {
    return {};
  }
}
function setGh(v) {
  if (v) localStorage.setItem('volta.gh', JSON.stringify(v));
  else localStorage.removeItem('volta.gh');
  emit();
}
export const hasToken = () => !!getGh().token;

export function tokenDaysLeft() {
  const e = getGh().expires;
  if (!e) return null;
  return Math.ceil((new Date(`${e}T23:59:59`) - new Date()) / 86400000);
}

async function gh(token, path, opts = {}) {
  return fetch(API + path, {
    ...opts,
    cache: 'no-store',
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
    },
  });
}

// Перевірка токена без запису: PUT з навмисно хибним sha.
// Є право на запис → GitHub відповідає 409 (sha не збігся); немає → 403/404.
export async function verifyToken(token, expires) {
  token = token.trim();
  if (!token) throw new Error('Встав токен');
  let r = await gh(token, '');
  if (r.status === 401) throw new Error('Токен недійсний або прострочений');
  if (!r.ok) throw new Error(`GitHub відповів ${r.status}`);
  r = await gh(token, '/contents/README.md', {
    method: 'PUT',
    body: JSON.stringify({ message: 'volta: перевірка токена', content: 'eA==', sha: '0'.repeat(40) }),
  });
  if (r.status === 401) throw new Error('Токен недійсний або прострочений');
  if (r.status === 403 || r.status === 404)
    throw new Error('Токен не має права на запис у volta: потрібен Contents → Read and write');
  if (r.status !== 409 && r.status !== 422) throw new Error(`Не вдалося перевірити запис: ${r.status}`);
  setGh({ token, expires: expires || null, ok: new Date().toISOString() });
  return true;
}
export const forgetToken = () => setGh(null);

// ---- стан синхронізації ----
// volta.sync.<дата>-<slot> = { rev, sha, at }
// volta.syncState = { at: <остання вдала>, error: { kind: 'token'|'net'|'other', msg, at } }
const recKey = (key) => `volta.sync.${key}`;
const getRec = (key) => {
  try {
    return JSON.parse(localStorage.getItem(recKey(key))) || {};
  } catch {
    return {};
  }
};
const setRec = (key, v) => localStorage.setItem(recKey(key), JSON.stringify(v));

export function syncState() {
  try {
    return JSON.parse(localStorage.getItem('volta.syncState')) || {};
  } catch {
    return {};
  }
}
function setState(patch) {
  localStorage.setItem('volta.syncState', JSON.stringify({ ...syncState(), ...patch }));
  emit();
}

const listeners = new Set();
export function onSync(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
function emit() {
  listeners.forEach((l) => l());
}

// Прогулянки, які ще не дійшли до репо. Порожні (не початі) не рахуються.
export function pending() {
  return allWalks().filter(({ key, walk }) => walk.started && (walk.rev || 0) > (getRec(key).rev || 0));
}

// ---- файл прогресу ----
const LISTS = { words: 'items', review: 'items', dialogue: 'lines' };

export function buildProgress(date, slot, w, lesson) {
  if (slot === 'off') return { date, slot, off: !!w.off, changed: w.changed || null, app: BUILD, saved: new Date().toISOString() };
  if (slot === 'talk') return buildTalk(date, w);
  if (slot === 'desk') return buildDesk(date, w);
  const parts = [];
  const items = [];
  for (const p of lesson?.parts || []) {
    const st = w.parts?.[p.id];
    const back = (w.hard || []).filter((h) => h.part === p.id);
    parts.push({
      id: p.id,
      type: p.type,
      ...(p.bonus ? { bonus: true } : {}),
      ...(p.lt ? { lt: p.lt.lesson } : {}),
      ...(p.podcast ? { podcast: `${p.podcast.source}:${p.podcast.n}` } : {}),
      ...(p.story ? { story: p.story.id } : {}),
      ...(p.instead_of ? { instead_of: p.instead_of } : {}),
      ...(p.media ? { media: p.media.tracks ? p.media.tracks.map((t) => t.src) : p.media.src } : {}),
      status: st?.status || 'none',
      heard: st?.heard || 0,
      // у LT «назад» позначає момент уроку (секунди)
      ...(p.type === 'lt' && back.length ? { back: back.map((h) => h.t) } : {}),
    });
    const list = p[LISTS[p.type]];
    if (!list || !heardPart(st)) continue;
    list.forEach((it, i) => {
      const n = back.filter((h) => h.item === i).reduce((t, h) => t + (h.count || 1), 0);
      if (!n && !heardItem(st, i)) return;
      const c = w.checked ? (w.check?.[`${p.id}:${i}`] ? 'hard' : 'ok') : undefined;
      items.push({ part: p.id, item: i, el: it.el, uk: it.uk, ...(n ? { back: n } : {}), ...(c ? { check: c } : {}) });
    });
  }
  const { exam, open } = examResults(w, lesson);
  const asks = askResults(w, lesson);
  return {
    date,
    slot,
    lesson: w.source || date,
    title: w.lesson || lesson?.title,
    started: w.started || null,
    finished: w.finished || null,
    ended: w.ended || null,
    checked: w.checked || null,
    parts,
    items,
    ...(exam.length ? { exam } : {}),
    ...(open.length ? { open } : {}),
    ...(asks.length ? { asks } : {}),
    device: DEVICE,
    app: BUILD,
    saved: new Date().toISOString(),
  };
}

// Результати завдань іспиту й непідготовлених запитань з перевірки після прогулянки (лише якщо перевірку зроблено).
// Не картки: tools/cards.py їх не читає, їх читає tools/report.py (діагностики, перегляд програми).
export function examResults(w, lesson) {
  const exam = [];
  const open = [];
  if (!w.checked) return { exam, open };
  const miss = w.exam || {};
  for (const p of lesson?.parts || []) {
    const st = w.parts?.[p.id];
    if (!heardPart(st)) continue;
    if (p.type === 'exam') {
      const heard = (p.items || []).map((_, i) => i).filter((i) => heardItem(st, i));
      if (!heard.length) continue;
      const wrong = heard.filter((i) => miss[`${p.id}:${i}`]);
      exam.push({ part: p.id, task: p.task, ...(p.diagnostic ? { diagnostic: p.diagnostic } : {}), ...(p.check ? { check: p.check } : {}), items: (p.items || []).length, heard: heard.length, right: heard.length - wrong.length, wrong });
    }
    if (p.type === 'questions')
      (p.items || []).forEach((it, i) => {
        if (it.open && heardItem(st, i)) open.push({ part: p.id, item: i, el: it.el, ok: !miss[`${p.id}:${i}`], ...(p.diagnostic ? { diagnostic: p.diagnostic } : {}) });
      });
  }
  return { exam, open };
}

// Запитання й пригадування, на які відповідаєш уголос: у сценах серіалу (part.scene.cues) і в частинах questions.
// Не картки: з них tools/practice.py рахує складність цілих конструкцій і спроби пригадати важкі слова.
// check є лише після перевірки: саме прослуховування нічого не доводить.
export function askItems(part) {
  if (part.type === 'story') return (part.scene?.cues || []).map((c, i) => ({ ...c, i })).filter((c) => ['question', 'recall', 'find'].includes(c.kind));
  if (part.type === 'questions') return (part.items || []).map((q, i) => ({ i, kind: 'question', el: q.el, uk: q.uk, open: q.open })).filter((q) => !q.open);
  return [];
}
// Оцінювати запитання просимо лише в уроках із серіалом
export const asksChecked = (lesson) => !!lesson?.parts?.some((p) => p.type === 'story' || p.instead_of);

export function askResults(w, lesson) {
  const out = [];
  const graded = !!w.checked && asksChecked(lesson);
  for (const p of lesson?.parts || []) {
    const st = w.parts?.[p.id];
    if (!heardPart(st)) continue;
    for (const q of askItems(p)) {
      const n = (w.hard || []).filter((h) => h.part === p.id && h.item === q.i).reduce((t, h) => t + (h.count || 1), 0);
      if (!n && !heardItem(st, q.i)) continue;
      out.push({
        part: p.id,
        item: q.i,
        kind: q.kind,
        ...(p.story ? { story: p.story.id } : {}),
        ...(q.key ? { key: q.key } : {}),
        ...(q.level ? { level: q.level } : {}),
        ...(q.dir ? { dir: q.dir } : {}),
        ...(q.hint !== undefined ? { hint: q.hint } : {}),
        el: q.el,
        uk: q.uk,
        ...(n ? { back: n } : {}),
        ...(graded ? { check: w.ask?.[`${p.id}:${q.i}`] ? 'hard' : 'ok' } : {}),
      });
    }
  }
  return out;
}

// Поля розмови зі сторінки «Volta: розмова»; так само пише tools/talk.py, progress(): тримай однаковими
const talkExtra = (s) => ({
  kind: s.kind,
  hard_words: s.hard_words || [],
  constructions: s.constructions || [],
  asks: (s.keys || []).map((key) => ({ kind: 'question', key, check: 'hard' })),
  got: s.got || [],
  missed: s.missed || [],
  unclear: s.unclear || 0,
  help: s.help || {},
  seconds: s.seconds || 0,
  turns: s.turns || 0,
});

// Розмова з Claude: розібраний підсумок; tools/cards.py робить картки з errors і doubts з mine: true
function buildTalk(date, w) {
  const s = w.summary || {};
  const mine = new Set(w.mine || []);
  return {
    date,
    slot: 'talk',
    topic: s.topic || w.topic || null,
    score: s.scoreN || null,
    parts: s.partsN || null,
    ...(s.recovery ? { recovery: s.recovery } : {}),
    errors: s.errors || [],
    doubts: (s.doubts || []).map((d, i) => ({ ...d, mine: mine.has(i) })),
    words: s.words || [],
    good: s.good || [],
    next: s.next || [],
    ...(s.kind ? talkExtra(s) : {}),
    opened: w.opened || null,
    // сирий текст розмови лишається на телефоні: репо публічне
    app: BUILD,
    saved: new Date().toISOString(),
  };
}

// «За столом»: відповіді й результат (після «Перевірити»). Не картки: tools/cards.py їх не читає, читає tools/report.py.
export function buildDesk(date, w) {
  return {
    date,
    slot: 'desk',
    kind: w.kind || 'pictures',
    title: w.title || null,
    started: w.started || null,
    ended: w.ended || null,
    checked: w.checked || null,
    answers: w.answers || {},
    ...(w.result ? { items: w.result.total, right: w.result.right, wrong: w.result.wrong } : {}),
    device: DEVICE,
    app: BUILD,
    saved: new Date().toISOString(),
  };
}

// частину чули, якщо вона пройдена або в ній є прослухані секунди
export const heardPart = (st) => !!st && (st.status === 'done' || st.status === 'partial' || st.heard > 5);
// слово чи репліку чули: частина пройдена до кінця або ти дійшов до цього елемента
// (старі записи без reached рахуються як раніше — уся частина)
export const heardItem = (st, i) => !!st && (st.status === 'done' || (st.reached !== undefined ? i <= st.reached : heardPart(st)));

const b64 = (str) => {
  const bytes = new TextEncoder().encode(str);
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
};

// Файл прогресу в репо: { sha, data } або null, якщо його немає
async function remoteFile(token, path) {
  const r = await gh(token, `/contents/${path}?ref=main`);
  if (r.status === 404) return null;
  if (!r.ok) throw httpError(r);
  const j = await r.json();
  let data = null;
  try {
    const bin = atob((j.content || '').replace(/\n/g, ''));
    data = JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0))));
  } catch {}
  return { sha: j.sha, data };
}

// Скільки прослухано: секунди в частинах + хвилина за кожну пройдену частину
const listened = (p) => (p?.parts || []).reduce((t, x) => t + (x.heard || 0) + (x.status === 'done' ? 60 : 0), 0);

// Прогулянку в репо записав інший пристрій, і там прослухано не менше, ніж тут: поступаємось.
// Якщо тут прослухано більше (телефон після випадкового Play на компʼютері), перезаписуємо.
// Старі файли без device вважаємо своїми.
const foreign = (f, slot, body) =>
  (slot === 'am' || slot === 'pm') && !!f?.data?.device && f.data.device !== DEVICE && !!f.data.started && listened(f.data) >= listened(body);

function httpError(r) {
  const e = new Error(`GitHub ${r.status}`);
  e.kind = r.status === 401 || r.status === 403 ? 'token' : 'other';
  return e;
}

async function pushOne({ key, date, slot }, token, keepalive) {
  const w = getWalk(date, slot);
  const rev = w.rev || 0;
  // урок, з яким почато прогулянку (копія на телефоні), а не переписаний пізніше
  const lesson = slot === 'off' || slot === 'talk' || slot === 'desk' ? null : getLessonSnap(date, slot) || (await loadLesson(w.source || date, slot));
  const body = buildProgress(date, slot, w, lesson);
  const path = `progress/${key}.json`;
  const rec = getRec(key);
  let sha = rec.sha;
  const skip = (f) => {
    setRec(key, { rev, sha: f.sha, at: new Date().toISOString(), foreign: f.data.device });
    return 'foreign';
  };
  if (sha === undefined || rec.foreign) {
    const f = await remoteFile(token, path);
    if (foreign(f, slot, body)) return skip(f);
    sha = f?.sha ?? null;
  }
  const put = (sha) =>
    gh(token, `/contents/${path}`, {
      method: 'PUT',
      keepalive,
      body: JSON.stringify({
        message: slot === 'off' ? `progress: ${date} ${w.off ? 'вихідний' : 'не вихідний'}` : slot === 'talk' ? `progress: ${date} розмова` : slot === 'desk' ? `progress: ${date} за столом` : `progress: ${date} ${slot}`,
        content: b64(JSON.stringify(body, null, 1) + '\n'),
        branch: 'main',
        ...(sha ? { sha } : {}),
      }),
    });
  let r = await put(sha);
  // файл змінився деінде: якщо його пише інший пристрій, не чіпаємо; інакше свіжий sha й ще раз
  if (r.status === 409 || r.status === 422) {
    const f = await remoteFile(token, path);
    if (foreign(f, slot, body)) return skip(f);
    r = await put(f?.sha);
  }
  if (!r.ok) throw httpError(r);
  const res = await r.json();
  setRec(key, { rev, sha: res.content?.sha, at: new Date().toISOString() });
}

let running = null;
let again = false;

// Відправити все, що змінилося. keepalive: застосунок ховається, запити мають пережити це.
export function syncNow({ keepalive = false } = {}) {
  if (running) {
    again = true;
    return running;
  }
  running = (async () => {
    // спершу віддаємо керування: інакше ранній return очистить running ще до присвоєння
    await null;
    try {
      const { token } = getGh();
      const list = pending();
      if (!token || !list.length) return;
      if (!navigator.onLine) return setState({ error: { kind: 'net', msg: 'Немає інтернету', at: new Date().toISOString() } });
      let other = 0;
      for (const item of list) if ((await pushOne(item, token, keepalive)) === 'foreign') other++;
      setState({
        at: new Date().toISOString(),
        error: other ? { kind: 'other', msg: 'Цю прогулянку вже записує інший пристрій, тут прогрес не відправлено', at: new Date().toISOString() } : null,
      });
    } catch (e) {
      console.warn('синхронізація', e);
      const kind = e.kind || (e instanceof TypeError ? 'net' : 'other');
      setState({ error: { kind, msg: kind === 'net' ? 'Немає звʼязку з GitHub' : e.message, at: new Date().toISOString() } });
    } finally {
      running = null;
      emit();
      if (again) {
        again = false;
        syncNow();
      }
    }
  })();
  return running;
}

let timer = null;
export function syncSoon(ms = 1500) {
  clearTimeout(timer);
  timer = setTimeout(() => syncNow(), ms);
}
