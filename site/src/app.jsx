import { useEffect, useState } from 'preact/hooks';
import { isoDate, loadDesk, loadTalk, loadTalkRules, loadAudioIndex, loadCards, loadLesson, loadLessonIndex, loadLT, loadProgram } from './data.js';
import { isRestDay } from './plan.js';
import { buildPlaylist, urlsOf } from './timeline.js';
import { cleanup, loadAboutMe, persistStorage, prefetch } from './offline.js';
import { getLessonSnap, getWalk, lessonKey, onWalkChange, resetWalk } from './store.js';
import { engine } from './engine.js';
import { Today } from './today.jsx';
import { Player } from './player.jsx';
import { Settings } from './other.jsx';
import { Program } from './program.jsx';
import { CheckScreen } from './check.jsx';
import { Progress } from './progress.jsx';
import { onSync, syncNow } from './sync.js';
import { Logo } from './icons.jsx';
import { TalkScreen } from './talk.jsx';
import { DeskScreen } from './desk.jsx';
import { buildDesk } from './desk.js';
import { StoryScreen } from './story.jsx';
import { buildWords, withAudio } from './words.js';
import { WordsScreen } from './words.jsx';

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
  useEffect(() => { loadAboutMe().then((x) => x && set((n) => n + 1)); }, []);
  useEffect(() => onWalkChange(() => set((n) => n + 1)), []);
  useEffect(() => onSync(() => set((n) => n + 1)), []);
}

// Шукає урок на день; якщо його немає, бере останній готовий (запасний плейлист).
// У вихідні й свята уроку й не мало бути, тож запасний не потрібен.
async function findLesson(date, slot, index, program) {
  const lesson = await loadLesson(date, slot);
  if (lesson) return { lesson, date };
  if (date.startsWith('_') || isRestDay(program, date)) return null;
  const days = Object.keys(index.days || {})
    .filter((d) => d < date && /^\d{4}-/.test(d) && index.days[d].includes(slot))
    .sort();
  const prev = days.at(-1);
  if (!prev) return null;
  const old = await loadLesson(prev, slot);
  return old ? { lesson: old, date: prev, fallback: true } : null;
}

// Який урок грати, якщо прогулянку вже почато:
// * почато раніше за дату уроку (перевірка наперед) → прогулянка заново;
// * урок у репо переписали після старту: була чернетка → прогулянка заново з новим уроком,
//   інакше дограємо той, з яким почали (його копія в localStorage), щоб індекси прогресу збігались.
function pickLesson(date, slot, lesson) {
  const walk = getWalk(date, slot);
  if (!walk?.started || date.startsWith('_') || date > isoDate(new Date())) return lesson;
  if (isoDate(new Date(walk.started)) < date) {
    resetWalk(date, slot);
    return lesson;
  }
  const snap = getLessonSnap(date, slot);
  if (!snap || lessonKey(snap) === lessonKey(lesson)) return lesson;
  if (snap.draft && !walk.finished) {
    resetWalk(date, slot);
    return lesson;
  }
  return snap;
}

async function loadDay(date) {
  const [index, audioIndex, lt, program, cards] = await Promise.all([loadLessonIndex(), loadAudioIndex(), loadLT(), loadProgram(), loadCards()]);
  const sessions = {};
  for (const slot of ['am', 'pm']) {
    const found = await findLesson(date, slot, index, program);
    if (!found) continue;
    const lesson = pickLesson(date, slot, found.lesson);
    const parts = await buildPlaylist(lesson, audioIndex, lt, cards?.hints);
    const missing = parts.reduce((n, p) => n + (p.missing || 0), 0);
    // прогрес пишемо на сьогоднішню дату, навіть якщо плейлист запасний
    // грає лише сьогоднішній урок і пробний ?date=sample; інші дати тільки для перегляду
    const locked = !date.startsWith('_') && date !== isoDate(new Date());
    sessions[slot] = { date, slot, lt, lesson, key: lessonKey(lesson), locked, parts, missing, fallback: found.fallback, sourceDate: found.date, walk: getWalk(date, slot) };
  }
  // розмова з Claude: бриф на день (якщо є) і правила
  const talk = await loadTalk(date);
  const talkRules = talk ? await loadTalkRules() : null;
  // за столом: вправа з фото (звук будуємо одразу, щоб підвантажити його разом з плейлистами)
  const deskData = await loadDesk(date);
  const desk = deskData ? { data: deskData, ...(await buildDesk(deskData, audioIndex)) } : null;
  const words = await withAudio(buildWords(cards, sessions), audioIndex);
  return { date, sessions, words, lt, program, cards, talk, talkRules, desk, built: index.built };
}

