import { isoDate } from './data.js';
import { allWalks, getExam, isOff } from './store.js';
import { dayOf, holiday, programPercent, weekNo, stageOf } from './plan.js';
import { dateOf, Nav } from './today.jsx';
import { Bars, Chat, Clock, Flag, Headphones, Logo as LogoMark, Walk } from './icons.jsx';

const DAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт'];
const GOAL = 70; // хвилин на день: дві прогулянки по ~35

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

// «сьогодні», «завтра», «пт» або «12.01»
function dueLabel(due, today) {
  if (!due) return '';
  const days = Math.round((dayOf(due) - dayOf(today)) / 86400000);
  if (days <= 0) return 'сьогодні';
  if (days === 1) return 'завтра';
  if (days < 7) return ['нд', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'][dayOf(due).getDay()];
  return dayOf(due).toLocaleDateString('uk-UA', { day: 'numeric', month: 'numeric' });
}

// Картки з state/cards.json: скільки в повтореннях і коли наступне
function cardStats(cards, today) {
  const list = Object.values(cards?.cards || {});
  const active = list.filter((c) => !c.learned);
  const dueToday = active.filter((c) => c.due <= today).length;
  const next = active.map((c) => c.due).filter((d) => d > today).sort()[0];
  return { total: list.length, active: active.length, learned: list.length - active.length, dueToday, next };
}

export function Progress({ date, program, cards }) {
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
  for (const { walk } of walks) for (const p of Object.values(walk.parts || {})) if (p.status === 'done') for (const m of [p.media || []].flat()) if (m.startsWith('neohel')) lt.add(m);
  const since = new Date(d);
  since.setDate(d.getDate() - 14);
  const hard = hardList(walks.filter((x) => x.date >= isoDate(since)));
  const exam = getExam(program);
  const weeksLeft = Math.max(0, Math.round((dayOf(exam) - new Date()) / (7 * 86400000)));
  const pct = program ? programPercent(program) : 0;
  const cs = cardStats(cards, real);
  const wn = program ? weekNo(program, real) : 0;
  const stage = program && wn ? stageOf(program, Math.min(wn, program.weeks.length)) : null;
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
            <span class="sub">{stage ? `Тиждень ${wn} з ${program.weeks.length} · ${stage.name}` : `Цей тиждень · ${dateOf(week[0]).getDate()}–${dateOf(week[4]).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long' })}`}</span>
          </div>
          <a href="#/settings" class="logo" aria-label="Налаштування Volta"><LogoMark /></a>
        </header>
        <section class="np" aria-label="До екзамену" style="gap:18px">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span class="exam-ic"><Flag size={24} color="#FFC700" /></span>
            <Ring pct={pct} />
          </div>
          <div style="display:flex;flex-direction:column;gap:4px">
            <span style="font-size:12px;font-weight:700;color:#3A3000">До екзамену А2</span>
            <span style="font-size:28px;line-height:1.1;font-weight:800;letter-spacing:-0.02em">~{weeksLeft} {weeksLeft % 10 === 1 && weeksLeft % 100 !== 11 ? 'тиждень' : [2, 3, 4].includes(weeksLeft % 10) && ![12, 13, 14].includes(weeksLeft % 100) ? 'тижні' : 'тижнів'}</span>
            <span style="font-size:12px;font-weight:600;color:#3A3000">{dayOf(exam).toLocaleDateString('uk-UA', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</span>
          </div>
        </section>
        <section class="tiles" aria-label="Цифри">
          {tile(Walk, `${finished} / ${week.filter((d) => !holiday(program, d) && !isOff(d)).length * 2}`, 'прогулянок цього тижня')}
          {tile(Chat, cs.active, cs.next ? `слів у повтореннях · далі ${dueLabel(cs.next, real)}` : 'слів у повтореннях')}
          {tile(Headphones, `${lt.size} / 330`, 'треків NeoHel A2')}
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
              {cards?.cards?.[x.el]?.due && <span class="due"><Clock size={14} width={2.2} />{dueLabel(cards.cards[x.el].due, real)}</span>}
            </div>
          ))}
        </section>
      </div>
      <Nav tab="progress" />
    </>
  );
}

// Кільце «% програми»
function Ring({ pct }) {
  const r = 27;
  const c = 2 * Math.PI * r;
  return (
    <span role="img" aria-label={`Програму пройдено на ${pct}%`} style="flex:none;position:relative;width:64px;height:64px;display:flex;align-items:center;justify-content:center">
      <svg width="64" height="64" viewBox="0 0 64 64" fill="none" aria-hidden="true" style="position:absolute;inset:0;transform:rotate(-90deg)">
        <circle cx="32" cy="32" r={r} stroke="#111111" stroke-opacity="0.3" stroke-width="2" />
        {pct > 0 && <circle cx="32" cy="32" r={r} stroke="#111111" stroke-width="5" stroke-linecap="round" stroke-dasharray={`${(c * pct) / 100} ${c}`} />}
      </svg>
      <span style="font-size:16px;font-weight:800">{pct}%</span>
    </span>
  );
}
