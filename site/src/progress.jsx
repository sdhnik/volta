import { isoDate } from './data.js';
import { allWalks } from './store.js';
import { dateOf, Nav } from './today.jsx';
import { Bars, Clock, Flag, Headphones, Logo as LogoMark, Walk } from './icons.jsx';

const DAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт'];
const GOAL = 70; // хвилин на день: дві прогулянки по ~35
const EXAM = new Date('2027-05-15T12:00:00'); // орієнтир: травень 2027, точна дата з'явиться на етапі 5

const heardOf = (w) => Object.values(w.parts || {}).reduce((t, p) => t + (p.heard || 0), 0);

function fmtDur(sec) {
  const m = Math.round(sec / 60);
  if (m < 60) return `${m} хв`;
  return `${Math.floor(m / 60)} год ${String(m % 60).padStart(2, '0')}`;
}

// Важкі слова й фрази: «назад» у дорозі + позначки в перевірці
function hardList(walks) {
  const map = new Map();
  const add = (el, uk, n, date) => {
    if (!el) return;
    const x = map.get(el) || { el, uk, n: 0, last: '' };
    x.n += n;
    if (date > x.last) x.last = date;
    map.set(el, x);
  };
  for (const { date, walk } of walks) {
    for (const h of walk.hard || []) if (h.el) add(h.el, h.uk, h.count || 1, date);
    for (const c of Object.values(walk.check || {})) if (c?.el) add(c.el, c.uk, 1, date);
  }
  return [...map.values()].sort((a, b) => b.n - a.n || (a.last < b.last ? 1 : -1));
}

export function Progress({ date }) {
  const real = /^\d{4}-/.test(date) ? date : isoDate(new Date());
  const d = dateOf(real);
  const monday = new Date(d);
  monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const week = DAYS.map((_, i) => {
    const x = new Date(monday);
    x.setDate(monday.getDate() + i);
    return isoDate(x);
  });
  const walks = allWalks().filter((x) => /^\d{4}-/.test(x.date));
  const thisWeek = walks.filter((x) => week.includes(x.date));
  const finished = thisWeek.filter((x) => x.walk.finished).length;
  const perDay = week.map((iso) => thisWeek.filter((x) => x.date === iso).reduce((t, x) => t + heardOf(x.walk), 0) / 60);
  const weekSec = thisWeek.reduce((t, x) => t + heardOf(x.walk), 0);
  const lt = new Set();
  for (const { walk } of walks) for (const p of Object.values(walk.parts || {})) if (p.lt && p.status === 'done') lt.add(p.lt);
  const since = new Date(d);
  since.setDate(d.getDate() - 14);
  const hard = hardList(walks.filter((x) => x.date >= isoDate(since)));
  const weekHard = hardList(thisWeek).length;
  const weeksLeft = Math.max(0, Math.round((EXAM - new Date()) / (7 * 86400000)));
  const max = Math.max(GOAL, ...perDay);

  const tile = (Icon, value, label) => (
    <div class="tile">
      <span class="ic2"><Icon size={18} /></span>
      <div style="display:flex;flex-direction:column;gap:2px"><b>{value}</b><span class="s">{label}</span></div>
    </div>
  );

  return (
    <>
      <div class="screen">
        <header class="head">
          <div style="display:flex;flex-direction:column;gap:4px">
            <h1>Прогрес</h1>
            <span class="sub">Цей тиждень · {dateOf(week[0]).getDate()}–{dateOf(week[4]).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long' })}</span>
          </div>
          <a href="#/settings" class="logo" aria-label="Налаштування Volta"><LogoMark /></a>
        </header>
        <section class="np" aria-label="До екзамену" style="gap:4px">
          <span style="font-size:12px;font-weight:700;color:#3A3000">До екзамену А2</span>
          <span style="font-size:28px;line-height:1.1;font-weight:800;letter-spacing:-0.02em">~{weeksLeft} тижнів</span>
          <span style="font-size:12px;font-weight:600;color:#3A3000">травень 2027, дата уточнюється</span>
        </section>
        <section class="tiles" aria-label="Цифри">
          {tile(Walk, `${finished} / 10`, 'прогулянок цього тижня')}
          {tile(Flag, weekHard, 'важких цього тижня')}
          {tile(Headphones, `${lt.size} / 120`, 'уроків Language Transfer')}
          {tile(Clock, fmtDur(weekSec), 'слухав цього тижня')}
        </section>
        <section class="chart" aria-label="Хвилини за днями">
          <div class="chk-h"><span class="ic2"><Bars size={17} /></span><h2>Хвилини за днями</h2><span class="small" style="font-weight:700">мета ~{GOAL} хв</span></div>
          <div class="bars">
            {week.map((iso, i) => {
              const m = Math.round(perDay[i]);
              const h = m ? Math.max(8, Math.round((96 * m) / max)) : 4;
              return (
                <div key={iso}>
                  <span>{m ? `${m} хв` : ''}</span>
                  <i class={iso === real ? 'today' : m ? '' : 'none'} style={{ height: `${h}px` }} />
                  <span style={iso === real ? 'color:#FFFFFF;font-weight:800' : 'font-weight:500'}>{DAYS[i]}</span>
                </div>
              );
            })}
          </div>
        </section>
        <section class="chk-sec" aria-label="Важкі зараз">
          <div class="chk-h"><span class="ic2"><Flag size={17} /></span><h2>Важкі зараз</h2><span class="small">за 2 тижні</span></div>
          {!hard.length && <span class="small">Поки нічого. «Назад» на навушниках і перевірка після прогулянки додають сюди слова.</span>}
          {hard.slice(0, 12).map((x) => (
            <div class="hardrow" key={x.el}>
              <span class="f"><Flag size={18} color="#111111" /></span>
              <div style="flex:1;display:flex;flex-direction:column;gap:1px;min-width:0">
                <span lang="el" style="font-size:16px;font-weight:700">{x.el}</span>
                <span class="small">{x.uk}{x.n > 1 ? ` · важко ×${x.n}` : ''}</span>
              </div>
            </div>
          ))}
        </section>
      </div>
      <Nav tab="progress" />
    </>
  );
}
