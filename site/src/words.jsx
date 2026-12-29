import { useEffect, useMemo, useState } from 'preact/hooks';
import { isoDate } from './data.js';
import { engine } from './engine.js';
import { playableUrl } from './offline.js';
import { FILTERS, pick, plural, round } from './words.js';
import { Nav } from './today.jsx';
import { Back, Check, Clock, Logo as LogoMark, Play, Repeat, Search, Speaker } from './icons.jsx';

// Окремий програвач для слів: урок у плеєрі стає на паузу і сам не продовжується
let audio = null;
let blob = null;
async function say(w) {
  if (!w?.src) return;
  if (engine.playing) engine.pause();
  audio ||= new Audio();
  const url = await playableUrl(w.src);
  if (blob) URL.revokeObjectURL(blob);
  blob = url?.startsWith('blob:') ? url : null;
  audio.src = url;
  audio.play().catch((e) => console.warn('слово не зіграло', e));
}
const hush = () => audio?.pause();

// Вибір групи й незавершений підхід живуть, поки відкрито застосунок
const state = { filter: 'words', query: '', run: null, done: new Set() };

const count = (list, n = list.length) => (list.every((w) => w.kind === 'word') ? `${n} ${plural(n, 'слово', 'слова', 'слів')}` : list.every((w) => w.kind !== 'word') ? `${n} ${plural(n, 'фраза', 'фрази', 'фраз')}` : `${n} ${plural(n, 'картка', 'картки', 'карток')}`);

function start(list) {
  const cards = round(list, state.done);
  state.run = { list, queue: cards, total: cards.length, self: 0, again: new Set() };
}

export function WordsScreen({ words, date, practice }) {
  useEffect(() => hush, []);
  useEffect(() => { if (practice && !state.run) location.replace('#/words'); }, [practice]);
  if (practice) return state.run ? <Practice /> : null;
  return <List words={words} today={/^\d{4}-/.test(date) ? date : isoDate(new Date())} />;
}

function List({ words, today }) {
  const [filter, setFilter] = useState(state.filter);
  const [query, setQuery] = useState(state.query);
  state.filter = filter;
  state.query = query;
  const shown = useMemo(() => pick(words, filter, query, today), [words, filter, query, today]);
  const open = shown.filter((w) => !w.locked);
  const n = Math.min(open.length, 10);
  const nWords = pick(words, 'words', '', today).length;
  const nPhrases = words.length - nWords;
  const go = () => {
    state.done = new Set();
    start(shown);
    location.hash = '#/words/practice';
  };
  return (
    <>
      <div class="screen">
        <header class="head">
          <div style="display:flex;flex-direction:column;gap:4px">
            <h1>Слова</h1>
            <span class="sub">{nWords} {plural(nWords, 'слово', 'слова', 'слів')} · {nPhrases} {plural(nPhrases, 'фраза', 'фрази', 'фраз')}</span>
          </div>
          <a href="#/settings" class="logo" aria-label="Налаштування Volta"><LogoMark /></a>
        </header>
        <label class="wsearch">
          <Search size={20} color="#B5B5B5" />
          <input type="search" value={query} onInput={(e) => setQuery(e.currentTarget.value)} placeholder="Знайти слово" aria-label="Пошук у словнику" autocomplete="off" autocapitalize="off" spellcheck={false} />
        </label>
        {!query.trim() && (
          <div class="wfilters" role="group" aria-label="Що показати">
            {FILTERS.map(([id, label]) => (
              <button key={id} class={filter === id ? 'on' : ''} aria-pressed={filter === id} onClick={() => setFilter(id)}>
                {label} <span>{pick(words, id, '', today).length}</span>
              </button>
            ))}
          </div>
        )}
        {n > 0 && (
          <button class="wstart" onClick={go}>
            <span class="wstart-t"><b>Повторити {count(open, n)}</b><span>{open.length > n ? 'Спершу найслабші' : 'Згадай грецькою, потім перевір'}</span></span>
            <span class="wstart-ic"><Play size={20} color="#FFFFFF" /></span>
          </button>
        )}
        <section class="wlist" aria-label="Словник">
          {!shown.length && <span class="small">{query.trim() ? 'Нічого не знайшлося.' : words.length ? 'Тут поки порожньо.' : 'Слова зʼявляться після першої прогулянки.'}</span>}
          {shown.map((w) => (
            <div class="wrow" key={w.el}>
              <div class="wtxt">
                {w.locked ? <span class="wlock"><Clock size={15} color="#B5B5B5" />Спершу перевірка на прогулянці</span> : <b lang="el">{w.el}</b>}
                <span>{w.uk}</span>
              </div>
              {!w.locked && w.src && <button class="wsay" aria-label={`Послухати: ${w.el}`} onClick={() => say(w)}><Speaker size={20} /></button>}
            </div>
          ))}
        </section>
      </div>
      <Nav tab="words" />
    </>
  );
}

