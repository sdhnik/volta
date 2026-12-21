// «За столом»: картка на «Сьогодні» й екран вправи з фото (початок → бланк → результат).
// Урок: lessons/<дата>/desk.json; стан на телефоні: volta.walk.<дата>-desk; прогрес: progress/<дата>-desk.json.
import { useEffect, useRef, useState } from 'preact/hooks';
import { fmtTime } from './data.js';
import { deskResult, LETTERS, phaseLeft, PHASES } from './desk.js';
import { engine } from './engine.js';
import { playableUrl } from './offline.js';
import { getWalk, updateWalk } from './store.js';
import { syncNow, syncSoon } from './sync.js';
import { Back, Check, Chevron, Play } from './icons.jsx';

const SLOT = 'desk';

// ---- програвач: один <audio>, сегменти по черзі (тиша теж звук, тож згаслий екран не зупиняє вправу) ----
class DeskPlayer {
  constructor() {
    this.audio = new Audio();
    this.audio.preload = 'auto';
    this.key = null; // дата вправи
    this.segs = [];
    this.urls = [];
    this.si = 0;
    this.playing = false;
    this.error = null;
    this.lastSave = 0;
    this.listeners = new Set();
    const a = this.audio;
    a.addEventListener('ended', () => this.next());
    a.addEventListener('timeupdate', () => this.tick());
    a.addEventListener('play', () => this.set(true));
    a.addEventListener('pause', () => !a.ended && this.set(false));
    a.addEventListener('error', () => {
      // один зламаний файл не зупиняє вправу: пропускаємо його
      console.warn('за столом: не грає', this.segs[this.si]?.src);
      this.next();
    });
  }
  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
  emit() {
    this.listeners.forEach((l) => l());
  }
  set(p) {
    this.playing = p;
    this.emit();
  }
  get seg() {
    return this.segs[this.si];
  }
  get t() {
    return Math.min(this.audio.currentTime || 0, this.seg?.dur || 0);
  }
  // Готуємо всі файли наперед: перемикання в 'ended' синхронне, без очікування кешу
  async prepare(date, segs) {
    if (this.key === date && this.urls.length === segs.length) return;
    this.key = date;
    this.segs = segs;
    this.urls = await Promise.all(segs.map((s) => playableUrl(s.src)));
  }
  async start(date, segs, si = 0, t = 0) {
    if (engine.playing) engine.pause(); // прогулянка й вправа разом не грають
    this.error = null;
    try {
      await this.prepare(date, segs);
      this.si = Math.min(si, segs.length - 1);
      this.load(t);
      await this.audio.play();
    } catch (e) {
      console.warn(e);
      this.error = 'Не вдалося увімкнути звук. Натисни ще раз.';
      this.emit();
    }
  }
  load(t = 0) {
    const a = this.audio;
    a.src = this.urls[this.si] || this.seg.src;
    if (t > 0) a.currentTime = t;
  }
  next() {
    if (this.si >= this.segs.length - 1) {
      this.playing = false;
      save(this.key, (w) => {
        w.ended ||= new Date().toISOString();
        w.si = this.segs.length - 1;
        w.t = 0;
      });
      syncNow();
      this.emit();
      return;
    }
    this.si++;
    this.load();
    this.audio.play().catch(() => {});
    this.savePos(true);
    this.emit();
  }
  tick() {
    this.savePos(false);
    this.emit();
  }
  savePos(force) {
    const now = Date.now();
    if (!force && now - this.lastSave < 2000) return;
    this.lastSave = now;
    save(this.key, (w) => {
      w.si = this.si;
      w.t = Math.round(this.t * 10) / 10;
    });
  }
  stop() {
    this.audio.pause();
  }
}
export const deskPlayer = new DeskPlayer();

const save = (date, fn) => updateWalk(date, SLOT, fn);

function usePlayer() {
  const [, set] = useState(0);
  useEffect(() => deskPlayer.subscribe(() => set((n) => n + 1)), []);
}

