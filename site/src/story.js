// Серіал «Η Σκιά»: сцени живуть лише в приватному volta-media (story/audio/).
// Публічний урок знає тільки id сцени: { type: 'story', story: { id, duration }, instead: [звичайні частини] }.
// Опис сцени story/audio/<id>.json: { id, ok, file, duration, title?, cues: [{ start, end, answer_start, answer_end,
//   kind: question|recall|find|choice (find: що почув у записі), key, level, el, uk, answer, dir, hint }] }.
// Якщо сцени немає (не озвучена, ok не true, немає токена чи мережі), замість неї грають частини instead.

import { isCached, mediaUrl } from './offline.js';
import { getGh } from './sync.js';
import { allWalks } from './store.js';

const ID = /^[a-z0-9-]+$/;
// file — шлях від кореня volta-media або лише ім'я
export const sceneAudio = (scene) => mediaUrl(scene.file.includes('/') ? scene.file : `story/audio/${scene.file}`);
const tick = () => new Promise((r) => setTimeout(r, 0));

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

// Опис сцени, яку можна грати просто зараз, або null
export async function loadScene(id) {
  if (!ID.test(id || '')) return null;
  const s = await privateJson(`story/audio/${id}.json`);
  if (!s?.ok || !s.file || !s.duration) return null;
  if (!navigator.onLine && !(await isCached(sceneAudio(s)))) return null;
  return s;
}

// Підставляє сцени в урок. started: копія уроку, з яким уже почато прогулянку: її сцени (чи заміну) не міняємо,
// щоб індекси прогресу збігалися.
export async function resolveStory(lesson, started = null, load = loadScene) {
  if (!lesson?.parts?.some((p) => p.type === 'story')) return lesson;
  const known = (id) => started?.parts?.some((x) => (x.type === 'story' && x.story?.id === id && x.scene) || x.instead_of === id) || started?.missing?.includes(id);
  // описи беремо разом: з поганою мережею чекаємо один тайм-аут, а не по одному на сцену
  const wanted = [...new Set(lesson.parts.filter((p) => p.type === 'story').map((p) => p.story.id))].filter((id) => !known(id));
  const loaded = new Map(await Promise.all(wanted.map(async (id) => [id, await load(id)])));
  const parts = [];
  const missing = []; // коротких реплік немає чим замінювати: запам'ятовуємо, щоб посеред прогулянки вони не з'явилися
  let lead = null; // репліка перед записом: запис іде одразу за нею, без вступу Volta, а на екрані видно завдання
  for (const p of lesson.parts) {
    if (p.type !== 'story') {
      if (lead) {
        const { intro, ...rest } = p;
        parts.push({ ...rest, quiet: true, ...(lead.task ? { find: lead.task } : {}) });
      } else parts.push(p);
      lead = null;
      continue;
    }
    const { instead = [], ...rest } = p;
    const swap = () => parts.push(...instead.map(({ bonus, ...x }) => ({ ...x, ...(p.bonus ? { bonus: true } : {}), instead_of: p.story.id })));
    const before = started?.parts?.find((x) => x.type === 'story' && x.story?.id === p.story.id);
    let scene = before?.scene;
    if (scene) parts.push({ ...rest, scene });
    else if (known(p.story.id)) swap();
    else {
      scene = loaded.get(p.story.id);
      if (scene) parts.push({ ...rest, scene });
      else swap();
    }
    if (!scene && !instead.length) missing.push(p.story.id);
    lead = scene && p.quiet_next ? scene : null;
  }
  await tick();
  return { ...lesson, parts, ...(missing.length ? { missing } : {}) };
}

// ---- запитання всередині сцени ----
// Номер запитання, яке звучить зараз або щойно закінчилося («назад» за кілька секунд після зразка стосується його)
const AFTER = 6;
export function cueAt(scene, t) {
  const cues = scene?.cues || [];
  let found = -1;
  cues.forEach((c, i) => {
    if (t >= c.start && t < c.end + AFTER) found = i;
  });
  return found;
}
// Останнє запитання, яке прозвучало повністю: до нього рахуємо прогрес
export function cuesPassed(scene, t) {
  let n = -1;
  (scene?.cues || []).forEach((c, i) => {
    if (c.end <= t) n = i;
  });
  return n;
}
// Запитання, у яких є що оцінювати (вибір версії правильної відповіді не має)
export const asked = (cue) => ['question', 'recall', 'find'].includes(cue.kind);
export const cueText = (c) => (c.kind === 'recall' && c.dir === 'el-uk' ? { ask: c.el, reply: c.uk } : c.kind === 'recall' ? { ask: c.uk, reply: c.el } : { ask: c.el || c.uk, reply: c.answer || c.uk });

// ---- прослухані епізоди ----
// Показуємо лише те, що вже звучало: ні кількості, ні назв майбутніх сцен застосунок не знає.
// Епізод e01-am: сцени e01-am-1, e01-am-2…
const order = (id) => {
  const m = id.match(/^([a-z]+)(\d+)-(am|pm)-(\d+)$/);
  return m ? [m[1] === 'p' ? 0 : 1, +m[2], m[3] === 'am' ? 0 : 1, +m[4]] : [9, 0, 0, 0];
};
const cmp = (a, b) => {
  const x = order(a), y = order(b);
  for (let i = 0; i < 4; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return a < b ? -1 : a > b ? 1 : 0;
};
export function episodeName(group) {
  const m = group.match(/^([a-z]+)(\d+)-(am|pm)$/);
  if (!m) return group;
  return `${m[1] === 'p' ? 'Пролог' : 'Епізод'} ${+m[2]} · ${m[3] === 'am' ? 'ранок' : 'вечір'}`;
}
// Сцени, дослухані на цьому телефоні: { id: дата }
export function heardHere() {
  const out = {};
  for (const { date, walk } of allWalks()) {
    if (!/^\d{4}-/.test(date)) continue;
    for (const p of Object.values(walk.parts || {})) if (p.story && p.status === 'done') out[p.story] ||= date;
  }
  return out;
}
export function groupHeard(heard) {
  const groups = new Map();
  for (const id of Object.keys(heard).filter((x) => ID.test(x)).sort(cmp)) {
    const g = id.replace(/-\d+$/, '');
    if (!groups.has(g)) groups.set(g, { id: g, name: episodeName(g), date: heard[id], scenes: [] });
    groups.get(g).scenes.push(id);
  }
  return [...groups.values()];
}
// story/heard.json веде щоденний запуск за прогресом у репо: на новому телефоні список не зникне
export async function loadHeard() {
  const remote = (await privateJson('story/heard.json')) || {};
  return groupHeard({ ...(remote.heard || {}), ...heardHere() });
}
