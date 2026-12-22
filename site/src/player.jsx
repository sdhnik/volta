import { useState } from 'preact/hooks';
import { engine } from './engine.js';
import { examLines } from './timeline.js';
import { aboutMeText } from './offline.js';
import { asked, cueText } from './story.js';
import { fmtTime, gender } from './data.js';
import { currentPart, isActive, PartRow, SLOT } from './today.jsx';
import { Back, Bulb, Down, Flag, Headphones, ListIcon, NextIcon, Pause, Play, Speaker, Check } from './icons.jsx';

const VOICE = { f: 'Жінка', m: 'Чоловік' };
const PODCAST = { wondergreek4u: 'WonderGreek4U', 'super-easy-greek': 'Super Easy Greek', speakasap: 'SpeakASAP', '50languages': '50LANGUAGES', neohel: 'NeoHel A2', deltos: 'Πες το Ελληνικά', linguatree: 'Linguatree', katerina: 'Katerina', 'greek-na-sluh': 'Греческий на слух', 'youtube-a2': 'YouTube A2', 'greek-vo-sne': 'Греческий во сне' };
const srcName = (part) => PODCAST[(part.podcast || part.media)?.source] || (part.type === 'media' ? 'Аудіо' : 'Подкаст');
const LT_TIP = 'Коли викладач ставить запитання, відповідай уголос до того, як відповість студент.';

function Stage({ part, seg, lt }) {
  const item = seg?.item ?? -1;
  if (part.type === 'lt') {
    const n = part.lt?.lesson;
    const total = lt?.lessons?.length || 120;
    return (
      <div class="stage lt">
        <div style="display:flex;flex-direction:column;gap:4px">
          <span class="lbl">Урок {n} з {total}</span>
          <span class="ttl">{part.subtitle || part.title}</span>
          {lt?.lessons?.find((l) => l.n === n)?.topic && <span style="font-size:16px;font-weight:700">{lt.lessons.find((l) => l.n === n).topic}</span>}
        </div>
        <div class="tip"><span style="flex:none;display:flex"><Bulb size={20} color="#FFC700" /></span><span>{part.tip || LT_TIP}</span></div>
      </div>
    );
  }
  if (part.type === 'story') return <StoryStage part={part} />;
  if (part.type === 'podcast' || part.type === 'media') {
    const e = part.podcast || part.media || {};
    return (
      <div class="stage lt">
        <div style="display:flex;flex-direction:column;gap:4px">
          <span class="lbl">{srcName(part)}{(seg?.track ?? e.n) ? ` · ${part.type === 'media' ? 'трек' : 'епізод'} ${seg?.track ?? e.n}${e.tracks ? ` (${(seg?.trackIndex ?? 0) + 1} з ${e.tracks.length})` : ''}` : ''}</span>
          <span class="ttl">{part.title}</span>
          {part.subtitle && <span style="font-size:16px;font-weight:700">{part.subtitle}</span>}
        </div>
        {part.tip && <div class="tip"><span style="flex:none;display:flex"><Bulb size={20} color="#FFC700" /></span><span>{part.tip}</span></div>}
      </div>
    );
  }
  if (part.type === 'exam' && (item >= 0 || ['instruction', 'option', 'task', 'read', 'rec'].includes(seg?.role))) return <ExamStage part={part} seg={seg} />;
  if (item < 0) {
    return (
      <div class="stage">
        <span class="lbl">{seg?.role === 'chime' ? 'Наступна частина' : 'Зараз'}</span>
        <span class="el say" style="color:#FFFFFF">{part.title}</span>
        {part.intro && <span class="lbl" style="max-width:280px">{part.intro}</span>}
      </div>
    );
  }
  if (part.type === 'dialogue') {
    const line = part.lines[item];
    const slow = (part.speeds || [])[seg.pass] === 'slow';
    return (
      <div class="stage">
        <span class="lbl">{part.shadow && seg.role === 'answer' ? 'Повтори вголос' : `${VOICE[line.voice || 'f']} · ${slow ? 'повільно' : 'у звичайному темпі'}`}</span>
        <span class="el say" lang="el">{line.el}</span>
        <span class="lbl" style="font-size:16px;color:#FFFFFF">{line.uk}</span>
      </div>
    );
  }
  if (part.type === 'explain') {
    const line = part.lines[item];
    return (
      <div class="stage">
        <span class="lbl">Пояснення</span>
        {line.el && <span class="el say" lang="el">{line.el}</span>}
        <span class="lbl" style="font-size:16px;color:#FFFFFF;max-width:300px">{line.uk}</span>
      </div>
    );
  }
  const it = (part.items || [])[item];
  if (!it) return <div class="stage" />;
  if (part.type === 'questions') {
    // відповідь показуємо, коли звучить зразок: спершу відповідай сам
    const shown = seg.role === 'el' || (seg.kind === 'gap' && seg.role !== 'answer');
    return (
      <div class="stage">
        <span class="lbl">{seg.role === 'repeat' ? 'Повтори відповідь уголос' : 'Відповідай уголос'}</span>
        <span class="el say" lang="el" style="color:#FFFFFF">{it.el}</span>
        <span class="lbl" style="font-size:16px">{it.uk}</span>
        <Down size={20} color="#6A6A6A" />
        {it.open ? (
          <span class="lbl" style="max-width:280px">Без зразка: відповідай своїми словами, 2–3 речення</span>
        ) : (
          <>
            <span class={`el${shown ? '' : ' hidden'}`} lang="el" style="font-size:20px">{shown ? answerText(it) : '…'}</span>
            <span class="lbl" style={{ visibility: shown ? 'visible' : 'hidden' }}>{it.answer_uk || (it.me ? 'твоя відповідь' : ' ')}</span>
          </>
        )}
      </div>
    );
  }
  // грецьку показуємо, коли вона звучить: спершу спробуй згадати сам
  const segs = part.segs.filter((s) => s.item === item);
  const revealed = segs.findIndex((s) => s.role === 'el') <= segs.indexOf(seg) && seg.role !== 'uk' && seg.role !== 'answer' && seg.role !== 'tick';
  const g = gender(it.el);
  return (
    <div class="stage">
      <span class="lbl">Як сказати грецькою?</span>
      <span class="uk">{it.uk}</span>
      <Down size={20} color="#6A6A6A" />
      <span class={`el${revealed ? '' : ' hidden'}`} lang="el">{revealed ? it.el : '…'}</span>
      <span class="lbl" style={{ visibility: revealed ? 'visible' : 'hidden' }}>{[it.translit, g].filter(Boolean).join(' · ') || ' '}</span>
    </div>
  );
}