// ---- картка на «Сьогодні» ----
export function DeskCard({ desk, date }) {
  const w = getWalk(date, SLOT);
  if (w?.checked) {
    const r = w.result;
    return (
      <a class="row" href="#/desk" style="padding:12px 16px 12px 12px;text-decoration:none">
        <span class="ic done"><Check size={17} /></span>
        <span class="txt">
          <span class="t1" style="font-weight:700">За столом{r ? ` · ${r.right} з ${r.total}` : ''}</span>
          <span class="t2">{desk.data.title || 'Аудіювання з фото'}</span>
        </span>
        <Chevron size={18} color="#B5B5B5" />
      </a>
    );
  }
  const going = w?.started && !w.ended;
  return (
    <a class="slot" href="#/desk" style="text-decoration:none">
      <span class="slot-row">
        <span class="slot-name"><Photo size={18} /> За столом</span>
        <span class="draft" style="border-style:solid">{going ? 'триває' : w?.ended ? 'перевір відповіді' : '5–7 хв'}</span>
      </span>
      <span class="slot-meta">
        <span>{desk.data.title || 'Аудіювання з фото'}</span>
        <span>{(desk.data.dialogues || []).length} діалогів · {(desk.data.pictures || []).length} фото</span>
      </span>
    </a>
  );
}

const Photo = ({ size = 18, color = '#FFFFFF' }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="8.5" cy="10" r="1.5" /><path d="M21 16l-5-5-8 8" />
  </svg>
);
const Wave = ({ color = '#FFC700' }) => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke={color} stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 11v2" /></svg>
);

function Head({ sub }) {
  return (
    <header class="pl-head">
      <a class="circle" href="#/" aria-label="Назад"><Back size={20} /></a>
      <div class="pl-title"><b>За столом</b><span class="sub">{sub}</span></div>
      <span style="width:48px;height:48px" />
    </header>
  );
}

// ---- екран ----
export function DeskScreen({ desk, date }) {
  usePlayer();
  const [zoom, setZoom] = useState(null);
  if (!desk) {
    return (
      <div class="screen">
        <Head sub="" />
        <div class="center">Сьогодні вправи за столом немає.</div>
      </div>
    );
  }
  const w = getWalk(date, SLOT) || {};
  const d = desk.data;
  let body;
  if (w.checked) body = <Result desk={desk} w={w} onZoom={setZoom} />;
  else if (w.started) body = <Sheet desk={desk} date={date} w={w} onZoom={setZoom} />;
  else body = <Start desk={desk} date={date} />;
  return (
    <>
      {body}
      {zoom !== null && <Zoom pics={d.pictures || []} at={zoom} onClose={() => setZoom(null)} live={w.started && !w.ended} />}
    </>
  );
}

function Start({ desk, date }) {
  const d = desk.data;
  const [testing, setTesting] = useState(false);
  const test = useRef(null);
  const steps = [
    ['Розглянь фото', `${d.look ?? 30} с, тап відкриває фото на весь екран`],
    ['Перше прослуховування', `${(d.dialogues || []).length} діалогів поспіль`],
    ['Пауза', `${d.pause ?? 20} с, можна відмічати`],
    ['Друге прослуховування', 'той самий запис'],
    ['Перевірка', 'ключі відкриються тільки тут'],
  ];
  const sound = () => {
    // пробний звук: перша фраза запису (номер діалогу), щоб виставити гучність
    const first = desk.segs.find((s) => s.kind === 'clip' && s.phase === 'pass1');
    if (!first) return;
    if (!test.current) test.current = new Audio();
    playableUrl(first.src).then((u) => {
      test.current.src = u;
      test.current.play().catch(() => {});
      setTesting(true);
      test.current.onended = () => setTesting(false);
    });
  };
  const go = () => {
    test.current?.pause();
    save(date, (w) => {
      w.started = new Date().toISOString();
      w.kind = d.kind || 'pictures';
      w.title = d.title || null;
      w.answers ||= {};
      w.si = 0;
      w.t = 0;
    });
    syncSoon();
    deskPlayer.start(date, desk.segs, 0, 0);
  };
  return (
    <div class="screen" style="gap:20px">
      <Head sub={d.title || 'Аудіювання з фото'} />
      <section class="np" style="gap:14px">
        <div class="np-top">
          <span class="desk-ic"><Photo size={24} color="#FFC700" /></span>
          <span class="chip">5–7 хв</span>
        </div>
        <h1 class="desk-h1">Аудіювання з фото</h1>
        <p class="desk-p">
          Новий запис, якого ти ще не чув. {(d.dialogues || []).length} коротких діалогів і {(d.pictures || []).length} фото
          {(d.pictures || []).length > (d.dialogues || []).length ? ': зайві теж будуть' : ''}.
        </p>
      </section>
      {desk.missing > 0 && (
        <div class="notice"><b>Запис ще озвучується</b><span>{desk.missing} фраз без звуку. Зачекай кілька хвилин і відкрий екран знову.</span></div>
      )}
      <section style="display:flex;flex-direction:column;gap:10px">
        <h2 class="desk-h2">Як проходить</h2>
        <ol class="box desk-steps">
          {steps.map(([a, b], i) => (
            <li key={a}><span class="num-c">{i + 1}</span><span><b>{a}</b><span class="small">{b}</span></span></li>
          ))}
        </ol>
      </section>
      <section style="display:flex;flex-direction:column;gap:10px">
        <h2 class="desk-h2">Перевірка звуку</h2>
        <button class="box desk-sound" onClick={sound} aria-label="Програти пробний звук">
          <span class="circle" style="width:52px;height:52px"><Play size={18} color="#FFFFFF" /></span>
          <span style="display:flex;flex-direction:column;gap:2px;text-align:left">
            <b>{testing ? 'Грає…' : 'Пробний звук'}</b>
            <span class="small">Постав гучність так, щоб чути без напруги</span>
          </span>
        </button>
        <p class="small" style="margin:0 4px;line-height:1.45">
          Як на екзамені: без паузи, перемотки й зміни швидкості. Якщо екран згасне, запис гратиме далі; якщо застосунок закриється, продовжиш з того ж місця.
        </p>
      </section>
      <button class="btn" style="min-height:56px" disabled={desk.missing > 0} onClick={go}>Почати</button>
    </div>
  );
}

