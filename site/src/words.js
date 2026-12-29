// «Слова»: словник усього, що вже вивчаємо. Джерело — картки ядра (data.js, loadCards) і слова з сьогоднішніх уроків,
// які вже прозвучали, але в картки потраплять лише вночі. Це вільна практика: рівні, дати й черга від неї не змінюються.
import { cardId, WORD_VOICE } from './data.js';
import { heardItem, heardPart } from './sync.js';
import { partStatus } from './store.js';

const NEW_DAYS = 7;
export const ROUND = 10; // слів за один підхід

// Без наголосів і великих літер: «επωνυμο» знаходить «το επώνυμο»; кінцева ς = σ
export const fold = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300\u0301\u0308\u0342\u0345]/g, '').normalize('NFC').replace(/ς/g, 'σ').replace(/[ʼ’`]/g, "'");

// Слова, які сьогодні ще чекають перевірки через сім днів: відповідь до неї показувати не можна
export function lockedWords(sessions) {
  const out = new Set();
  for (const s of Object.values(sessions || {}))
    for (const p of s.lesson?.parts || [])
      if (p.probe === 'd7' && partStatus(s.walk, p) !== 'done') for (const i of p.items || []) out.add(i.el);
  return out;
}

export function buildWords(cards, sessions = {}) {
  const locked = lockedWords(sessions);
  const map = new Map();
  for (const [el, c] of Object.entries(cards?.cards || {})) map.set(el, { ...c, el });
  for (const s of Object.values(sessions))
    for (const p of s.lesson?.parts || []) {
      const st = s.walk?.parts?.[p.id];
      if (p.type !== 'words' || !heardPart(st)) continue;
      (p.items || []).forEach((i, n) => {
        if (heardItem(st, n) && !map.has(i.el)) map.set(i.el, { el: i.el, uk: i.uk, kind: 'word', added: s.date, level: 0, hard: 0 });
      });
    }
  return [...map.values()]
    .map((w) => ({ ...w, locked: locked.has(w.el) }))
    .sort((a, b) => (a.added === b.added ? 0 : a.added < b.added ? 1 : -1)); // нові вгорі, у межах дня порядок уроку
}

export const FILTERS = [
  ['words', 'Слова', (w) => w.kind === 'word'],
  ['hard', 'Важкі', (w) => w.kind === 'word' && !w.learned && !w.level && w.hard > 0],
  ['new', 'Нові', (w, from) => w.kind === 'word' && w.added >= from],
  ['phrases', 'Фрази', (w) => w.kind !== 'word'],
];

const minusDays = (iso, n) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
};

export function pick(list, filter, query, today) {
  const q = fold(query).trim();
  const from = minusDays(today, NEW_DAYS - 1);
  // пошук іде по всьому словнику, а не лише по вибраній групі
  if (q) return list.filter((w) => (!w.locked && fold(w.el).includes(q)) || fold(w.uk).includes(q));
  const test = FILTERS.find(([id]) => id === filter)[2];
  return list.filter((w) => test(w, from));
}

// Підхід: до десяти слів, слабші першими, у межах рівня навмання; done — уже згадані в цій практиці
export function round(list, done = new Set(), rnd = Math.random) {
  return list
    .filter((w) => !w.locked && !done.has(w.el))
    .map((w) => [w.learned ? 9 : w.level || 0, rnd(), w])
    .sort((a, b) => a[0] - b[0] || a[1] - b[1])
    .slice(0, ROUND)
    .map((x) => x[2]);
}

// Озвучка вже є в каталозі уроків: слово читає WORD_VOICE, репліку — голос її персонажа
const VOICES = [WORD_VOICE, 'f', 'f2', 'f3', 'm2', 'm3', 'm4'];
export async function wordAudio(el, index) {
  for (const speed of ['normal', 'slow'])
    for (const v of VOICES) {
      const e = index?.[await cardId(v, speed, el)];
      if (e) return `./audio/cards/${e.file}`;
    }
  return null;
}
export async function withAudio(list, index) {
  return Promise.all(list.map(async (w) => ({ ...w, src: await wordAudio(w.el, index) })));
}

export const plural = (n, one, few, many) => (n % 10 === 1 && n % 100 !== 11 ? one : [2, 3, 4].includes(n % 10) && ![12, 13, 14].includes(n % 100) ? few : many);