// Сцена серіалу: текст сцени не показуємо, лише запитання, яке звучить, і зразок після паузи
export function StoryStage({ part }) {
  const t = engine.audio.currentTime || 0;
  const cue = engine.seg?.role === 'story' ? (part.scene?.cues || []).find((c) => t >= c.start && t < c.end) : null;
  if (!cue) {
    return (
      <div class="stage">
        <span class="lbl">Серіал</span>
        <span class="el say" lang="el" style="color:#FFFFFF">Η Σκιά</span>
        <span class="lbl">{part.title}</span>
      </div>
    );
  }
  const waiting = cue.answer_start !== undefined && t >= cue.answer_start && t < cue.answer_end;
  const shown = cue.answer_end !== undefined && t >= cue.answer_end;
  const { ask, reply } = cueText(cue);
  return (
    <div class="stage">
      <span class="lbl">{waiting ? 'Відповідай уголос' : shown ? (cue.kind === 'find' ? 'Було в записі' : 'Повтори вголос') : 'Слухай запитання'}</span>
      <span class="el say" style="color:#FFFFFF">{ask}</span>
      {asked(cue) && <Down size={20} color="#6A6A6A" />}
      {asked(cue) && <span class={`el${shown ? '' : ' hidden'}`} style="font-size:20px">{shown ? reply : '…'}</span>}
    </div>
  );
}

function AboutStory({ part }) {
  const n = (part.scene?.cues || []).filter(asked).length;
  return (
    <div class="box">
      <span style="font-size:16px;font-weight:700">Як слухати</span>
      <span class="small">Коли Міхаліс питає, відповідай уголос до зразка{n ? ` (запитань у сцені: ${n})` : ''}. «Назад» на навушниках повторить останнє запитання й позначить його як важке.</span>
      <span class="small">Після прогулянки сцену можна послухати ще раз: «Прослухані епізоди» на головному екрані.</span>
    </div>
  );
}

