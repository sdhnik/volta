// Стан прогулянок на телефоні (localStorage). Етап 4 відправлятиме його в progress/<дата>-<am|pm>.json.
//
// volta.walk.<дата>-<am|pm> = {
//   date, slot, lesson: <назва>, started, finished,
//   parts: { <part id>: { status: 'done'|'skipped'|'partial', heard: <секунди> } },
//   hard: [{ part, item, el, uk, at }],   // «назад» або «Важко»
//   position: { part, seg, t },           // щоб продовжити з того ж місця
//   source: <дата плейлиста>,             // інша дата, якщо грав запасний
//   check: { '<part>:<item>': { el, uk } }, checked: <час>,  // перевірка після прогулянки
//   rev: <лічильник змін>                 // для синхронізації (sync.js)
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
  w.rev = (w.rev || 0) + 1;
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

// Усі прогулянки на телефоні: [{ key, date, slot, walk }]
export function allWalks() {
  const out = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    const m = k && k.match(/^volta\.walk\.(.+)-(am|pm|off|talk)$/);
    if (!m) continue;
    const walk = getWalk(m[1], m[2]);
    if (walk) out.push({ key: `${m[1]}-${m[2]}`, date: m[1], slot: m[2], walk });
  }
  return out.sort((a, b) => (a.key < b.key ? -1 : 1));
}

// Вихідний: прогулянок у цей день немає, програма зсувається (progress/<дата>-off.json)
export const isOff = (date) => !!getWalk(date, 'off')?.off;
export function setOff(date, on) {
  return updateWalk(date, 'off', (w) => {
    w.off = on;
    w.started ||= new Date().toISOString(); // щоб запис пішов у синхронізацію
    w.changed = new Date().toISOString();
  });
}

// Дата екзамену (налаштування); за замовчуванням з program.json
export const getExam = (program) => localStorage.getItem('volta.exam') || program?.exam || '2027-05-11';
export function setExam(date) {
  if (date) localStorage.setItem('volta.exam', date);
  else localStorage.removeItem('volta.exam');
  listeners.forEach((l) => l());
}

// Час виходу на прогулянку (налаштування)
const TIMES = { am: '9:00', pm: '19:00' };
export function getTimes() {
  try {
    return { ...TIMES, ...JSON.parse(localStorage.getItem('volta.times')) };
  } catch {
    return { ...TIMES };
  }
}
export function setTimes(t) {
  localStorage.setItem('volta.times', JSON.stringify({ ...getTimes(), ...t }));
  listeners.forEach((l) => l());
}
export const minutesOf = (hhmm) => {
  const [h, m] = String(hhmm).split(':').map(Number);
  return h * 60 + (m || 0);
};
