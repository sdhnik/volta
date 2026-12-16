import { useEffect, useState } from 'preact/hooks';
import { isoDate, loadAudioIndex, loadLesson, loadLessonIndex, loadLT, loadProgram } from './data.js';
import { buildPlaylist, urlsOf } from './timeline.js';
import { cleanup, persistStorage, prefetch } from './offline.js';
import { getWalk, onWalkChange } from './store.js';
import { engine } from './engine.js';
import { Today } from './today.jsx';
import { Player } from './player.jsx';
import { Settings, Soon } from './other.jsx';
import { CheckScreen } from './check.jsx';
import { Progress } from './progress.jsx';
import { onSync, syncNow } from './sync.js';

// ?date=2026-12-21 або ?date=sample: відкрити інший день (для перевірки)
function currentDate() {
  const q = new URLSearchParams(location.search).get('date');
  return q === 'sample' ? '_sample' : q || isoDate(new Date());
}

function useHash() {
  const [hash, setHash] = useState(location.hash || '#/');
  useEffect(() => {
    const f = () => setHash(location.hash || '#/');
    addEventListener('hashchange', f);
    return () => removeEventListener('hashchange', f);
  }, []);
  return hash;
}

function useEngine() {
  const [, set] = useState(0);
  useEffect(() => engine.subscribe(() => set((n) => n + 1)), []);
  useEffect(() => onWalkChange(() => set((n) => n + 1)), []);
  useEffect(() => onSync(() => set((n) => n + 1)), []);
}

// Шукає урок на день; якщо його немає, бере останній готовий (запасний плейлист).
async function findLesson(date, slot, index) {
  const lesson = await loadLesson(date, slot);
  if (lesson) return { lesson, date };
  if (date.startsWith('_')) return null;
  const days = Object.keys(index.days || {})
    .filter((d) => d < date && /^\d{4}-/.test(d) && index.days[d].includes(slot))
    .sort();
  const prev = days.at(-1);
  if (!prev) return null;
  const old = await loadLesson(prev, slot);
  return old ? { lesson: old, date: prev, fallback: true } : null;
}

async function loadDay(date) {
  const [index, audioIndex, lt, program] = await Promise.all([loadLessonIndex(), loadAudioIndex(), loadLT(), loadProgram()]);
  const sessions = {};
  for (const slot of ['am', 'pm']) {
    const found = await findLesson(date, slot, index);
    if (!found) continue;
    const parts = await buildPlaylist(found.lesson, audioIndex, lt);
    // прогрес пишемо на сьогоднішню дату, навіть якщо плейлист запасний
    sessions[slot] = { date, slot, lt, lesson: found.lesson, parts, fallback: found.fallback, sourceDate: found.date, walk: getWalk(date, slot) };
  }
  return { date, sessions, lt, program, built: index.built };
}

let loadedDate = null;

export function App() {
  const hash = useHash();
  useEngine();
  const [day, setDay] = useState(null);
  const [dl, setDl] = useState({ state: 'idle', done: 0, total: 0 });
  const [error, setError] = useState(null);

  const reload = async () => {
    try {
      const d = await loadDay(currentDate());
      loadedDate = d.date;
      setDay(d);
      download(d);
    } catch (e) {
      console.error(e);
      setError(String(e));
    }
  };

  const download = async (d) => {
    const urls = Object.values(d.sessions).flatMap((s) => urlsOf(s.parts));
    if (!urls.length) return;
    persistStorage();
    setDl({ state: 'loading', done: 0, total: urls.length });
    const failed = await prefetch(urls, (done, total, failed) => setDl({ state: 'loading', done, total, failed }));
    setDl({ state: failed ? 'partial' : 'ready', done: urls.length - failed, total: urls.length, failed });
    // старі дні прибираємо, лише коли все нове вже на телефоні
    if (!failed && navigator.onLine) cleanup(urls);
  };

  useEffect(() => {
    reload();
    // повернення до застосунку наступного дня: перечитати плейлисти
    // прогрес іде в репо, коли застосунок відкривається, ховається чи знову має інтернет
    syncNow();
    const onVis = () => {
      if (document.visibilityState === 'hidden') return syncNow({ keepalive: true });
      syncNow();
      if (loadedDate && loadedDate !== currentDate() && !engine.playing) reload();
    };
    const onOnline = () => syncNow();
    document.addEventListener('visibilitychange', onVis);
    addEventListener('online', onOnline);
    return () => {
      document.removeEventListener('visibilitychange', onVis);
      removeEventListener('online', onOnline);
    };
  }, []);

  if (error) return <div class="app"><div class="center">Не вдалося відкрити Volta<br />{error}</div></div>;
  if (!day) return <div class="app"><div class="center">Завантажую…</div></div>;

  // свіжий стан прогулянок
  for (const s of Object.values(day.sessions)) s.walk = getWalk(s.date, s.slot);

  const route = hash.replace(/^#\/?/, '').split('/');
  // stay = лишитися на «Сьогодні» (кнопка Play на картці лише вмикає звук)
  const open = (slot, partIndex = null, stay = false) => {
    const s = day.sessions[slot];
    if (!s) return;
    engine.setupGain(); // у межах дотику користувача
    if (partIndex !== null) engine.load(s, partIndex, true);
    else {
      engine.load(s);
      if (!engine.playing) engine.play();
    }
    if (!stay) location.hash = `#/play/${slot}`;
  };

  let screen;
  if (route[0] === 'play' && day.sessions[route[1]]) {
    if (engine.session?.slot !== route[1] || engine.session?.date !== day.date) engine.load(day.sessions[route[1]]);
    screen = <Player session={day.sessions[route[1]]} dl={dl} />;
  } else if (route[0] === 'settings') screen = <Settings day={day} reload={reload} />;
  else if (route[0] === 'check' && day.sessions[route[1]]) screen = <CheckScreen key={route[1]} s={day.sessions[route[1]]} />;
  else if (route[0] === 'progress') screen = <Progress date={day.date} />;
  else if (route[0] === 'program') screen = <Soon tab="program" title="Програма" stage="5" />;
  else screen = <Today day={day} dl={dl} open={open} />;

  return <div class="app">{screen}</div>;
}