function Sheet({ desk, date, w, onZoom }) {
  const d = desk.data;
  const active = deskPlayer.key === date && (deskPlayer.playing || deskPlayer.audio.src);
  const si = Math.min(active ? deskPlayer.si : w.si || 0, desk.segs.length - 1);
  const t = active ? deskPlayer.t : w.t || 0;
  const seg = desk.segs[si] || {};
  const ended = !!w.ended;
  const phase = ended ? 'end' : seg.phase;
  const pi = PHASES.findIndex((p) => p.id === phase);
  const dn = (d.dialogues || []).length;
  const answers = w.answers || {};
  const used = {};
  for (const [i, l] of Object.entries(answers)) if (l) used[l] = [...(used[l] || []), Number(i) + 1];
  const pick = (i, l) =>
    save(date, (x) => {
      x.answers ||= {};
      x.answers[i] = x.answers[i] === l ? null : l;
    });
  // після перезавантаження звук сам не ввімкнеться: потрібен дотик
  const paused = !ended && !deskPlayer.playing;
  const check = () => {
    const result = deskResult(d, answers);
    save(date, (x) => {
      x.checked = new Date().toISOString();
      x.result = { right: result.right, total: result.total, wrong: result.wrong };
    });
    syncNow();
    scrollTo(0, 0);
  };
  let status;
  if (ended) status = <><b class="desk-big">Запис завершено</b><span class="desk-p">Перевір відповіді, коли будеш готовий</span></>;
  else if (phase === 'look') status = <><b class="desk-big">Розглянь фото</b><span class="desk-p">Запис почнеться сам</span></>;
  else if (phase === 'pause') status = <><b class="desk-big">Пауза</b><span class="desk-p">Далі те саме вдруге</span></>;
  else status = <><b class="desk-big">{seg.dlg >= 0 ? `Діалог ${seg.dlg + 1} з ${dn}` : 'Інструкція'}</b><span class="desk-p">Без паузи, як на екзамені</span></>;
  return (
    <div class="screen" style="gap:16px">
      <Head sub={ended ? 'Перевірка' : PHASES[pi]?.name || ''} />
      <section class="np" style="gap:14px;padding:16px">
        <div class="desk-phases">
          {PHASES.map((p, i) => (
            <span key={p.id} class={i === pi ? 'on' : i < pi || ended ? 'done' : ''}>{p.name}</span>
          ))}
        </div>
        <div style="display:flex;align-items:center;gap:14px">
          <span class="desk-ic"><Wave /></span>
          <span style="flex:1;display:flex;flex-direction:column;gap:2px">{status}</span>
          {!ended && !paused && <b style="font-size:12px">−{fmtTime(phaseLeft(desk.segs, si, t))}</b>}
        </div>
        {!ended && phase !== 'look' && phase !== 'pause' && (
          <div class="desk-dots">
            {(d.dialogues || []).map((_, i) => (
              <div key={i}><div style={`width:${i < seg.dlg ? 100 : i === seg.dlg ? 50 : 0}%`} /></div>
            ))}
          </div>
        )}
        {paused && (
          <button class="btn" style="background:#111111;color:#FFFFFF !important" onClick={() => deskPlayer.start(date, desk.segs, w.si || 0, w.t || 0)}>
            {w.si ? 'Продовжити з того ж місця' : 'Увімкнути звук'}
          </button>
        )}
        {deskPlayer.error && <span class="err">{deskPlayer.error}</span>}
      </section>
      <section style="display:flex;flex-direction:column;gap:10px">
        {d.instruction && (
          <div style="margin:0 4px;display:flex;flex-direction:column;gap:2px">
            <b lang="el" style="font-size:16px;line-height:1.3">{d.instruction}</b>
            {d.instruction_uk && <span class="small">{d.instruction_uk}</span>}
          </div>
        )}
        <div class="desk-grid">
          {(d.pictures || []).map((p, i) => (
            <button key={p.id} class={`desk-pic${used[p.id] ? ' used' : ''}`} onClick={() => onZoom(i)} aria-label={`Фото ${p.id}, відкрити на весь екран`}>
              <img src={p.url} alt={`Фото ${p.id}`} loading="eager" style={p.pos ? `object-position:center ${p.pos}` : undefined} />
              <span class="desk-l">{p.id}</span>
              {used[p.id] && <span class="desk-n">{used[p.id].join(', ')}</span>}
            </button>
          ))}
        </div>
      </section>
      <section style="display:flex;flex-direction:column;gap:8px">
        <h2 class="desk-h2">Бланк</h2>
        {(d.dialogues || []).map((_, i) => {
          const cur = !ended && seg.dlg === i && (phase === 'pass1' || phase === 'pass2');
          return (
            <div key={i} class={`desk-row${cur ? ' cur' : ''}`}>
              <div class="desk-row-h"><span class={answers[i] || cur ? '' : 'dim'}>Діалог {i + 1}</span>{cur && <span class="y">звучить</span>}</div>
              <div class="desk-chips" role="group" aria-label={`Відповідь на діалог ${i + 1}`}>
                {(d.pictures || []).map((p) => (
                  <button key={p.id} aria-pressed={answers[i] === p.id ? 'true' : 'false'} class={answers[i] === p.id ? 'on' : ''} onClick={() => pick(i, p.id)}>{p.id}</button>
                ))}
              </div>
            </div>
          );
        })}
      </section>
      {ended ? (
        <button class="btn" style="min-height:56px" onClick={check}>Перевірити</button>
      ) : (
        <div style="display:flex;flex-direction:column;gap:8px">
          <button class="btn ghost" style="min-height:56px;color:#B5B5B5 !important" disabled>Перевірити</button>
          <span class="small" style="text-align:center">Відкриється після другого прослуховування</span>
        </div>
      )}
    </div>
  );
}

