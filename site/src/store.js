// Стан прогулянок на телефоні (localStorage). Етап 4 відправлятиме його в progress/<дата>-<am|pm>.json.
//
// volta.walk.<дата>-<am|pm> = {
//   date, slot, lesson: <назва>, started, finished,
//   parts: { <part id>: { status: 'done'|'skipped'|'partial', heard: <секунди> } },
//   hard: [{ part, item, el, uk, at }],   // «назад» або «Важко»
//   position: { part, seg, t }            // щоб продовжити з того ж місця
// }

const KEY = (date, slot) => `volta.walk.${date}-${slot}`;

export function getWalk(date, slot) {
  try {
    return JSON.parse(localStorage.getItem(KEY(date, slot))) || null;
  } catch {
    return null;
  }
}

export function updateWalk(date, slot, fn) {
  const w = getWalk(date, slot) || { date, slot, parts: {}, hard: [] };
  fn(w);
  localStorage.setItem(KEY(date, slot), JSON.stringify(w));
  listeners.forEach((l) => l());
  return w;
}

const listeners = new Set();
export function onWalkChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function partStatus(walk, part) {
  return walk?.parts?.[part.id]?.status || null;
}

export function isFinished(walk) {
  return !!walk?.finished;
}

// Швидкість для кожного типу частин окремо
export const getRate = (type) => Number(localStorage.getItem(`volta.rate.${type}`)) || 1;
export const setRate = (type, r) => localStorage.setItem(`volta.rate.${type}`, String(r));