const answerText = (it) => (it.open ? 'без зразка, своїми словами' : it.me ? aboutMeText(it.me.id, it.me.level) || 'Твоя відповідь (текст у volta-media)' : it.answer);

export const EXAM_TASK = { tf: 'Σωστό ή Λάθος', choice: 'Вибери відповідь', fill: 'Впиши слово', match: 'Підбери місце' };

// Завдання іспиту: читання завдання → запис (текст не показуємо) → відповіді з поясненням пастки
function ExamStage({ part, seg }) {
  const item = seg?.item ?? -1;
  const task = EXAM_TASK[part.task] || 'Завдання іспиту';
  if (item < 0) {
    const q = seg?.q;
    const rec = seg?.role === 'rec';
    const plays = part.plays ?? 2;
    return (
      <div class="stage">
        <span class="lbl">{rec ? `Запис · ${(seg.pass ?? 0) + 1} з ${plays}` : seg?.role === 'read' ? 'Подумай, що треба почути' : `Завдання іспиту · ${task}`}</span>
        {seg?.role === 'instruction' && <span class="el say" lang="el">{part.instruction}</span>}
        {seg?.role === 'option' && <span class="el say" lang="el">{part.options?.[seg.opt]?.el}</span>}
        {seg?.role === 'option' && <span class="lbl" style="font-size:16px">{part.options?.[seg.opt]?.uk}</span>}
        {q !== undefined && (
          <>
            <span class="el say" lang="el" style="color:#FFFFFF">{q + 1}. {part.items[q].el}</span>
            {(part.items[q].options || []).map((o) => <span key={o} lang="el" style="font-size:16px">{o}</span>)}
          </>
        )}
        {(rec || seg?.role === 'read') && <span class="el say" style="color:#FFFFFF">{rec ? 'Слухай уважно до кінця фрази' : `${part.items?.length || 0} пунктів`}</span>}
      </div>
    );
  }
  const it = part.items[item];
  const shown = ['el', 'why'].includes(seg.role) || (seg.kind === 'gap' && seg.role !== 'answer' && seg.role !== 'q');
  return (
    <div class="stage">
      <span class="lbl">{task} · відповідай уголос</span>
      <span class="el say" lang="el" style="color:#FFFFFF">{item + 1}. {it.el}</span>
      {(it.options || []).map((o) => <span key={o} lang="el" style="font-size:16px">{o}</span>)}
      <Down size={20} color="#6A6A6A" />
      <span class={`el${shown ? '' : ' hidden'}`} lang="el" style="font-size:20px">{shown ? it.answer : '…'}</span>
      <span class="lbl" style={{ visibility: shown && it.why ? 'visible' : 'hidden', maxWidth: '300px' }}>{it.why || ' '}</span>
    </div>
  );
}

function Bar({ part }) {
  const pos = engine.partPos;
  const dur = Math.max(part.dur, pos);
  const seek = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    engine.seekPart(((e.clientX - r.left) / r.width) * dur);
  };
  return (
    <div class="bar-wrap">
      <div class="bar-hit" onClick={seek} role="slider" aria-label="Позиція в частині" aria-valuemin={0} aria-valuemax={Math.round(dur)} aria-valuenow={Math.round(pos)}>
        <div class="bar"><div style={{ width: `${(100 * pos) / Math.max(1, dur)}%` }} /></div>
      </div>
      <div class="times"><span>{fmtTime(pos)}</span><span>−{fmtTime(dur - pos)}</span></div>
    </div>
  );
}

function TextList({ part, seg, done }) {
  const lines = part.type === 'exam' ? examLines(part, seg?.item ?? -1, done) : part.type === 'dialogue' ? part.lines : part.type === 'explain' ? part.lines.map((l) => ({ el: l.el || '', uk: l.uk || '' })) : part.type === 'questions' ? (part.items || []).map((q) => ({ el: q.el, uk: answerText(q) })) : part.items || [];
  const cur = seg?.item ?? -1;
  return (
    <>
      <div class="text-head">
        <h2>Текст</h2>
        <span class="sub" style="display:flex;align-items:center;gap:6px"><span class="dot" />позначено як важке</span>
      </div>
      {lines.map((l, i) => (
        <button key={i} class={`line${i === cur ? ' cur' : i < cur ? ' past' : ''}`} onClick={() => !l.rec && engine.gotoItem(i)}>
          <span class="a"><b lang="el">{l.el}</b><span>{l.uk}</span></span>
          {i === cur ? <Speaker size={20} color="#FFC700" /> : engine.isHard(i) ? <span class="hd" aria-label="Важке" /> : null}
        </button>
      ))}
    </>
  );
}

