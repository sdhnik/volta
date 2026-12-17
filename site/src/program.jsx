// Екран «Програма»: поточний тиждень, роадмап етапів, дні тижня, наступні тижні й гейт.
import { useEffect, useState } from 'preact/hooks';
import { isoDate, loadLesson } from './data.js';
import { allWalks, getExam, getWalk, isOff } from './store.js';
import { Nav } from './today.jsx';
import { addDays, dayOf, fmtRange, holiday, programPercent, stageOf, weekInfo, weekNo, weekStart } from './plan.js';
import { Book, Chat, Check, Chevron, Flag, Headphones, Logo, MapIcon, Play, Walk } from './icons.jsx';

const DAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт'];
const MONTHS_SHORT = ['Січ', 'Лют', 'Бер', 'Кві', 'Тра', 'Чер', 'Лип', 'Сер', 'Вер', 'Жов', 'Лис', 'Гру'];

// Уроки граматики (SpeakASAP) і нові слова з плейлистів дня
function grammarOf(lessons) {
  const n = [];
  for (const l of lessons) for (const p of l?.parts || []) if (p.media?.source === 'speakasap') n.push(p.media.n);
  return n.sort((a, b) => a - b);
}
const range = (n) => (!n.length ? '' : n[0] === n.at(-1) ? `SpeakASAP ${n[0]}` : `SpeakASAP ${n[0]}–${n.at(-1)}`);
const NEOHEL_TOTAL = 330;
const newWords = (lessons) =>
  lessons.reduce((t, l) => t + (l?.parts || []).filter((p) => p.type === 'words').reduce((u, p) => u + (p.items?.length || 0), 0), 0);

function useWeekLessons(dates) {
  const [data, setData] = useState({});
  const key = dates.join();
  useEffect(() => {
    let alive = true;
    Promise.all(dates.map(async (d) => [d, await Promise.all([loadLesson(d, 'am'), loadLesson(d, 'pm')])])).then(
      (rows) => alive && setData(Object.fromEntries(rows)),
    );
    return () => {
      alive = false;
    };
  }, [key]);
  return data;
}

// Скільки треків NeoHel A2 дослухано
export function neohelDone() {
  const set = new Set();
  for (const { walk } of allWalks()) for (const p of Object.values(walk.parts || {})) if (p.status === 'done') for (const m of [p.media || []].flat()) if (m.startsWith('neohel')) set.add(m);
  return set.size;
}