let lastDl = null;
let opened = false;
let latestDay = null;

// Лого посередині, навколо обертається жовте півколо (стилі в index.html)
export function Loader() {
  return (
    <div class="loader" role="status" aria-label="Завантажую Volta">
      <svg class="loader-ring" width="132" height="132" viewBox="0 0 132 132" aria-hidden="true">
        <circle cx="66" cy="66" r="62" fill="none" stroke="#2A2A2A" stroke-width="4" />
        <path d="M66 4a62 62 0 0 1 0 124" fill="none" stroke="#FFC700" stroke-width="4" stroke-linecap="round" />
      </svg>
      <span class="loader-logo"><Logo size={46} /></span>
    </div>
  );
}

export function App() {
  const hash = useHash();
  useEngine();
  const [day, setDay] = useState(null);
  const [dl, setDl] = useState({ state: 'idle', done: 0, total: 0 });
  const [error, setError] = useState(null);

  // Поки плейлисти перечитуються, Play чекає (engine.refreshing): інакше в перші секунди
  // після повернення заграв би урок, завантажений зранку.
  const reload = () => {
    const job = (async () => {
      try {
        const d = await loadDay(currentDate());
        latestDay = d;
        setDay(d);
        opened = true;
        engine.refresh(d.sessions);
        download(d);
      } catch (e) {
        console.error(e);
        if (!opened) setError(String(e)); // повторне читання не ламає вже відкритий день
      }
    })();
    engine.refreshing = job;
    job.finally(() => {
      if (engine.refreshing === job) engine.refreshing = null;
    });
    return job;
  };

  const download = async (d) => {
    const urls = Object.values(d.sessions).flatMap((s) => urlsOf(s.parts));
    if (d.desk) urls.push(...new Set(d.desk.segs.map((x) => x.src).filter((u) => !urls.includes(u))));
    const wordUrls = d.words.map((w) => w.src).filter((u) => u && !urls.includes(u));
    if (!urls.length) return prefetch(wordUrls);
    persistStorage();
    // повторна перевірка при поверненні в застосунок: не мигати «завантажую», поки все вже є
    const quiet = lastDl === 'ready';
    if (!quiet) setDl({ state: 'loading', done: 0, total: urls.length });
    const failed = await prefetch(urls, (done, total, failed) => (!quiet || failed) && setDl({ state: 'loading', done, total, failed }));
    lastDl = failed ? 'partial' : 'ready';
    setDl({ state: failed ? 'partial' : 'ready', done: urls.length - failed, total: urls.length, failed });
    // старі дні прибираємо завжди, коли є інтернет: аудіо поточних плейлистів лишається,
    // а один недоступний трек не тримає на телефоні десятки мегабайт минулих днів
    if (navigator.onLine) cleanup([...urls, ...wordUrls]);
    // озвучка словника (до сотні коротких файлів) після плейлистів: на готовність прогулянки не впливає
    await prefetch(wordUrls);
  };

  useEffect(() => {
    reload();
    // прогрес іде в репо, коли застосунок відкривається, ховається чи знову має інтернет
    syncNow();
    // кожне повернення до застосунку перечитує плейлисти (новий день, вечір переписано о 13:00),
    // але не посеред прогулянки
    const onVis = () => {
      if (document.visibilityState === 'hidden') return syncNow({ keepalive: true });
      syncNow();
      if (!engine.playing && !engine.wantPlay) reload();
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
  if (!day) return <Loader />;

  // свіжий стан прогулянок
  for (const s of Object.values(day.sessions)) s.walk = getWalk(s.date, s.slot);

  const route = hash.replace(/^#\/?/, '').split('/');
  // stay = лишитися на «Сьогодні» (кнопка Play на картці лише вмикає звук)
  const open = async (slot, partIndex = null, stay = false) => {
    engine.setupGain(); // у межах дотику користувача
    await engine.waitRefresh();
    const s = (latestDay || day).sessions[slot];
    if (!s) return;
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
  else if (route[0] === 'words') screen = <WordsScreen words={day.words} date={day.date} practice={route[1] === 'practice'} />;
  else if (route[0] === 'progress') screen = <Progress date={day.date} program={day.program} cards={day.cards} />;
  else if (route[0] === 'desk') screen = <DeskScreen desk={day.desk} date={day.date} />;
  else if (route[0] === 'story') screen = <StoryScreen date={day.date} />;
  else if (route[0] === 'talk') screen = <TalkScreen date={day.date} talk={day.talk} />;
  else if (route[0] === 'program') screen = <Program program={day.program} date={day.date} />;
  else screen = <Today day={day} dl={dl} open={open} />;

  return <div class="app">{screen}</div>;
}