function AboutLT({ part, lt, dl }) {
  const n = part.lt?.lesson || 0;
  const total = lt?.lessons?.length || 120;
  return (
    <>
      <div class="text-head" style="justify-content:flex-start;gap:10px">
        <span class="ic" style="flex:none;width:36px;height:36px;border-radius:50%;background:#2A2A2A;display:flex;align-items:center;justify-content:center"><Headphones size={17} /></span>
        <h2>Про урок</h2>
      </div>
      <div class="box">
        <div class="r"><span>Курс Complete Greek</span><span>{n} / {total}</span></div>
        <div class="bar2"><div style={{ width: `${(100 * n) / total}%` }} /></div>
        <span class="small">LT у програмі лише для кількох тем: перед уроком іде пояснення українською</span>
      </div>
      {part.review?.length > 0 && (
        <div class="box">
          <span style="font-size:12px;font-weight:700">Що повторимо після уроку</span>
          <div style="display:flex;flex-wrap:wrap;gap:8px">
            {part.review.map((w) => <span lang="el" style="border:1.5px solid #FFFFFF;border-radius:999px;padding:6px 12px;font-size:12px;font-weight:700">{w}</span>)}
          </div>
        </div>
      )}
      <div class="small" style="display:flex;align-items:center;gap:8px;margin:0 4px">
        <Check size={14} color="#B5B5B5" />
        Аудіо з сервера Language Transfer{dl.state === 'ready' ? ' · збережено офлайн' : ''}
      </div>
    </>
  );
}

function AboutPodcast({ part }) {
  const e = part.podcast || part.media || {};
  return (
    <>
      <div class="text-head" style="justify-content:flex-start;gap:10px">
        <span class="ic" style="flex:none;width:36px;height:36px;border-radius:50%;background:#2A2A2A;display:flex;align-items:center;justify-content:center"><Headphones size={17} /></span>
        <h2>Про епізод</h2>
      </div>
      <div class="box">
        <span style="font-size:16px;font-weight:700">{e.title || part.title}</span>
        {part.why && <span class="small">{part.why}</span>}
      </div>
      {part.find && (
        <div class="box">
          <span style="font-size:16px;font-weight:700">Завдання Міхаліса</span>
          <span class="small">{part.find}</span>
        </div>
      )}
      <div class="small" style="display:flex;align-items:center;gap:8px;margin:0 4px">
        <Check size={14} color="#B5B5B5" />
        {part.type === 'media' ? 'Аудіо з приватного сховища volta-media, на телефоні лише на сьогодні' : 'Аудіо з сервера подкасту, у Volta лише посилання'}
      </div>
    </>
  );
}

function Sheet({ s, close, lt }) {
  const cur = currentPart(s);
  const total = s.parts.filter((p) => !p.bonus).reduce((t, p) => t + p.dur, 0);
  return (
    <div class="sheet-bg" onClick={close}>
      <section class="sheet" role="dialog" aria-label={`Частини: ${SLOT[s.slot].name.toLowerCase()}`} onClick={(e) => e.stopPropagation()}>
        <span class="grip" aria-hidden="true" />
        <div class="sheet-head">
          <h2>{s.slot === 'am' ? 'Частини ранку' : 'Частини вечора'}</h2>
          <span class="sub" style="font-weight:700">{Math.round(total / 60)} хв</span>
        </div>
        {s.parts.map((p) => (
          <div key={p.id} style={{ borderRadius: '18px', boxShadow: p.index === cur ? '0 0 0 2px #FFC700' : 'none' }}>
            <PartRow s={s} p={p} cur={cur} lt={lt} onClick={() => { if (isActive(s, p)) engine.toggle(); else engine.gotoPart(p.index); close(); }} />
          </div>
        ))}
        <span class="small" style="text-align:center;margin-top:4px">Тап на частину — перейти до неї</span>
      </section>
    </div>
  );
}

