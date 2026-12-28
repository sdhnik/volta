// Синхронізація прогресу з репо: progress/<дата>-<am|pm>.json через GitHub API.
// Пише лише телефон, тож файл щоразу перезаписується цілком.
// Кожна зміна прогулянки збільшує walk.rev; прогулянка з rev більшим за відправлений
// чекає в черзі й іде, коли застосунок відкривається чи ховається, після кожної частини, на паузі,
// після кінця прогулянки й після перевірки.
// Прогулянка має два файли: повний (самооцінки, повтори, результати, помилки розмови) — лише в приватному
// lexeis-data, data/volta/progress/; у публічному volta той самий файл без них (publicView).

import { loadLesson } from './data.js';
import { allWalks, getLessonSnap, getWalk } from './store.js';

const REPO = 'sdhnik/volta';
const API = `https://api.github.com/repos/${REPO}`;
export const PRIVATE_REPO = 'sdhnik/lexeis-data';
const PRIVATE_API = `https://api.github.com/repos/${PRIVATE_REPO}`;
const PRIVATE_DIR = 'data/volta/progress';
export const PRIVATE_FROM = '2026-12-26'; // раніші прогулянки вже лежать у volta повністю
const isPrivate = (date, slot) => slot !== 'off' && date >= PRIVATE_FROM;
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

async function gh(token, path, opts = {}, api = API) {
  return fetch(api + path, {
    ...opts,
    cache: 'no-store',
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      ...(opts.body ? { 'Content-Type': 'application/json' } : {}),
      ...opts.headers,
    },
  });
}

// Перевірка токена без запису: PUT з навмисно хибним sha.
// Є право на запис → GitHub відповідає 409 (sha не збігся); немає → 403/404.
async function canWrite(token, api, name) {
  const r = await gh(token, '/contents/README.md', {
    method: 'PUT',
    body: JSON.stringify({ message: 'volta: перевірка токена', content: 'eA==', sha: '0'.repeat(40) }),
  }, api);
  if (r.status === 401) throw new Error('Токен недійсний або прострочений');
  if (r.status === 403 || r.status === 404)
    throw new Error(`Токен не має права на запис у ${name}: додай репозиторій до токена, Contents → Read and write`);
  if (r.status !== 409 && r.status !== 422) throw new Error(`Не вдалося перевірити запис у ${name}: ${r.status}`);
}
export async function verifyToken(token, expires) {
  token = token.trim();
  if (!token) throw new Error('Встав токен');
  const r = await gh(token, '');
  if (r.status === 401) throw new Error('Токен недійсний або прострочений');
  if (!r.ok) throw new Error(`GitHub відповів ${r.status}`);
  await canWrite(token, API, 'volta');
  await canWrite(token, PRIVATE_API, 'lexeis-data');
  setGh({ token, expires: expires || null, ok: new Date().toISOString() });
  return true;
}
export const forgetToken = () => setGh(null);

// ---- стан синхронізації ----
// volta.sync.<дата>-<slot> = { rev, sha, at, priv: { rev, sha } }   // priv — повний файл у приватному репозиторії
// volta.syncState = { at: <остання вдала>, error: { kind: 'token'|'private'|'net'|'other', msg, at } }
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
  return allWalks().filter(({ key, date, slot, walk }) => {
    const rec = getRec(key);
    const rev = walk.rev || 0;
    return walk.started && (rev > (rec.rev || 0) || (isPrivate(date, slot) && !rec.foreign && rev > (rec.priv?.rev || 0)));
  });
}

// ---- файл прогресу ----
const LISTS = { words: 'items', review: 'items', dialogue: 'lines' };

// Активне слово: треба пригадати самому (позначка в уроці або перевірка першого вечора чи через 7 днів)
export const isActive = (part, item) => (part.type === 'words' || part.type === 'review') && (item.target === 'active' || !!part.probe);
// Скільки разів слово чи фразу повторено «назад». Це окремий сигнал, а не самооцінка: могло завадити що завгодно.
export const replays = (w, part, i) => (w?.hard || []).filter((h) => h.part === part.id && h.item === i).reduce((t, h) => t + (h.count || 1), 0);
// Три явні відповіді без жодної наперед обраної: активні слова, ті, які довелося повторити, і ті, до яких прозвучала підказка
export const asksAnswer = (w, part, item, i) => isActive(part, item) || !!w?.hinted?.[`${part.id}:${i}`] || ((part.type === 'words' || part.type === 'review') && replays(w, part, i) > 0);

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
      ...(p.media ? { media: p.media.tracks ? p.media.tracks.map((t) => t.src) : p.media.src } : {}),
      status: st?.status || 'none',
      heard: st?.heard || 0,
      // у LT «назад» позначає момент уроку (секунди)
      ...(p.type === 'lt' && back.length ? { back: back.map((h) => h.t) } : {}),
    });
    const list = p[LISTS[p.type]];
    if (!list || !heardPart(st)) continue;
    list.forEach((it, i) => {
      const n = replays(w, p, i);
      if (!n && !heardItem(st, i)) return;
      const key = `${p.id}:${i}`;
      // без явної відповіді слово лишається неперевіреним, навіть якщо його повторювали
      const a = w.checked && w.answers && asksAnswer(w, p, it, i) ? w.answers[key] || 'untested' : undefined;
      const c = !w.checked || a === 'untested' ? undefined : a ? (a === 'self' ? 'ok' : 'hard') : w.check?.[key] ? 'hard' : 'ok';
      items.push({ part: p.id, item: i, el: it.el, uk: it.uk, ...(n ? { back: n } : {}), ...(c ? { check: c } : {}), ...(a ? { answer: a } : {}) });
    });
  }
  const { exam, open } = examResults(w, lesson);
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
    device: DEVICE,
    app: BUILD,
    saved: new Date().toISOString(),
  };
}

