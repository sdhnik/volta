import { engine } from './engine.js';
import { fmtMin, fmtTime, isoDate } from './data.js';
import { getWalk, partStatus } from './store.js';
import { Bars, Check, Chevron, Home, Logo, MapIcon, Moon, Pause, Play, Star, Sun, typeIcon } from './icons.jsx';

const DAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт'];
const WEEKDAY = ['Неділя', 'Понеділок', 'Вівторок', 'Середа', 'Четвер', "П'ятниця", 'Субота'];
const MONTH = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];
export const SLOT = { am: { name: 'Ранок', time: '9:00', Icon: Sun }, pm: { name: 'Вечір', time: '19:00', Icon: Moon } };

export const dateOf = (date) => (/^\d{4}-\d\d-\d\d$/.test(date) ? new Date(`${date}T12:00:00`) : new Date());

export function Header({ date }) {
  const d = dateOf(date);
  const wd = d.getDay();
  const h = new Date().getHours();
  const hello = wd === 6 ? 'Καλό Σάββατο!' : wd === 0 ? 'Καλή Κυριακή!' : h < 13 ? 'Καλημέρα!' : 'Καλησπέρα!';
  const sub = date.startsWith('_') ? 'Пробний урок' : `${WEEKDAY[wd]}, ${d.getDate()} ${MONTH[d.getMonth()]}`;
  return (
    <header class="head">
      <div style="display:flex;flex-direction:column;gap:4px">
        <h1 lang="el">{hello}</h1>
        <span class="sub">{sub}</span>
      </div>
      <a href="#/settings" class="logo" aria-label="Налаштування Volta"><Logo /></a>
    </header>
  );
}

export function Week({ date }) {
  const d = dateOf(date);
  const monday = new Date(d);
  monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const todayIso = isoDate(d);
  return (
    <div class="week" aria-label="Прогулянки цього тижня">
      {DAYS.map((name, i) => {
        const day = new Date(monday);
        day.setDate(monday.getDate() + i);
        const iso = isoDate(day);
        const both = getWalk(iso, 'am')?.finished && getWalk(iso, 'pm')?.finished;
        const cls = iso === todayIso ? 'today' : both ? 'done' : iso < todayIso ? 'missed' : '';
        return (
          <span class={`pill ${cls}`} key={name}>
            {both && <Check size={14} color={iso === todayIso ? '#111111' : '#FFFFFF'} />}
            {name}
          </span>
        );
      })}
    </div>
  );
}

export function Nav({ tab }) {
  const item = (id, href, label, Icon) => (
    <a href={href} class={tab === id ? 'on' : ''} aria-current={tab === id ? 'page' : undefined}>
      <Icon size={22} color={tab === id ? '#FFC700' : '#A8A8A8'} />
      {label}
    </a>
  );
  return (
    <nav class="nav" aria-label="Розділи">
      {item('today', '#/', 'Сьогодні', Home)}
      {item('progress', '#/progress', 'Прогрес', Bars)}
      {item('program', '#/program', 'Програма', MapIcon)}
    </nav>
  );
}

const mainParts = (s) => s.parts.filter((p) => !p.bonus);
const sum = (parts) => parts.reduce((t, p) => t + p.dur, 0);

// Поточна частина: та, що в плеєрі, або перша недослухана
export function currentPart(s) {
  if (engine.session?.date === s.date && engine.session?.slot === s.slot && !engine.done) return engine.pi;
  const i = s.parts.findIndex((p) => !partStatus(s.walk, p));
  return i < 0 ? 0 : i;
}

export function partSubtitle(p, lt) {
  if (p.subtitle) return p.subtitle;
  if (p.type === 'words' || p.type === 'review') {
    const words = (p.items || []).slice(0, 2).map((i) => i.el.replace(/^(ο|η|το|οι|τα) /, ''));
    return `${p.items?.length || 0} слів: ${words.join(', ')}…`;
  }
  if (p.type === 'dialogue') return (p.speeds || ['normal']).length > 1 ? 'Повільно → у звичайному темпі' : 'Діалог';
  if (p.type === 'lt') {
    const n = p.lt?.lesson;
    return lt?.lessons?.find((l) => l.n === n)?.topic || `Урок ${n} з ${lt?.lessons?.length || 120}`;
  }
  return '';
}