function Result({ desk, w, onZoom }) {
  const d = desk.data;
  const r = deskResult(d, w.answers || {});
  const pic = (id) => (d.pictures || []).find((p) => p.id === id);
  const idx = (id) => (d.pictures || []).findIndex((p) => p.id === id);
  const [open, setOpen] = useState(() => new Set(r.wrong));
  const toggle = (i) => setOpen((s) => {
    const n = new Set(s);
    n.has(i) ? n.delete(i) : n.add(i);
    return n;
  });
  const title = r.right === r.total ? 'Усе точно' : r.right >= r.total - 1 ? 'Майже все точно' : r.right * 2 >= r.total ? 'Половина є' : 'Цей запис був складний';
  return (
    <div class="screen" style="gap:16px">
      <Head sub="Результат" />
      <section class="np" style="gap:14px">
        <div class="np-top">
          <span class="desk-ic"><Check size={24} color="#FFC700" /></span>
          <span class="chip">{r.right} з {r.total}</span>
        </div>
        <h1 class="desk-h1">{title}</h1>
        <p class="desk-p">{r.wrong.length ? 'Діалоги з помилкою варто переслухати. ' : ''}Картки й статистика слів не змінюються.</p>
      </section>
      <section style="display:flex;flex-direction:column;gap:10px">
        {r.items.map((it) => {
          const dl = d.dialogues[it.i];
          const p = pic(it.key);
          return (
            <div key={it.i} class="box" style="padding:12px 14px 12px 12px;gap:12px">
              <button class="desk-res" onClick={() => toggle(it.i)} aria-expanded={open.has(it.i) ? 'true' : 'false'}>
                {p && <img src={p.url} style={p.pos ? `object-position:center ${p.pos}` : undefined} alt={`Фото ${it.key}`} onClick={(e) => { e.stopPropagation(); onZoom(idx(it.key)); }} />}
                <span style="flex:1;display:flex;flex-direction:column;gap:2px;text-align:left">
                  <b>Діалог {it.i + 1} → {it.key}</b>
                  <span class="small">{it.ok ? p?.alt || '' : `Ти: ${it.answer || 'без відповіді'}${it.answer && pic(it.answer)?.alt ? ` · ${pic(it.answer).alt}` : ''}`}</span>
                </span>
                {it.ok ? <Check size={18} color="#FFC700" /> : <span aria-label="помилка" style="font-size:18px;font-weight:800">✕</span>}
              </button>
              {open.has(it.i) && (
                <div class="desk-text">
                  <span class="small" style="font-weight:800">Текст діалогу</span>
                  {(dl.lines || []).map((l, k) => (
                    <span key={k} style="display:flex;flex-direction:column;gap:2px">
                      <b lang="el">— {l.el}</b>
                      {l.uk && <span class="small">{l.uk}</span>}
                    </span>
                  ))}
                  {dl.hint && <span class="small" style="line-height:1.4">Підказка: {dl.hint}</span>}
                </div>
              )}
            </div>
          );
        })}
        {r.extra.map((id) => (
          <div key={id} class="box desk-extra">
            <img src={pic(id)?.url} alt={`Фото ${id}`} style="opacity:.5" onClick={() => onZoom(idx(id))} />
            <span style="flex:1;display:flex;flex-direction:column;gap:2px">
              <b>Зайве: {id}</b>
              <span class="small">{pic(id)?.alt ? `${pic(id).alt}, ` : ''}у записі його не було</span>
            </span>
          </div>
        ))}
      </section>
      <a class="btn" href="#/" style="min-height:56px;display:flex;align-items:center;justify-content:center;text-decoration:none">Готово</a>
    </div>
  );
}