// Публічна версія файлу: що й коли прослухано, без самооцінок, повторів, результатів і помилок
export function publicView(body) {
  const { date, slot, app, saved, device } = body;
  if (slot === 'talk') return { date, slot, opened: body.opened, private: true, app, saved };
  if (slot === 'desk') {
    const { kind, title, started, ended, checked } = body;
    return { date, slot, kind, title, started, ended, checked, private: true, device, app, saved };
  }
  const { exam, open, ...rest } = body;
  return {
    ...rest,
    private: true,
    parts: body.parts.map(({ back, ...p }) => p),
    items: body.items.map(({ part, item, el, uk }) => ({ part, item, el, uk })),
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
async function remoteFile(token, path, api = API) {
  const r = await gh(token, `/contents/${path}?ref=main`, {}, api);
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

// Повний файл у приватний репозиторій. Немає доступу — кидаємо помилку, і відповіді чекають на телефоні.
async function pushPrivate(key, rev, body, token, keepalive) {
  const path = `${PRIVATE_DIR}/${key}.json`;
  const have = getRec(key).priv;
  const put = (sha) =>
    gh(token, `/contents/${path}`, {
      method: 'PUT',
      keepalive,
      body: JSON.stringify({ message: `volta: ${key}`, content: b64(JSON.stringify(body, null, 1) + '\n'), branch: 'main', ...(sha ? { sha } : {}) }),
    }, PRIVATE_API);
  let sha = have?.sha;
  if (!sha) sha = (await remoteFile(token, path, PRIVATE_API))?.sha;
  let r = await put(sha);
  // 409 буває й тоді, коли в репозиторій саме пише щось інше: свіжий sha і ще раз
  for (let n = 0; n < 2 && (r.status === 409 || r.status === 422); n++) r = await put((await remoteFile(token, path, PRIVATE_API))?.sha);
  if (r.status === 403 || r.status === 404) {
    const e = new Error('Токен не має доступу до приватного lexeis-data');
    e.kind = 'private';
    throw e;
  }
  if (!r.ok) throw httpError(r);
  const res = await r.json();
  setRec(key, { ...getRec(key), priv: { rev, sha: res.content?.sha } });
}

async function pushOne({ key, date, slot }, token, keepalive) {
  const w = getWalk(date, slot);
  const rev = w.rev || 0;
  // урок, з яким почато прогулянку (копія на телефоні), а не переписаний пізніше
  const lesson = slot === 'off' || slot === 'talk' || slot === 'desk' ? null : getLessonSnap(date, slot) || (await loadLesson(w.source || date, slot));
  const full = buildProgress(date, slot, w, lesson);
  const secret = isPrivate(date, slot);
  const body = secret ? publicView(full) : full;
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
  // спершу приватний файл; якщо доступу немає, публічний усе одно йде: з нього Claude знає, що прогулянка була
  let failed = null;
  if (secret && rev > (rec.priv?.rev || 0)) {
    try {
      await pushPrivate(key, rev, full, token, keepalive);
    } catch (e) {
      failed = e;
    }
  }
  if (secret && rev <= (rec.rev || 0)) {
    if (failed) throw failed;
    return;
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
  setRec(key, { ...(getRec(key).priv ? { priv: getRec(key).priv } : {}), rev, sha: res.content?.sha, at: new Date().toISOString() });
  if (failed) throw failed;
}

// Файл із приватного репозиторію або null (немає токена, доступу, мережі чи файлу)
export async function readPrivate(path) {
  const { token } = getGh();
  if (!token) return null;
  try {
    const r = await gh(token, `/contents/${path}?ref=main`, { signal: AbortSignal.timeout(8000), headers: { Accept: 'application/vnd.github.raw+json' } }, PRIVATE_API);
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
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
      let failed = null;
      for (const item of list) {
        try {
          if ((await pushOne(item, token, keepalive)) === 'foreign') other++;
        } catch (e) {
          if (e.kind !== 'private') throw e;
          failed = e; // публічна частина решти прогулянок не чекає на доступ
        }
      }
      if (failed) throw failed;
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