function dlLabel(dl) {
  if (dl.state === 'ready') return 'завантажено';
  if (dl.state === 'loading') return `завантажую ${Math.round((100 * dl.done) / Math.max(1, dl.total))}%`;
  if (dl.state === 'partial') return navigator.onLine ? 'частина не завантажилась' : 'потрібен інтернет';
  return '';
}

function Hero({ s, dl, open }) {
  const { name, time, Icon } = SLOT[s.slot];
  const main = mainParts(s);
  const bonus = s.parts.filter((p) => p.bonus);
  const cur = currentPart(s);
  const loaded = engine.session?.slot === s.slot && engine.session?.date === s.date;
  const playingThis = engine.playing && loaded;
  const done = main.filter((p) => partStatus(s.walk, p) === 'done').length;
  const status = s.walk?.finished ? 'пройдено' : s.fallback ? 'запасне' : dlLabel(dl);
  return (
    <section aria-label={`${name}: плейлист`} style="display:flex;flex-direction:column;gap:12px">
      <div class="hero" onClick={() => (location.hash = `#/play/${s.slot}`)} style="cursor:pointer">
        <span class="hero-top">
          <Icon size={18} color="#111111" />
          <span><b>{name} · {time}</b>{status && ` · ${status}`}</span>
        </span>
        <span class="hero-title">{s.lesson.title}</span>
        <div class="stars" role="img" aria-label={`Пройдено ${done} з ${main.length} частин`}>
          {main.map((p) => (
            <Star key={p.id} state={partStatus(s.walk, p) === 'done' ? 'done' : p.index === cur && s.walk?.started ? 'current' : ''} />
          ))}
        </div>
        <div class="hero-meta">
          <span><b>{main.length}</b> {main.length === 1 ? 'частина' : main.length < 5 ? 'частини' : 'частин'}</span>
          <span><b>{fmtMin(sum(main))}</b> хв{bonus.length ? ` + бонус ${fmtMin(sum(bonus))}` : ''}</span>
        </div>
        <button class="play-big" aria-label={playingThis ? 'Пауза' : `Слухати: ${name.toLowerCase()}`}
          onClick={(e) => {
            e.stopPropagation();
            if (loaded && !engine.done) engine.toggle();
            else open(s.slot, null, true);
          }}>
          {playingThis ? <Pause size={38} color="#111111" /> : <Play size={38} />}
        </button>
      </div>
    </section>
  );
}

function SmallSlot({ s, slot, date }) {
  const { name, time, Icon } = SLOT[slot];
  if (!s) {
    return (
      <section class="slot" aria-label={name}>
        <div class="slot-row"><span class="slot-name"><Icon size={18} color="#B5B5B5" />{name} · {time}</span></div>
        <div class="slot-meta"><span>{slot === 'pm' ? 'Ще не готовий' : 'Плейлиста немає'}</span></div>
      </section>
    );
  }
  const main = mainParts(s);
  const done = main.filter((p) => partStatus(s.walk, p) === 'done').length;
  const draft = slot === 'pm' && (s.lesson.draft ?? (date === isoDate(new Date()) && new Date().getHours() < 13));
  if (s.walk?.finished) {
    return (
      <a class="row" href={`#/play/${slot}`} style="padding:12px 16px 12px 12px;text-decoration:none">
        <span class="ic done"><Check size={17} /></span>
        <span class="txt">
          <span class="t1" style="display:flex;align-items:center;gap:6px;font-weight:700"><Icon size={16} />{name} · {time} · {done} з {main.length}</span>
          <span class="t2">{hardLine(s)}</span>
        </span>
        <Chevron size={18} color="#B5B5B5" />
      </a>
    );
  }
  return (
    <a class="slot" href={`#/play/${slot}`} style="text-decoration:none">
      <div class="slot-row">
        <span class="slot-name"><Icon size={18} color="#FFC700" />{name} · {time}</span>
        <span style="display:flex;align-items:center;gap:8px">
          {draft && <span class="draft">чернетка</span>}
          <Chevron size={20} />
        </span>
      </div>
      <div class="slot-meta">
        <span>{draft ? 'Оновиться о 13:00 після ранку' : s.walk?.started ? `Пройдено ${done} з ${main.length}` : s.lesson.title}</span>
        <span>~{fmtMin(sum(main))} хв</span>
      </div>
    </a>
  );
}

function hardLine(s) {
  const n = s.walk?.hard?.length || 0;
  if (!n) return 'Пройдено';
  return `Пройдено · важких: ${n}`;
}

