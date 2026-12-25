// Дані з репо: уроки, каталог озвучки, список уроків LT.
// Усі шляхи відносні до сайту (sdhnik.github.io/volta/).

import { readPrivate } from './sync.js';

export const WORD_VOICE = 'm'; // як у tools/tts.py: слова читає Nestoras

// Дані беремо з мережі, а копію кладемо в кеш: без мережі віддаємо останню копію.
const json = async (url, opts) => {
  const key = new URL(url, location.href).pathname;
  const cache = await caches.open('volta-data');
  try {
    // ледь жива мережа (ліфт, перехід з Wi-Fi на мобільний): за 8 с беремо копію з кешу (Play чекає лише 3,5 с, див. engine.waitRefresh)
    const r = await fetch(url, { ...opts, signal: AbortSignal.timeout(8000) });
    if (r.status === 404) {
      cache.delete(key);
      throw new Error(`${url}: 404`);
    }
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    await cache.put(key, r.clone());
    return r.json();
  } catch (e) {
    const hit = !String(e.message).endsWith('404') && (await cache.match(key));
    if (hit) return hit.json();
    throw e;
  }
};

export const loadLesson = (date, slot) =>
  json(`./lessons/${date}/${slot}.json`, { cache: 'no-cache' }).catch(() => null);
export const loadLessonIndex = () =>
  json('./lessons/index.json', { cache: 'no-cache' }).catch(() => ({ days: {} }));
export const loadAudioIndex = () => json('./audio/index.json', { cache: 'no-cache' }).catch(() => ({}));
export const loadLT = () => json('./sources/lt-greek.json').catch(() => null);
export const loadProgram = () => json('./program.json', { cache: 'no-cache' }).catch(() => null);
export const loadTalk = (date) =>
  json(`./lessons/${date}/talk.json`, { cache: 'no-cache' }).catch(() => null);
export const loadDesk = (date) =>
  json(`./lessons/${date}/desk.json`, { cache: 'no-cache' }).catch(() => null);
export const loadTalkRules = () =>
  fetch('./sources/talk-rules.txt', { cache: 'no-cache' }).then((r) => (r.ok ? r.text() : '')).catch(() => '');
// Стан карток складає щодня приватне ядро. Копія лишається на телефоні; без доступу — старий публічний файл.
export async function loadCards() {
  const fresh = await readPrivate('derived/volta-cards.json');
  if (fresh?.cards) {
    try {
      localStorage.setItem('volta.cards', JSON.stringify(fresh));
    } catch {}
    return fresh;
  }
  try {
    const kept = JSON.parse(localStorage.getItem('volta.cards'));
    if (kept?.cards) return kept;
  } catch {}
  return json('./state/cards.json', { cache: 'no-cache' }).catch(() => null);
}

// Ідентифікатор фрази, як у tools/tts.py: sha1("<голос>|<темп>|<текст>")[:16]
const idCache = new Map();
export async function cardId(voice, speed, text) {
  const key = `${voice}|${speed}|${text}`;
  if (idCache.has(key)) return idCache.get(key);
  const buf = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(key));
  const id = [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
  idCache.set(key, id);
  return id;
}

// ---- Language Transfer ----
// Аудіо не лежить у репо: плеєр бере його з сервера LT через їхні метадані курсу.
let ltMetaPromise = null;
export function ltAudioUrl(lt, n) {
  if (!lt) return Promise.resolve(null);
  if (!ltMetaPromise) {
    ltMetaPromise = fetchLtMeta(lt).catch((e) => {
      ltMetaPromise = null;
      throw e;
    });
  }
  return ltMetaPromise.then((meta) => {
    const lessons = meta.lessons || meta.course?.lessons || [];
    const lesson = lessons[n - 1];
    const v = lesson?.variants;
    const obj = v?.lq?.object || (Array.isArray(v) ? v.find((x) => x.quality === 'lq')?.object : null);
    return obj ? `${lt.casBaseURL}/${obj}` : null;
  });
}

async function fetchLtMeta(lt) {
  // Метадані бережемо в кеші: без них офлайн не знайти файл уроку.
  const url = `${lt.casBaseURL}/${lt.meta_object}`;
  const cache = await caches.open('volta-data');
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(r.status);
    await cache.put(url, r.clone());
    return r.json();
  } catch (e) {
    const hit = await cache.match(url);
    if (hit) return hit.json();
    // метадані змінилися: шукаємо новий об'єкт через індекс курсів
    const index = await json(lt.index);
    const course = (index.courses || []).find((c) => c.id === lt.course);
    if (!course?.meta?.object) throw e;
    const r = await fetch(`${lt.casBaseURL}/${course.meta.object}`);
    await cache.put(url, r.clone());
    return r.json();
  }
}

// ---- Дати ----
export const pad = (n) => String(n).padStart(2, '0');
export const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export function fmtTime(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  return `${Math.floor(sec / 60)}:${pad(sec % 60)}`;
}
export const fmtMin = (sec) => Math.max(1, Math.round((sec || 0) / 60));

const GENDER = { 'ο ': 'чоловічий рід', 'η ': 'жіночий рід', 'το ': 'середній рід', 'οι ': 'множина', 'τα ': 'множина' };
export function gender(el) {
  const k = Object.keys(GENDER).find((a) => el.toLowerCase().startsWith(a));
  return k ? GENDER[k] : null;
}