// Роадмап: смуги етапів на шкалі від старту до екзамену, «ти тут» — сьогодні
function Roadmap({ program, today, pct, nh }) {
  const start = dayOf(program.start);
  const end = dayOf(getExam(program));
  const span = end - start;
  const x = (iso) => Math.max(0, Math.min(100, (100 * (dayOf(iso) - start)) / span));
  const now = x(today);
  const curStage = stageOf(program, Math.max(1, weekNo(program, today)))?.id;
  const months = [];
  for (let d = new Date(start.getFullYear(), start.getMonth() + 1, 1); d < end; d.setMonth(d.getMonth() + 1)) months.push({ iso: isoDate(d), name: MONTHS_SHORT[d.getMonth()] });
  const stages = program.stages.map((s) => {
    const a = weekStart(program, s.weeks[0]);
    const b = s.id === 'sim' ? getExam(program) : addDays(weekStart(program, s.weeks[1]), 7);
    return { ...s, left: x(a), width: x(b) - x(a) };
  });
  const base = stages[0];
  const Icon = { base: Book, format: Chat, sim: Flag };
  // вузька смуга (Симуляції): підпис ліворуч від неї
  const bar = (s, i, cls, label, icon) => {
    const narrow = cls !== 'lt' && s.width < 22;
    return [
      <div class={`rm-bar ${cls}`} style={{ left: `${s.left}%`, width: `${s.width}%`, top: `${30 + i * 40}px` }}>
        <span class="rm-ic">{icon}</span>
        {!narrow && <span class="rm-l">{label}</span>}
      </div>,
      narrow && <span class="rm-side" style={{ right: `calc(${100 - s.left}% + 8px)`, top: `${30 + i * 40}px` }}>{label}</span>,
    ];
  };
  return (
    <section class="rm" aria-label="Роадмап">
      <div class="chk-h"><span class="ic2"><Walk size={17} /></span><h2>Роадмап</h2><span class="small" style="font-weight:700">екзамен {dayOf(getExam(program)).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long' })}</span></div>
      <div class="rm-area" style={{ height: `${30 + 4 * 40 + 28}px` }}>
        {months.map((m) => <span key={m.iso} class="rm-grid" style={{ left: `${x(m.iso)}%` }} aria-hidden="true" />)}
        {bar(base, 0, curStage === 'base' ? 'cur' : 'past', 'База', <Book size={15} />)}
        {bar({ left: base.left, width: ((stages[1].left + stages[1].width - base.left) * Math.min(nh, NEOHEL_TOTAL)) / NEOHEL_TOTAL || 1 }, 1, 'lt', `NeoHel · ${nh} / ${NEOHEL_TOTAL}`, <Headphones size={15} />)}
        {stages.slice(1).map((s, i) => bar(s, i + 2, curStage === s.id ? 'cur' : stages.findIndex((t) => t.id === curStage) > i + 1 ? 'past' : 'next', s.name, (() => { const I = Icon[s.id]; return <I size={15} />; })()))}
        <span class="rm-now" style={{ left: `${now}%` }} aria-hidden="true" />
        <span class="rm-tag" style={{ left: `${Math.min(now, 70)}%` }}>ти тут · {pct}%</span>
        {months.map((m) => <span key={`l${m.iso}`} class="rm-m" style={{ left: `${x(m.iso)}%` }}>{m.name}</span>)}
      </div>
    </section>
  );
}

export function Program({ program, date }) {
  const real = /^\d{4}-/.test(date) ? date : isoDate(new Date());
  if (!program) {
    return (
      <>
        <div class="screen"><header class="head"><h1>Програма</h1></header><div class="center">Програму ще не завантажено.</div></div>
        <Nav tab="program" />
      </>
    );
  }
  const total = program.weeks.length;
  const n = Math.min(total, Math.max(1, weekNo(program, real)));
  const before = real < program.start;
  const wk = weekInfo(program, n);
  const stage = stageOf(program, n);
  const monday = weekStart(program, n);
  const dates = DAYS.map((_, i) => addDays(monday, i));
  const lessons = useWeekLessons(dates);
  const all = dates.flatMap((d) => lessons[d] || []);
  const work = dates.filter((d) => !holiday(program, d) && !isOff(d));
  const doneDays = work.filter((d) => getWalk(d, 'am')?.finished && getWalk(d, 'pm')?.finished).length;
  const gram = range(grammarOf(all));
  const words = newWords(all);
  const pct = programPercent(program);
  const next = program.weeks.filter((w) => w.n > n && w.stage === stage?.id).slice(0, 4);
  const nextStage = program.stages[program.stages.indexOf(stage) + 1];

  return (
    <>
      <div class="screen">
        <header class="head">
          <div style="display:flex;flex-direction:column;gap:4px">
            <h1>Програма</h1>
            <span class="sub">{before ? `Старт ${dayOf(program.start).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long' })}` : `Тиждень ${n} з ${total} · ${stage?.name}`}</span>
          </div>
          <a href="#/settings" class="logo" aria-label="Налаштування Volta"><Logo /></a>
        </header>
        <div class="stage-pills" aria-label="Етапи">
          {program.stages.map((s) => (
            <span key={s.id} class={s.id === stage?.id ? 'on' : ''}>{s.name} · {s.weeks[0]}–{s.weeks[1]}</span>
          ))}
        </div>
        <section class="wk" aria-label="Поточний тиждень">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <span class="wk-chip">Тиждень {n} · {fmtRange(dates[0], dates[4])}</span>
            <span style="font-size:12px;font-weight:800">{doneDays} / {work.length} днів</span>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            <span class="wk-title">{wk?.theme}</span>
            {wk?.focus?.length > 0 && <span class="wk-sub">{wk.focus.join(', ')}</span>}
          </div>
          <div class="wk-grid">
            <div><Headphones size={16} color="#FFC700" /><b>{gram || '—'}</b><span>граматика тижня</span></div>
            <div><Chat size={16} color="#FFC700" /><b>{words ? `${words} слів` : '—'}</b><span>нових</span></div>
            {wk?.grammar && (
              <div class="wide">
                <span style="flex:none;margin-top:2px;display:flex"><Book size={16} color="#FFC700" /></span>
                <div style="display:flex;flex-direction:column;gap:4px;min-width:0"><span>Граматика тижня</span><b style="font-size:16px;line-height:1.3">{wk.grammar}</b></div>
              </div>
            )}
          </div>
        </section>
        <Roadmap program={program} today={real} pct={pct} nh={neohelDone()} />
        <section class="chk-sec" aria-label="Цей тиждень">
          <div class="chk-h"><span class="ic2"><MapIcon size={17} /></span><h2>Цей тиждень</h2></div>
          {dates.map((d, i) => {
            const [am, pm] = lessons[d] || [];
            const hol = holiday(program, d);
            const off = isOff(d);
            const both = getWalk(d, 'am')?.finished && getWalk(d, 'pm')?.finished;
            const today = d === real;
            const title = hol || (off ? 'Вихідний' : am?.title || (d < real ? '—' : 'Ще не складено'));
            const sub = hol ? 'Свято, прогулянок немає' : off ? 'Програма зсунулась на день' : am?.hint || '';
            return (
              <a key={d} class={`row${today ? ' now' : ''}`} href={am ? `?date=${d}` : undefined} style="text-decoration:none">
                <span style={`width:22px;flex:none;font-size:12px;font-weight:700;color:${today ? '#FFFFFF' : '#B5B5B5'}`}>{DAYS[i]}</span>
                {both ? (
                  <span class="ic done"><Check size={17} width={2.6} /></span>
                ) : today && !hol && !off ? (
                  <span class="ic y"><Play size={16} /></span>
                ) : (
                  <span class="ic dash" />
                )}
                <span class="txt">
                  <span class="t1" style={hol || off ? 'color:#B5B5B5' : ''}>{title}</span>
                  {sub && <span class="t2">{sub}</span>}
                </span>
              </a>
            );
          })}
        </section>
        {next.length > 0 && (
          <section class="chk-sec" aria-label="Далі">
            <div class="chk-h"><span class="ic2"><Flag size={17} /></span><h2>Далі в «{stage?.name_in || stage?.name}»</h2></div>
            {next.map((w) => (
              <div class="row" key={w.n} style="padding:12px 16px 12px 12px">
                <span class="ic" style="font-size:12px;font-weight:800">{w.n}</span>
                <span class="txt">
                  <span class="t1">{w.theme}</span>
                  <span class="t2">{fmtRange(weekStart(program, w.n), addDays(weekStart(program, w.n), 4))}</span>
                </span>
              </div>
            ))}
          </section>
        )}
        {stage?.gate && (
          <div class="gate">
            <span class="ic2"><Flag size={18} /></span>
            <div style="display:flex;flex-direction:column;gap:2px">
              <span style="font-size:12px;font-weight:800">{nextStage ? `Перехід до «${nextStage.name_to || nextStage.name}»` : 'Фініш'}</span>
              <span class="small">{nextStage ? `коли ${stage.gate.charAt(0).toLowerCase()}${stage.gate.slice(1)}` : stage.gate}</span>
            </div>
          </div>
        )}
      </div>
      <Nav tab="program" />
    </>
  );
}
