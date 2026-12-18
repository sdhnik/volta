import { useState } from 'preact/hooks';
import { updateWalk } from './store.js';
import { heardItem, heardPart, syncSoon } from './sync.js';
import { Back, Book, Chat, Flag } from './icons.jsx';

// Що питати в перевірці: слова й репліки з частин, які ти чув (без LT і подкастів)
export function checkItems(s) {
  const words = [];
  const phrases = [];
  for (const p of s?.parts || []) {
    if (!heardPart(s.walk?.parts?.[p.id])) continue;
    const st = s.walk?.parts?.[p.id];
    if (p.type === 'words' || p.type === 'review')
      (p.items || []).forEach((it, i) => heardItem(st, i) && words.push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, uk: it.uk }));
    if (p.type === 'dialogue')
      (p.lines || []).forEach((it, i) => heardItem(st, i) && phrases.push({ key: `${p.id}:${i}`, part: p.id, i, el: it.el, uk: it.uk }));
  }
  return { words, phrases, total: words.length + phrases.length };
}

// Перевірка ще чекає: прогулянку завершено, а перевірки не було й не пропущено
export const needsCheck = (s) => !!s?.walk?.finished && !s.walk.checked && !s.walk.checkSkipped && checkItems(s).total > 0;

export function CheckScreen({ s }) {
  const { words, phrases } = checkItems(s);
  const [hard, setHard] = useState(() => {
    if (s.walk?.check) return { ...s.walk.check };
    // позначене «назад» у дорозі вже відмічене
    const h = {};
    for (const x of s.walk?.hard || []) if (x.item !== undefined) h[`${x.part}:${x.item}`] = true;
    return h;
  });
  const flip = (k) => setHard((h) => {
    const n = { ...h };
    if (n[k]) delete n[k];
    else n[k] = true;
    return n;
  });
  const count = (list) => list.filter((x) => hard[x.key]).length;
  const total = count(words) + count(phrases);
  const name = s.slot === 'am' ? 'ранку' : 'вечора';

  const save = (skip = false) => {
    updateWalk(s.date, s.slot, (w) => {
      if (skip) w.checkSkipped = true;
      else {
        const keep = {};
        for (const x of [...words, ...phrases]) if (hard[x.key]) keep[x.key] = { el: x.el, uk: x.uk };
        w.check = keep;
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
          Тапни слова й фрази, які не згадав або сплутав. Решта зарахується як «знаю».
          {s.walk?.hard?.length ? ' Позначене «назад» у дорозі вже відмічено.' : ''}
        </p>
      </section>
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
      <div style="margin-top:auto;display:flex;flex-direction:column;gap:10px">
        <button class="btn" style="min-height:56px" onClick={() => save()}>{total ? `Готово · важких: ${total}` : 'Готово · усе згадав'}</button>
        <button class="linkbtn" onClick={() => save(true)}>Пропустити перевірку</button>
        <span class="small" style="text-align:center">
          {s.slot === 'am' ? 'Збережеться в прогрес, о 13:00 вечір врахує це' : 'Збережеться в прогрес, о 3:00 ранок врахує це'}
        </span>
      </div>
    </div>
  );
}