// Фото на весь екран: гортання вбік, автор і ліцензія під фото; запис тим часом грає далі
function Zoom({ pics, at, onClose, live }) {
  usePlayer();
  const [i, setI] = useState(at);
  const x0 = useRef(null);
  const go = (k) => setI((n) => (n + k + pics.length) % pics.length);
  useEffect(() => {
    const key = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowRight') go(1);
      if (e.key === 'ArrowLeft') go(-1);
    };
    addEventListener('keydown', key);
    return () => removeEventListener('keydown', key);
  }, []);
  const p = pics[i];
  if (!p) return null;
  const seg = deskPlayer.seg;
  return (
    <div class="desk-zoom" role="dialog" aria-label={`Фото ${p.id} на весь екран`}
      onTouchStart={(e) => (x0.current = e.touches[0].clientX)}
      onTouchEnd={(e) => {
        const dx = e.changedTouches[0].clientX - (x0.current ?? 0);
        if (Math.abs(dx) > 40) go(dx < 0 ? 1 : -1);
      }}>
      <div class="desk-zoom-top">
        <span class="desk-zoom-l">{p.id} <span>· {i + 1} з {pics.length}</span></span>
        <button class="circle" style="background:#1C1C1C;border:0" onClick={onClose} aria-label="Закрити">✕</button>
      </div>
      <div class="desk-zoom-img" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); go(e.clientX - r.left > r.width / 2 ? 1 : -1); }}>
        <img src={p.full || p.url} alt={`Фото ${p.id}`} />
      </div>
      <div class="desk-zoom-dots">{pics.map((_, k) => <span key={k} class={k === i ? 'on' : ''} />)}</div>
      <div class="desk-zoom-bottom">
        {live && seg && (
          <div class="box" style="flex-direction:row;align-items:center;gap:12px;padding:12px 14px">
            <Wave />
            <span style="flex:1;font-size:12px;font-weight:700">
              {seg.phase === 'look' ? 'Розглядаєш фото' : seg.phase === 'pause' ? 'Пауза' : seg.dlg >= 0 ? `Діалог ${seg.dlg + 1} · запис грає далі` : 'Запис грає далі'}
            </span>
          </div>
        )}
        <span class="small" style="text-align:center">
          Гортай убік до інших фото{p.credit ? ' · ' : ''}
          {p.credit && (p.page ? <a href={p.page} target="_blank" rel="noopener" style="color:#B5B5B5">{p.credit}</a> : p.credit)}
        </span>
      </div>
    </div>
  );
}
