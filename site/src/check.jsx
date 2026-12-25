import { useState } from 'preact/hooks';
import { updateWalk } from './store.js';
import { heardItem, heardPart, isActive, syncSoon } from './sync.js';
import { Back, Book, Chat, Flag } from './icons.jsx';

// Що питати в перевірці: слова й репліки з частин, які ти чув (без LT і подкастів)
export function checkItems(s) {
  const active = [];
  const words = [];
  const phrases = [];
  const exam = [];
  const open = [];
  for (const p of s?.parts || []) {
    if (!heardPart(s.walk?.parts?.[p.id])) continue;
    const st = s.walk?.parts?.[p.id];
    if (p.type === 'words' || p.type === 'review')
      (p.items || []).forEach((it, i) => heardItem(st, i) && (isActive(p, it) ? active : words).push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, uk: it.uk }));
    if (p.type === 'dialogue')
      (p.lines || []).forEach((it, i) => heardItem(st, i) && phrases.push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, uk: it.uk }));
    // завдання іспиту: пункти, ключ яких уже прозвучав (відповідь уголос звіряєш із ключем)
    if (p.type === 'exam')
      (p.items || []).forEach((it, i) => heardItem(st, i) && exam.push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, answer: it.answer, task: p.task, title: p.title }));
    // непідготовлені запитання: чи вдалося відповісти хоч щось
    if (p.type === 'questions')
      (p.items || []).forEach((it, i) => it.open && heardItem(st, i) && open.push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, uk: it.uk }));
  }
  return { active, words, phrases, exam, open, total: active.length + words.length + phrases.length + exam.length + open.length };
}

// Перевірка ще чекає: прогулянку завершено, а перевірки не було й не пропущено
export const needsCheck = (s) => !!s?.walk?.finished && !s.walk.checked && !s.walk.checkSkipped && checkItems(s).total > 0;

// Три відповіді для активних слів. Підказка — теж не самостійно.
export const ANSWERS = [['self', 'Самостійно'], ['hint', 'З підказкою'], ['miss', 'Не згадав']];