function Practice() {
  const [, tick] = useState(0);
  const [shown, setShown] = useState(false);
  const r = state.run;
  const w = r.queue[0];
  const left = round(r.list, state.done).length;
  const close = () => { hush(); location.hash = '#/words'; };
  const reveal = () => { setShown(true); say(w); };
  const answer = (ok) => {
    hush();
    r.queue.shift();
    if (ok) {
      state.done.add(w.el);
      if (!r.again.has(w.el)) r.self++;
    } else {
      r.again.add(w.el);
      r.queue.push(w); // повернеться наприкінці підходу
    }
    setShown(false);
    tick((n) => n + 1);
  };
  const more = () => { start(r.list); tick((n) => n + 1); };
  const passed = r.total - r.queue.length;
  return (
    <div class="screen wpr">
      <header class="pl-head">
        <button class="circle" aria-label="Назад до словника" onClick={close}><Back size={20} /></button>
        <div class="pl-title"><b>Повторення</b><span class="small">{w ? `${passed} з ${r.total}` : 'Готово'}</span></div>
        <span style="width:48px" />
      </header>
      <div class="wbar" role="progressbar" aria-valuemin={0} aria-valuemax={r.total} aria-valuenow={passed} aria-label="Скільки згадано"><div style={{ width: `${(100 * passed) / r.total}%` }} /></div>
      {w ? (
        <>
          <section class="wcard" aria-live="polite">
            <span class="wcard-uk">{w.uk}</span>
            {shown && <b class={w.el.length > 22 ? 'long' : ''} lang="el">{w.el}</b>}
            {shown && w.src && <button class="wcard-say" onClick={() => say(w)}><Speaker size={20} color="#FFFFFF" />Ще раз послухати</button>}
          </section>
          {shown ? (
            <div class="wbtns">
              <button class="btn ghost" onClick={() => answer(false)}>Не згадав</button>
              <button class="btn" onClick={() => answer(true)}>Згадав</button>
            </div>
          ) : (
            <button class="btn" onClick={reveal}>Показати відповідь</button>
          )}
        </>
      ) : (
        <>
          <section class="wcard done">
            <span class="wdone-ic"><Check size={28} color="#FFC700" /></span>
            <b>Згадав одразу {r.self} з {r.total}</b>
          </section>
          {r.again.size > 0 && (
            <section class="wlist" aria-label="Не згадалися одразу">
              <h2 class="desk-h2">Не згадалися одразу</h2>
              {r.list.filter((x) => r.again.has(x.el)).map((x) => (
                <div class="wrow" key={x.el}>
                  <div class="wtxt"><b lang="el">{x.el}</b><span>{x.uk}</span></div>
                  {x.src && <button class="wsay" aria-label={`Послухати: ${x.el}`} onClick={() => say(x)}><Speaker size={20} /></button>}
                </div>
              ))}
            </section>
          )}
          <div class="wbtns col">
            {left > 0 && <button class="btn" onClick={more}><Repeat size={18} color="#111111" /> Ще {left}</button>}
            <button class="btn ghost" onClick={close}>До словника</button>
          </div>
          <span class="small" style="text-align:center">Розклад повторень на прогулянках від цього не змінюється.</span>
        </>
      )}
    </div>
  );
}