// частина, що зараз у плеєрі (грає чи на паузі)
export const isActive = (s, p) =>
  engine.session?.date === s.date && engine.session?.slot === s.slot && engine.pi === p.index && !engine.done;

export function PartRow({ s, p, cur, onClick, lt }) {
  const st = partStatus(s.walk, p);
  const isCur = p.index === cur;
  const Icon = typeIcon(p);
  const title = p.title;
  const marquee = isCur && title.length > 24;
  return (
    <button class={`row${p.bonus ? ' bonus' : ''}`} onClick={onClick}>
      <span class="n">{p.bonus ? '' : p.index + 1}</span>
      {isCur ? (
        <span class="ic y">{isActive(s, p) && engine.playing ? <Pause size={16} color="#111111" /> : <Play size={16} />}</span>
      ) : st === 'done' ? (
        <span class="ic done"><Check size={17} width={2.6} /></span>
      ) : (
        <span class="ic"><Icon size={17} /></span>
      )}
      <span class="txt">
        {marquee ? (
          <span class="t1 marquee"><span>{title}<i />{title}<i /></span></span>
        ) : (
          <span class="t1">{title}</span>
        )}
        <span class="t2">{st === 'skipped' ? 'Пропущено' : partSubtitle(p, lt)}</span>
      </span>
      <span class="d">{fmtTime(p.dur)}</span>
    </button>
  );
}

function Weekend({ date }) {
  const d = dateOf(date);
  const monday = new Date(d);
  monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  let walks = 0;
  for (let i = 0; i < 5; i++) {
    const day = new Date(monday);
    day.setDate(monday.getDate() + i);
    const iso = isoDate(day);
    walks += ['am', 'pm'].filter((s) => getWalk(iso, s)?.finished).length;
  }
  return (
    <section class="hero" style="gap:16px">
      <span style="font-size:16px;font-weight:600">Тиждень завершено</span>
      <span class="hero-title" style="padding-right:0">Прогулянок немає.<br />Відпочивай.</span>
      <span style="font-size:16px;font-weight:600"><b style="font-weight:800">{walks} / 10</b> прогулянок цього тижня</span>
    </section>
  );
}

export function Today({ day, dl, open }) {
  const { am, pm } = day.sessions;
  const wd = dateOf(day.date).getDay();
  const weekend = (wd === 0 || wd === 6) && !day.date.startsWith('_');
  const hour = new Date().getHours();
  // велика картка: ранок до 14:00, поки не пройдений; потім вечір
  let focus = am && !am.walk?.finished && (hour < 14 || !pm) ? 'am' : pm ? 'pm' : am ? 'am' : null;
  if (engine.playing && engine.session?.date === day.date) focus = engine.session.slot;
  const s = focus && day.sessions[focus];

  return (
    <>
      <div class="screen">
        <Header date={day.date} />
        <Week date={day.date} />
        {s?.fallback && (
          <div class="notice">
            <b>{SLOT[focus].name}: новий плейлист не встиг</b>
            <span>Нічний запуск не спрацював, тож граю плейлист від {s.sourceDate.slice(8)}.{s.sourceDate.slice(5, 7)} ще раз. Повторення з карток зʼявиться разом з етапом 5.</span>
          </div>
        )}
        {!s && weekend && <Weekend date={day.date} />}
        {!s && !weekend && (
          <div class="notice">
            <b>Плейлистів на сьогодні ще немає</b>
            <span>Claude складає їх о 3:00 і 13:00. Пробний урок: <a href="?date=sample">відкрити</a>.</span>
          </div>
        )}
        {s && focus === 'pm' && <SmallSlot s={am} slot="am" date={day.date} />}
        {s && <Hero s={s} dl={dl} open={open} />}
        {s && focus === 'am' && <SmallSlot s={pm} slot="pm" date={day.date} />}
        {s && (
          <section class="parts" aria-label="Частини плейлиста">
            <h2>{focus === 'am' ? 'Що в ранку' : 'Що у вечорі'}</h2>
            {s.parts.map((p) => (
              <PartRow key={p.id} s={s} p={p} cur={currentPart(s)} lt={day.lt} onClick={() => (isActive(s, p) ? engine.toggle() : open(focus, p.index))} />
            ))}
          </section>
        )}
      </div>
      <Nav tab="today" />
    </>
  );
}