export function CheckScreen({ s }) {
  const { active, words, phrases, exam, open } = checkItems(s);
  // помилки в завданнях іспиту й непідготовлені запитання без відповіді (окремо від «важко» карток)
  const [miss, setMiss] = useState(() => ({ ...(s.walk?.exam || {}) }));
  const flipMiss = (k) => setMiss((m) => {
    const n = { ...m };
    if (n[k]) delete n[k];
    else n[k] = true;
    return n;
  });
  const examWrong = exam.filter((x) => miss[x.key]).length;
  const [hard, setHard] = useState(() => {
    if (s.walk?.check) return { ...s.walk.check };
    // позначене «назад» у дорозі вже відмічене
    const h = {};
    for (const x of s.walk?.hard || []) if (x.item !== undefined) h[`${x.part}:${x.item}`] = true;
    return h;
  });
  // відповіді на активні слова; «назад» у дорозі одразу означає «не згадав», решта чекає вибору
  const [answers, setAnswers] = useState(() => {
    if (s.walk?.answers) return { ...s.walk.answers };
    const a = {};
    for (const x of active) if (hard[x.key]) a[x.key] = 'miss';
    return a;
  });
  const answer = (k, v) => setAnswers((a) => {
    const n = { ...a };
    if (n[k] === v) delete n[k];
    else n[k] = v;
    return n;
  });
  const left = active.filter((x) => !answers[x.key]).length;
  const flip = (k) => setHard((h) => {
    const n = { ...h };
    if (n[k]) delete n[k];
    else n[k] = true;
    return n;
  });
  const count = (list) => list.filter((x) => hard[x.key]).length;
  const total = count(words) + count(phrases) + active.filter((x) => answers[x.key] && answers[x.key] !== 'self').length;
  const name = s.slot === 'am' ? 'ранку' : 'вечора';

  const save = (skip = false) => {
    updateWalk(s.date, s.slot, (w) => {
      if (skip) w.checkSkipped = true;
      else {
        const keep = {};
        for (const x of [...words, ...phrases]) if (hard[x.key]) keep[x.key] = { el: x.el, uk: x.uk };
        for (const x of active) if (answers[x.key] && answers[x.key] !== 'self') keep[x.key] = { el: x.el, uk: x.uk };
        w.check = keep;
        w.answers = Object.fromEntries(active.filter((x) => answers[x.key]).map((x) => [x.key, answers[x.key]]));
        const m = {};
        for (const x of [...exam, ...open]) if (miss[x.key]) m[x.key] = true;
        w.exam = m;
        w.checked = new Date().toISOString();
        delete w.checkSkipped;
      }
    });
    syncSoon(0);
    location.hash = '#/';
  };

  return (
    <div class="screen" style="gap:20px">
      <header class="pl-head">
        <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
        <div class="pl-title"><b>Перевірка {name}</b><span class="small">близько хвилини</span></div>
        <span style="width:48px" />
      </header>
      <section class="np" aria-label="Перевірка" style="gap:8px">
        <h1 style="margin:0;font-size:28px;line-height:1.1;font-weight:800;letter-spacing:-0.01em">Що не згадалося?</h1>
        <p style="margin:0;font-size:12px;line-height:1.45;font-weight:600;color:#3A3000">
          {active.length ? 'Активним словам познач одну з трьох відповідей. Без відповіді слово лишиться неперевіреним. ' : ''}
          {words.length + phrases.length ? `${active.length ? 'Далі тапни' : 'Тапни'} слова й фрази, які не згадав або сплутав. Решта зарахується як «знаю».` : ''}
          {s.walk?.hard?.length ? ' Позначене «назад» у дорозі вже відмічено.' : ''}
          {exam.length || open.length ? ' Нижче — завдання: познач, де відповідь не збіглася з ключем.' : ''}
        </p>
      </section>
      {active.length > 0 && (
        <section class="chk-sec" aria-label="Активні слова">
          <div class="chk-h"><span class="ic2"><Book size={17} /></span><h2>Активні слова{left ? ` · без відповіді ${left} з ${active.length}` : ''}</h2></div>
          {active.map((x) => (
            <div key={x.key} class="chk3">
              <b lang="el">{x.el}</b>
              <span class="chk-uk">{x.uk}</span>
              <div class="chk3-row" role="group" aria-label={`Як згадалося: ${x.el}`}>
                {ANSWERS.map(([v, label]) => (
                  <button key={v} class={answers[x.key] === v ? 'on' : ''} aria-pressed={answers[x.key] === v ? 'true' : 'false'} onClick={() => answer(x.key, v)}>{label}</button>
                ))}
              </div>
            </div>
          ))}
        </section>
      )}
      {words.length > 0 && (
        <section class="chk-sec" aria-label="Слова">
          <div class="chk-h"><span class="ic2"><Book size={17} /></span><h2>Слова · важких {count(words)} з {words.length}</h2></div>
          <div class="chk-grid">
            {words.map((x) => (
              <button key={x.key} class={`chk${hard[x.key] ? ' on' : ''}`} aria-pressed={hard[x.key] ? 'true' : 'false'} onClick={() => flip(x.key)}>
                <span class="chk-top"><b lang="el">{x.el}</b>{hard[x.key] && <Flag size={16} color="#111111" width={2.4} />}</span>
                <span class="chk-uk">{x.uk}</span>
              </button>
            ))}
          </div>
        </section>
      )}
      {phrases.length > 0 && (
        <section class="chk-sec" aria-label="Фрази">
          <div class="chk-h"><span class="ic2"><Chat size={17} /></span><h2>Фрази · важких {count(phrases)} з {phrases.length}</h2></div>
          {phrases.map((x) => (
            <button key={x.key} class={`chk wide${hard[x.key] ? ' on' : ''}`} aria-pressed={hard[x.key] ? 'true' : 'false'} onClick={() => flip(x.key)}>
              <span style="display:flex;flex-direction:column;gap:2px">
                <b lang="el" style="font-weight:700">{x.el}</b>
                <span class="chk-uk">{x.uk}</span>
              </span>
              <span class="chk-dot" />
            </button>
          ))}
        </section>
      )}
      {exam.length > 0 && (
        <section class="chk-sec" aria-label="Завдання іспиту">
          <div class="chk-h"><span class="ic2"><Flag size={17} /></span><h2>Завдання · правильно {exam.length - examWrong} з {exam.length}</h2></div>
          <span class="small" style="margin:-4px 4px 0">Тапни пункти, де твоя відповідь уголос не збіглася з ключем.</span>
          {exam.map((x, n) => (
            <>
            {(n === 0 || exam[n - 1].part !== x.part) && <span class="small" style="margin:4px 4px 0;font-weight:700">{x.title}</span>}
            <button key={x.key} class={`chk wide${miss[x.key] ? ' on' : ''}`} aria-pressed={miss[x.key] ? 'true' : 'false'} onClick={() => flipMiss(x.key)}>
              <span style="display:flex;flex-direction:column;gap:2px">
                <b lang="el" style="font-weight:700">{x.i + 1}. {x.el}</b>
                <span class="chk-uk" lang="el">→ {x.answer}</span>
              </span>
              <span class="chk-dot" />
            </button>
            </>
          ))}
        </section>
      )}
      {open.length > 0 && (
        <section class="chk-sec" aria-label="Запитання без підготовки">
          <div class="chk-h"><span class="ic2"><Chat size={17} /></span><h2>Без підготовки · не зміг {open.filter((x) => miss[x.key]).length} з {open.length}</h2></div>
          <span class="small" style="margin:-4px 4px 0">Тапни запитання, на які не вдалося відповісти навіть коротко.</span>
          {open.map((x) => (
            <button key={x.key} class={`chk wide${miss[x.key] ? ' on' : ''}`} aria-pressed={miss[x.key] ? 'true' : 'false'} onClick={() => flipMiss(x.key)}>
              <span style="display:flex;flex-direction:column;gap:2px">
                <b lang="el" style="font-weight:700">{x.el}</b>
                <span class="chk-uk">{x.uk}</span>
              </span>
              <span class="chk-dot" />
            </button>
          ))}
        </section>
      )}
      <div style="margin-top:auto;display:flex;flex-direction:column;gap:10px">
        <button class="btn" style="min-height:56px" onClick={() => save()}>{total ? `Готово · важких: ${total}` : left ? `Готово · неперевірених: ${left}` : active.length + words.length + phrases.length ? 'Готово · усе згадав' : 'Готово'}</button>
        <button class="linkbtn" onClick={() => save(true)}>Пропустити перевірку</button>
        <span class="small" style="text-align:center">
          {s.slot === 'am' ? 'Збережеться в прогрес, о 13:00 вечір врахує це' : 'Збережеться в прогрес, о 3:00 ранок врахує це'}
        </span>
      </div>
    </div>
  );
}