export function Player({ session: s, dl }) {
  const [sheet, setSheet] = useState(false);
  const part = engine.part;
  const seg = engine.seg;
  if (!part) return <div class="center">Плейлист порожній</div>;
  const main = s.parts.filter((p) => !p.bonus);
  const next = s.parts[engine.pi + 1];
  const lt = s.lt;
  const itemsTotal = part.type === 'dialogue' ? part.lines.length : part.items?.length;
  const chip = part.type === 'lt' ? 'Language Transfer' : part.type === 'story' ? 'Η Σκιά' : part.type === 'podcast' || part.type === 'media' ? srcName(part) : seg?.item >= 0 && itemsTotal ? `${part.title} · ${seg.item + 1} з ${itemsTotal}` : part.title;
  const hardNow = !['lt', 'podcast', 'media'].includes(part.type) && seg?.item >= 0 && engine.isHard(seg.item);
  const flashing = engine.flash && Date.now() - engine.flash < 1500;
  const finished = engine.done;

  return (
    <>
      <header class="pl-head top">
        <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
        <div class="pl-title">
          <b>{SLOT[s.slot].name} · {part.bonus ? 'бонус' : `частина ${Math.min(engine.pi + 1, main.length)} з ${main.length}`}</b>
          <span class="sub" style="font-weight:500">{s.lesson.title}</span>
        </div>
        <button class="circle" aria-label="Список частин" onClick={() => setSheet(true)}><ListIcon size={20} /></button>
      </header>
      <div class="pl">
        <section class="np" aria-label="Зараз грає">
          <div class="np-top">
            <span class="chip">{finished ? 'Плейлист завершено' : chip}</span>
            <button class={`hard-btn${hardNow || flashing ? ' on' : ''}`} aria-label="Позначити як важке й повторити" onClick={() => engine.replayHard()}>
              <Flag size={16} color={hardNow || flashing ? '#FFFFFF' : '#111111'} />
              {flashing ? 'Повторюю' : 'Важко'}
            </button>
          </div>
          {finished ? (
            <div class="stage">
              <span class="el say" style="color:#FFFFFF">Готово!</span>
              <span class="lbl">Плейлист дограв. Перевірка чекає на головному екрані.</span>
            </div>
          ) : (
            <Stage part={part} seg={seg} lt={lt} />
          )}
          {engine.error && <div class="err">{engine.error}</div>}
          <Bar part={part} />
          <div class="ctrls">
            <button class="c-rate" aria-label="Швидкість відтворення" onClick={() => engine.cycleRate()}>{engine.rate.toFixed(1)}×</button>
            <button class="c-seek" aria-label="Назад 10 секунд" onClick={() => engine.seekBy(-10)}>−10</button>
            <button class="c-play" aria-label={engine.playing ? 'Пауза' : 'Грати'} onClick={() => engine.toggle()}>
              {engine.playing ? <Pause /> : <Play size={26} color="#FFFFFF" />}
            </button>
            <button class="c-seek" aria-label="Вперед 10 секунд" onClick={() => engine.seekBy(10)}>+10</button>
            <button class="c-next" aria-label="Наступна частина" onClick={() => engine.nextPart()}><NextIcon /></button>
          </div>
        </section>
      </div>
      <section class="text" aria-label="Текст частини">
        {part.type === 'lt' ? <AboutLT part={part} lt={lt} dl={dl} /> : part.type === 'story' ? <AboutStory part={part} /> : part.type === 'podcast' || part.type === 'media' ? <AboutPodcast part={part} /> : <TextList part={part} seg={seg} done={finished || s.walk?.parts?.[part.id]?.status === 'done'} />}
        {next && (
          <button class="next-row sticky" onClick={() => setSheet(true)}>
            <span class="num">{next.bonus ? '+' : next.index + 1}</span>
            <span style="flex:1;display:flex;flex-direction:column;gap:1px;min-width:0">
              <span class="sub">Далі</span>
              <span style="font-size:16px;font-weight:700;overflow:hidden;white-space:nowrap;text-overflow:ellipsis">{next.title}</span>
            </span>
            <span class="sub">{fmtTime(next.dur)}</span>
          </button>
        )}
      </section>
      {sheet && <Sheet s={s} lt={lt} close={() => setSheet(false)} />}
    </>
  );
}
