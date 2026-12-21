// Розмова з Claude: картка на «Сьогодні» (бриф, «Почати розмову») і екран «Підсумок розмови».
// Бриф пише Claude у lessons/<дата>/talk.json; підсумок іде в progress/<дата>-talk.json.
import { useEffect, useState } from 'preact/hooks';
import { getWalk, updateWalk } from './store.js';
import { syncSoon } from './sync.js';
import { parseSummary, talkText } from './talk.js';
import { Back, Check, Chevron, Headphones, Mic } from './icons.jsx';

// Проєкт «Volta · розмова» з правилами в інструкціях: туди йде лише бриф.
// Запасний шлях — звичайний новий чат, куди копіюємо правила разом із брифом.
const PROJECT_URL = 'https://claude.ai/code/project/chan_01LVMVbQvm5jrigTVcv4de1U';
const CHAT_URL = 'https://claude.ai/new';

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // запасний шлях для старих браузерів
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.cssText = 'position:fixed;opacity:0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  }
}

const score = (w) => w?.summary?.scoreN;

// Картинка на весь екран: тап по фото відкриває, тап будь-де закриває
function PicZoom({ image, onClose }) {
  useEffect(() => {
    const esc = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, []);
  return (
    <div class="pic-zoom" role="dialog" aria-label="Картинка на весь екран" onClick={onClose}>
      <img src={image.url} alt={image.alt || 'Картинка'} />
      <button class="circle pic-zoom-x" aria-label="Закрити">✕</button>
    </div>
  );
}

// Рольова гра: на екрані лише твоя картка. Картка Claude (інша мета) є тільки в брифі,
// який копіюється кнопкою без показу: у чаті бриф не розгортай.
function RoleCard({ card, prep }) {
  return (
    <span class="role-card">
      <span class="lbl">Твоя картка{prep ? ` · ${Math.round(prep / 60)} хв на підготовку` : ''}</span>
      {card.role && <b>{card.role}</b>}
      {card.goal && <span>Мета: {card.goal}</span>}
      {(card.limits || []).map((x) => <span key={x}>• {x}</span>)}
      {card.el && <span lang="el" class="dim">{card.el}</span>}
      <span class="dim">Картку Claude не видно: у нього інша мета, треба домовитися.</span>
    </span>
  );
}

export function TalkCard({ talk, rules, date }) {
  const [copied, setCopied] = useState(false);
  const [zoom, setZoom] = useState(null);
  const w = getWalk(date, 'talk');
  if (w?.saved) {
    const s = score(w);
    return (
      <a class="row" href="#/talk" style="padding:12px 16px 12px 12px;text-decoration:none">
        <span class="ic done"><Check size={17} /></span>
        <span class="txt">
          <span class="t1" style="font-weight:700">Розмова з Claude{s ? ` · ${s[0]} з ${s[1]}` : ''}</span>
          <span class="t2">{w.summary?.errors?.length || 0} помилок у картки · {w.summary?.topic || talk.title_uk}</span>
        </span>
        <Chevron size={18} color="#B5B5B5" />
      </a>
    );
  }
  const start = async (full) => {
    const ok = await copy(full ? talkText(rules, talk) : `${(talk.brief || '').trim()}\n`);
    setCopied(ok ? (full ? 'full' : 'ok') : 'fail');
    updateWalk(date, 'talk', (x) => { x.opened ||= new Date().toISOString(); });
    if (ok) window.open(full ? CHAT_URL : PROJECT_URL, '_blank', 'noopener');
  };
  return (
    <section class="talk" aria-label="Розмова з Claude">
      {zoom && <PicZoom image={zoom} onClose={() => setZoom(null)} />}
      <div class="talk-head">
        <span class="talk-ic"><Headphones size={18} color="#111111" /></span>
        <div class="txt">
          <b>Розмова з Claude{talk.trial ? ' · проба' : ''}</b>
          <span>{talk.trial ? '' : 'Після прогулянки · '}у навушниках · {talk.minutes || '10–15'} хв</span>
        </div>
        {talk.week_n && <span class="talk-n">{talk.week_n}<br />цього тижня</span>}
      </div>
      <span class="talk-title"><span lang="el">{talk.title_el}</span>{talk.title_uk && <span class="dim"> · {talk.title_uk}</span>}</span>
      <ol class="talk-parts">
        {(talk.parts || []).map((p, i) => (
          <li key={i}>
            <span class="talk-num">{i + 1}</span>
            <span class="txt">
              <span class="lbl">{p.title}</span><span>{p.text}</span>
              {p.card && <RoleCard card={p.card} prep={p.prep} />}
              {p.kind === 'picture' && p.image?.url && (
                <span class="talk-pic">
                  <button class="talk-pic-btn" onClick={() => setZoom(p.image)} aria-label="Відкрити картинку на весь екран">
                    <img src={p.image.url} alt={p.image.alt || p.text || 'Картинка для опису'} loading="lazy" />
                  </button>
                  <a class="dim" href={p.image.page || p.image.url} target="_blank" rel="noopener">{p.image.credit || 'Wikimedia Commons'}</a>
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>
      {talk.watch?.length > 0 && (
        <div style="display:flex;flex-direction:column;gap:6px">
          <span class="lbl">Claude стежитиме за</span>
          <div class="chips">{talk.watch.map((x) => <span key={x}>{x}</span>)}</div>
        </div>
      )}
      <button class="talk-start" onClick={() => start(false)}><Mic size={18} color="#111111" width={2.2} />Почати розмову</button>
      <span class="talk-hint">
        {copied === 'fail'
          ? 'Не вдалося скопіювати. Спробуй ще раз.'
          : copied
            ? 'Бриф скопійовано. Встав у нову розмову проєкту й надішли текстом. Коли Claude напише «Έτοιμος!», вмикай голос і починай.'
            : 'Volta скопіює бриф і відкриє проєкт «Volta · розмова». Встав, надішли, а коли Claude напише «Έτοιμος!», вмикай голос.'}
      </span>
      <button class="linkbtn" onClick={() => start(true)}>Без проєкту: правила й бриф у звичайний чат</button>
      <a class="btn ghost talk-paste" href="#/talk">Вставити підсумок</a>
    </section>
  );
}

export function TalkScreen({ date, talk }) {
  const w = getWalk(date, 'talk');
  const [raw, setRaw] = useState(w?.raw || '');
  const [mine, setMine] = useState(() => new Set(w?.mine || []));
  const [msg, setMsg] = useState('');
  const sum = parseSummary(raw);

  const paste = async () => {
    try {
      const t = await navigator.clipboard.readText();
      if (!t) return setMsg('Буфер порожній: скопіюй блок у Claude.');
      setRaw(t);
      setMsg(parseSummary(t) ? '' : 'У скопійованому тексті немає блоку «ПІДСУМОК VOLTA».');
    } catch {
      setMsg('Немає доступу до буфера: встав текст у поле нижче.');
    }
  };
  const flip = (i) => setMine((m) => {
    const n = new Set(m);
    n.has(i) ? n.delete(i) : n.add(i);
    return n;
  });
  const save = () => {
    updateWalk(date, 'talk', (x) => {
      x.started ||= new Date().toISOString();
      x.raw = raw;
      x.summary = sum;
      x.mine = [...mine].sort();
      x.saved = new Date().toISOString();
      x.topic = talk?.title_uk || sum.topic;
    });
    syncSoon(0);
    location.hash = '#/';
  };

  return (
    <div class="screen" style="gap:18px">
      <header class="pl-head">
        <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
        <div class="pl-title"><b>Підсумок розмови</b><span class="sub">{talk?.title_uk ? `Розмова з Claude · ${talk.title_uk}` : 'Розмова з Claude'}</span></div>
        <span style="width:48px;height:48px" />
      </header>
      <button class="btn ghost" onClick={paste} style="display:flex;align-items:center;justify-content:center;gap:8px">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="3" width="8" height="4" rx="1" /><path d="M8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2" /></svg>
        Вставити з буфера
      </button>
      {msg && <span class="talk-hint" role="status">{msg}</span>}
      <label class="lbl" for="talk-raw">Текст від Claude</label>
      <textarea id="talk-raw" class="talk-raw" rows={sum ? 3 : 8} value={raw} placeholder="ПІДСУМОК VOLTA…" onInput={(e) => setRaw(e.currentTarget.value)} />
      {raw && !sum && <span class="talk-hint">Блок «ПІДСУМОК VOLTA» не знайдено. Напиши Claude «підсумок» і скопіюй його відповідь.</span>}
      {sum && (
        <>
          <div class="talk-stats">
            <div><b>{sum.scoreN ? `${sum.scoreN[0]} з ${sum.scoreN[1]}` : '—'}</b><span>оцінка</span></div>
            <div><b>{sum.partsN ? `${sum.partsN[0]} з ${sum.partsN[1]}` : '—'}</b><span>частини</span></div>
            <div><b>{sum.errors.length}</b><span>помилок</span></div>
          </div>
          {sum.topic && <span class="talk-hint" style="text-align:left">Тема: {sum.topic}</span>}
          {sum.recovery && <span class="talk-hint" style="text-align:left">Взаєморозуміння: {sum.recovery}</span>}
          <h2 class="talk-h">Помилки → картки</h2>
          {sum.errors.length ? (
            <ul class="talk-list">
              {sum.errors.map((e, i) => (
                <li key={i}>
                  {e.was && <s lang="el" class="dim">{e.was}</s>}
                  <b lang="el">{e.right}</b>
                  {e.why && <span class="dim">{e.why}</span>}
                </li>
              ))}
            </ul>
          ) : <span class="talk-hint" style="text-align:left">Помилок немає.</span>}
          {sum.errors.length > 0 && <span class="talk-hint" style="text-align:left">Правильні фрази прийдуть у вечірніх плейлистах.</span>}
          {sum.doubts.length > 0 && (
            <>
              <h2 class="talk-h">Сумнівно</h2>
              <span class="talk-hint" style="text-align:left;margin-top:-10px">Може бути збій розпізнавання. Картка буде, лише якщо позначиш «моя помилка».</span>
              <ul class="talk-list">
                {sum.doubts.map((d, i) => (
                  <li key={i} class="doubt">
                    <span class="txt">
                      {d.heard && <span class="dim">записалось: {d.heard}</span>}
                      <b lang="el">{d.maybe}</b>
                    </span>
                    <label class="mine"><input type="checkbox" checked={mine.has(i)} onChange={() => flip(i)} />моя помилка</label>
                  </li>
                ))}
              </ul>
            </>
          )}
          {sum.words.length > 0 && (
            <>
              <h2 class="talk-h">Нові слова</h2>
              <div class="chips">{sum.words.map((x) => <span key={x.el}><span lang="el">{x.el}</span>{x.uk ? ` — ${x.uk}` : ''}</span>)}</div>
            </>
          )}
          {sum.next.length > 0 && (
            <div class="notice"><span class="lbl">Наступного разу</span><b style="font-size:16px;font-weight:600;line-height:1.4">{sum.next.join(' ')}</b></div>
          )}
          <button class="btn" onClick={save}>{w?.saved ? 'Зберегти зміни' : 'Зберегти'}</button>
        </>
      )}
    </div>
  );
}
