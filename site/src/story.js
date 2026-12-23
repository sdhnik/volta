// Аудіоісторія «Η Σκιά»: необов'язкова, живе окремо від прогулянок (#/story). У уроки, прогрес, картки й статистику не потрапляє.
// Усе лежить у приватному volta-media, бо цей репозиторій публічний:
//   story/episodes.json     { "episodes": [{ "id": "s01", "date": "2027-01-02", "title"? }] }, лише готові серії, по порядку
//   story/audio/<id>.json   { id, ok, file, duration, cues?: [{ start, end, answer_start, answer_end, kind, el, uk, answer, dir }] }
// Скільки серій попереду, застосунок не знає й не показує.

import { isCached, mediaUrl } from './offline.js';
import { getGh } from './sync.js';

const ID = /^[a-z0-9-]+$/;
const POS = 'volta.story';

// file — шлях від кореня volta-media або лише ім'я
export const sceneAudio = (scene) => mediaUrl(scene.file.includes('/') ? scene.file : `story/audio/${scene.file}`);

async function privateJson(path) {
  const { token } = getGh();
  if (!token) return null;
  const url = mediaUrl(path);
  const cache = await caches.open('volta-data');
  try {
    const r = await fetch(url, {
      cache: 'no-store',
      signal: AbortSignal.timeout(8000),
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github.raw' },
    });
    if (r.status === 404) {
      await cache.delete(url);
      return null;
    }
    if (!r.ok) throw new Error(r.status);
    await cache.put(url, r.clone());
    return await r.json();
  } catch (e) {
    const hit = await cache.match(url);
    return hit ? hit.json() : null;
  }
}

// Опис серії, яку можна грати просто зараз, або null
export async function loadScene(id) {
  if (!ID.test(id || '')) return null;
  const s = await privateJson(`story/audio/${id}.json`);
  if (!s?.ok || !s.file || !s.duration) return null;
  if (!navigator.onLine && !(await isCached(sceneAudio(s)))) return null;
  return s;
}

// Серії, які вже вийшли на цю дату
export const released = (index, today) =>
  (index?.episodes || []).filter((e) => ID.test(e.id || '') && (!e.date || e.date <= today)).map((e, i) => ({ id: e.id, name: `Серія ${i + 1}`, title: e.title || '' })).map((e) => (e.title === e.name ? { ...e, title: '' } : e));

export const loadEpisodes = async (today) => released(await privateJson('story/episodes.json'), today);

// ---- місце, де спинився: лише на цьому телефоні, у репо не йде ----
export function storyPos() {
  try {
    return JSON.parse(localStorage.getItem(POS)) || {};
  } catch {
    return {};
  }
}
export function saveStoryPos(id, patch) {
  const all = storyPos();
  all[id] = { ...all[id], ...patch };
  localStorage.setItem(POS, JSON.stringify(all));
}

// ---- запитання всередині серії ----
// Номер запитання, яке звучить зараз або щойно закінчилося («назад» за кілька секунд після зразка стосується його)
const AFTER = 6;
export function cueAt(scene, t) {
  let found = -1;
  (scene?.cues || []).forEach((c, i) => {
    if (t >= c.start && t < c.end + AFTER) found = i;
  });
  return found;
}
export const asked = (cue) => ['question', 'recall', 'find'].includes(cue.kind);
export const cueText = (c) => (c.kind === 'recall' && c.dir === 'el-uk' ? { ask: c.el, reply: c.uk } : c.kind === 'recall' ? { ask: c.uk, reply: c.el } : { ask: c.el || c.uk, reply: c.answer || c.uk });
