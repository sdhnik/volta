// Перетворює урок (lessons/<дата>/<am|pm>.json) на послідовність звуків для плеєра.
//
// Сегмент: { kind: 'clip'|'gap'|'cue', src, dur, part, item, role, text }
//   clip  фраза з audio/cards або урок LT
//   gap   пауза з тиші audio/ui/silence-*.mp3 (тиша теж звук, тож телефон не спить)
//   cue   службовий звук: tick між словами, chime між частинами
// item = номер слова чи репліки в частині, щоб «назад» повторював саме його.

import { cardId, ltAudioUrl, WORD_VOICE } from './data.js';
import { mediaUrl } from './offline.js';

export const UI = {
  tick: { src: './audio/ui/tick.mp3', dur: 0.24 },
  chime: { src: './audio/ui/chime.mp3', dur: 1.51 },
};
const SILENCE = [5, 2, 1, 0.5];
const SILENCE_DUR = { 5: 5.06, 2: 2.06, 1: 1.06, 0.5: 0.55 };

// Паузи (секунди)
export const PAUSE = {
  answer: 5, // на відповідь уголос після української підказки
  slowToNormal: 1,
  beforeHint: 8, // проблемне слово: спершу згадай сам, потім коротка підказка
  afterHint: 4, // і друга спроба
  afterWord: 2, // повторити за диктором
  afterIntro: 1,
  dialogueLine: 1,
  betweenSpeeds: 2,
  question: 8, // на відповідь уголос після запитання
  open: 15, // непідготовлене запитання (open: true): лише пауза на свою відповідь, зразка немає
  afterAnswer: 2, // повторити зразок відповіді
  examRead: 5, // завдання іспиту: «прочитати» завдання перед записом
  examAnswer: 4, // відповісти вголос на пункт завдання
  examPlays: 2, // запис звучить двічі, як на іспиті
};

export const ALL_UI_URLS = [UI.tick.src, UI.chime.src, ...SILENCE.map((s) => `./audio/ui/silence-${s}.mp3`)];

function gaps(sec, base) {
  const out = [];
  let left = sec;
  for (const s of SILENCE) {
    while (left >= s - 0.01) {
      out.push({ ...base, kind: 'gap', src: `./audio/ui/silence-${s}.mp3`, dur: SILENCE_DUR[s] });
      left -= s;
    }
  }
  return out;
}

// ctx.missing рахує фрази без озвучки: «Сьогодні» показує «N фраз без озвучки»
// Довга фраза на слух швидка навіть повільно, тож замість slow звучить pieces (шматками з паузами),
// а друге читання завжди у звичайному темпі. Як is_long і tempo у tools/tts.py: міняй разом.
const LONG = 11; // груп голосних
export const isLong = (text) =>
  (text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').match(/[αεηιουω]+/g) || []).length >= LONG;
export const tempo = (speed, text) => (speed === 'slow' && isLong(text) ? 'pieces' : speed);

async function clip(ctx, audioIndex, voice, speed, text, base) {
  // повільнішого варіанта ще немає (озвучка триває): краще швидша фраза, ніж тиша
  let e = null;
  for (const s of { pieces: ['pieces', 'slow', 'normal'], slow: ['slow', 'normal'] }[speed] || [speed]) {
    e = audioIndex[await cardId(voice, s, text)];
    if (e) break;
  }
  if (!e) {
    console.warn('немає озвучки', voice, speed, text);
    ctx.missing++;
    return [];
  }
  return [{ ...base, kind: 'clip', src: `./audio/cards/${e.file}`, dur: e.duration || 2, voice, speed, text }];
}

// Підказки до проблемних слів (приватне ядро, derived/volta-cards.json → hints): лише у звичайному повторенні.
// Перевірки (probe: перший вечір і через сім днів) завжди без підказок.
const hintFor = (part, it, hints) => (part.type === 'review' && !part.probe ? hints?.[it.el] : null);

export async function buildPart(part, pi, audioIndex, lt, ctx = { missing: 0 }) {
  const segs = [];
  const base = { part: pi, item: -1 };
  if (pi > 0) segs.push({ ...base, kind: 'cue', role: 'chime', ...UI.chime });
  if (part.intro) {
    segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', part.intro, { ...base, role: 'intro' })));
    segs.push(...gaps(PAUSE.afterIntro, base));
  }

  if (part.type === 'words' || part.type === 'review') {
    for (const [i, it] of (part.items || []).entries()) {
      const voice = it.voice || part.voice || WORD_VOICE; // фразу персонажа читає його голос
      const b = { part: pi, item: i };
      if (i > 0) segs.push({ ...b, kind: 'cue', role: 'tick', ...UI.tick });
      segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', it.uk, { ...b, role: 'uk' })));
      const hint = hintFor(part, it, ctx.hints);
      if (hint) {
        segs.push(...gaps(PAUSE.beforeHint, { ...b, role: 'answer' }));
        segs.push({ ...b, kind: 'clip', role: 'hint', src: hint.src, dur: hint.dur });
        segs.push(...gaps(PAUSE.afterHint, { ...b, role: 'answer', again: true }));
      } else segs.push(...gaps(part.pause ?? PAUSE.answer, { ...b, role: 'answer' }));
      const c = await clip(ctx, audioIndex, voice, tempo('slow', it.el), it.el, { ...b, role: 'el' });
      segs.push(...c);
      // довгу фразу після читання шматками встигаєш повторити вголос
      if (isLong(it.el)) segs.push(...gaps(Math.ceil(c[0]?.dur || 2) + 1, { ...b, role: 'repeat' }));
      else segs.push(...gaps(PAUSE.slowToNormal, b));
      segs.push(...(await clip(ctx, audioIndex, voice, 'normal', it.el, { ...b, role: 'el' })));
      segs.push(...gaps(PAUSE.afterWord, b));
    }
  } else if (part.type === 'dialogue') {
    const speeds = part.speeds || ['normal'];
    for (const [si, speed] of speeds.entries()) {
      if (si > 0) segs.push(...gaps(PAUSE.betweenSpeeds, base));
      for (const [i, line] of (part.lines || []).entries()) {
        const b = { part: pi, item: i, pass: si };
        if (i > 0 || si > 0) segs.push({ ...b, kind: 'cue', role: 'tick', ...UI.tick });
        const c = await clip(ctx, audioIndex, line.voice || 'f', tempo(speed, line.el), line.el, { ...b, role: 'el' });
        segs.push(...c);
        // шедоуінг: пауза, щоб повторити репліку вголос (її тривалість + 1 с)
        if (part.shadow) segs.push(...gaps(Math.ceil(c[0]?.dur || 2) + 1, { ...b, role: 'answer' }));
        else segs.push(...gaps(PAUSE.dialogueLine, b));
      }
    }
  } else if (part.type === 'questions') {
    // запитання (повільно) → пауза на відповідь → зразок відповіді (повільно, потім у темпі)
    // answer_voice: 'm' — відповідь від імені користувача, тоді питає жіночий голос (question_voices у tts.py)
    const [ask, reply] = part.answer_voice === 'm' ? ['f', 'm'] : ['m', 'f'];
    for (const [i, it] of (part.items || []).entries()) {
      const b = { part: pi, item: i };
      if (i > 0) segs.push({ ...b, kind: 'cue', role: 'tick', ...UI.tick });
      segs.push(...(await clip(ctx, audioIndex, ask, tempo('slow', it.el), it.el, { ...b, role: 'q' })));
      if (it.me) {
        // відповідь про користувача (приватно, volta-media about-me/): довша пауза на свою відповідь,
        // зразок → пауза повторити його вголос → зразок ще раз
        const dur = it.me.duration || 5;
        const me = { ...b, kind: 'clip', role: 'el', me: true, external: true, src: mediaUrl(`about-me/audio/${it.me.file}`), dur };
        segs.push(...gaps(it.pause ?? part.pause ?? mePause(dur), { ...b, role: 'answer' }));
        segs.push(me);
        segs.push(...gaps(Math.ceil(dur) + 2, { ...b, role: 'repeat' }));
        segs.push({ ...me });
        segs.push(...gaps(PAUSE.afterAnswer, b));
        continue;
      }
      if (it.open) {
        // непідготовлене запитання (діагностика, уточнення): відповідаєш сам, зразка немає
        segs.push(...gaps(it.pause ?? PAUSE.open, { ...b, role: 'answer' }));
        continue;
      }
      segs.push(...gaps(part.pause ?? PAUSE.question, { ...b, role: 'answer' }));
      segs.push(...(await clip(ctx, audioIndex, reply, tempo('slow', it.answer), it.answer, { ...b, role: 'el' })));
      segs.push(...gaps(PAUSE.slowToNormal, b));
      segs.push(...(await clip(ctx, audioIndex, reply, 'normal', it.answer, { ...b, role: 'el' })));
      segs.push(...gaps(PAUSE.afterAnswer, b));
    }
  } else if (part.type === 'explain') {
    // пояснення: українські рядки читає Поліна, грецькі приклади Несторас повільно, потім звичайно
    for (const [i, line] of (part.lines || []).entries()) {
      const b = { part: pi, item: i };
      if (line.uk) segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', line.uk, { ...b, role: 'uk' })));
      if (line.el) {
        if (line.uk) segs.push(...gaps(0.5, b));
        const voice = line.voice || WORD_VOICE;
        segs.push(...(await clip(ctx, audioIndex, voice, tempo('slow', line.el), line.el, { ...b, role: 'el' })));
        segs.push(...gaps(1, b));
        segs.push(...(await clip(ctx, audioIndex, voice, 'normal', line.el, { ...b, role: 'el' })));
      }
      segs.push(...gaps(1, b));
    }
  } else if (part.type === 'exam') {
    segs.push(...(await examSegs(ctx, audioIndex, part, pi)));
  } else if (part.type === 'media') {
    // один трек (media.src) або кілька поспіль (media.tracks), між ними тік
    const m = part.media || {};
    const tracks = m.tracks || [m];
    tracks.forEach((t, i) => {
      if (i > 0) segs.push({ ...base, kind: 'cue', role: 'tick', ...UI.tick });
      segs.push({ ...base, kind: 'clip', role: 'media', src: mediaUrl(t.src), dur: t.duration || 300, external: true, gain: t.gain || m.gain || 1, track: t.n, trackIndex: i });
    });
  } else if (part.type === 'story') {
    // серія аудіоісторії (#/story, поза прогулянками): один файл з volta-media; part.scene дає story.js
    const s = part.scene;
    segs.push({ ...base, kind: 'clip', role: 'story', src: s ? mediaUrl(s.file.includes('/') ? s.file : `story/audio/${s.file}`) : null, dur: s?.duration || part.story?.duration || 300, external: true });
  } else if (part.type === 'podcast') {
    const e = part.podcast || {};
    segs.push({ ...base, kind: 'clip', role: 'podcast', src: e.url || null, dur: e.duration || 300, external: true, gain: e.gain || 1 });
  } else if (part.type === 'lt') {
    const n = part.lt?.lesson;
    const info = lt?.lessons?.find((l) => l.n === n);
    let src = null;
    try {
      src = await ltAudioUrl(lt, n);
    } catch (e) {
      console.warn('LT недоступний', e);
    }
    segs.push({ ...base, kind: 'clip', role: 'lt', src, dur: info?.duration || 480, external: true });
  } else {
    console.warn('невідомий тип частини', part.type);
  }
  return segs;
}

// Голос запису завдання з ефектом: 'f+room' (шум аудиторії), 'm+phone' (погана колонка). Озвучка tts.py.
// Пауза на відповідь про себе: що довша відповідь-зразок, то більше часу (не менше 12 с)
export const mePause = (dur) => Math.max(12, Math.ceil(dur) + 8);

export const fxVoice = (voice, fx) => (fx ? `${voice}+${fx}` : voice);

// Завдання іспиту (task: tf | choice | fill | match). Порядок як на іспиті:
// інструкція → пояснення (guide) → завдання (місця для match, пункти, варіанти) → пауза «прочитати» → запис двічі →
// відповіді: пункт → пауза → відповідь (жіночий голос) → чому (Поліна). Пункти мають item лише у відповідях,
// тож «назад» повторює відповідь, а не читання завдання.
async function examSegs(ctx, audioIndex, part, pi) {
  const segs = [];
  const base = { part: pi, item: -1 };
  if (part.instruction) {
    segs.push(...(await clip(ctx, audioIndex, 'm', 'normal', part.instruction, { ...base, role: 'instruction' })));
    segs.push(...gaps(1, base));
  }
  // guide: українське пояснення, що робити, перед кожним кроком завдання (sources/exam-guides.json)
  const guide = part.guide || {};
  const say = async (uk) => {
    if (!uk) return;
    segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', uk, { ...base, role: 'guide', guide: { uk } })));
    segs.push(...gaps(1, { ...base, role: 'guide', guide: { uk } }));
  };
  for (const line of guide.how || []) {
    const b = { ...base, role: 'guide', guide: line };
    if (line.uk) segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', line.uk, b)));
    if (line.el) segs.push(...(await clip(ctx, audioIndex, 'm', 'slow', line.el, b)));
    segs.push(...gaps(0.5, b));
  }
  for (const [oi, o] of (part.options || []).entries()) {
    segs.push({ ...base, kind: 'cue', role: 'tick', ...UI.tick });
    segs.push(...(await clip(ctx, audioIndex, 'm', 'slow', o.el, { ...base, role: 'option', opt: oi })));
    segs.push(...gaps(0.5, base));
  }
  for (const [i, it] of (part.items || []).entries()) {
    segs.push({ ...base, kind: 'cue', role: 'tick', ...UI.tick });
    segs.push(...(await clip(ctx, audioIndex, 'm', 'slow', it.el, { ...base, role: 'task', q: i })));
    for (const opt of it.options || []) {
      segs.push(...gaps(0.5, { ...base, q: i }));
      segs.push(...(await clip(ctx, audioIndex, 'm', 'slow', opt, { ...base, role: 'task', q: i })));
    }
  }
  segs.push(...gaps(part.read_pause ?? PAUSE.examRead, { ...base, role: 'read' }));
  await say(guide.play);
  const speed = part.speed || 'normal';
  for (let pass = 0; pass < (part.plays ?? PAUSE.examPlays); pass++) {
    if (pass > 0) await say(guide.again);
    segs.push(...gaps(PAUSE.betweenSpeeds, { ...base, role: 'rec', pass }));
    for (const [li, line] of (part.recording || []).entries()) {
      const b = { ...base, role: 'rec', pass, line: li };
      segs.push(...(await clip(ctx, audioIndex, fxVoice(line.voice || 'f', line.fx ?? part.fx), speed, line.el, b)));
      segs.push(...gaps(PAUSE.dialogueLine + (line.pause || 0), b));
    }
  }
  segs.push(...gaps(PAUSE.betweenSpeeds, base));
  await say(guide.answer);
  for (const [i, it] of (part.items || []).entries()) {
    const b = { part: pi, item: i };
    segs.push({ ...b, kind: 'cue', role: 'tick', ...UI.tick });
    segs.push(...(await clip(ctx, audioIndex, 'm', 'normal', it.el, { ...b, role: 'q' })));
    segs.push(...gaps(part.answer_pause ?? PAUSE.examAnswer, { ...b, role: 'answer' }));
    segs.push(...(await clip(ctx, audioIndex, 'f', 'normal', it.say || it.answer, { ...b, role: 'el' })));
    if (it.why) {
      segs.push(...gaps(0.5, b));
      segs.push(...(await clip(ctx, audioIndex, 'uk', 'normal', it.why, { ...b, role: 'why' })));
    }
    segs.push(...gaps(1, b));
  }
  return segs;
}

export async function buildPlaylist(lesson, audioIndex, lt, hints = null) {
  const parts = [];
  for (const [pi, part] of lesson.parts.entries()) {
    const ctx = { missing: 0, hints };
    const segs = await buildPart(part, pi, audioIndex, lt, ctx);
    let t = 0;
    for (const s of segs) {
      s.start = t;
      t += s.dur;
    }
    parts.push({ ...part, index: pi, segs, dur: t, missing: ctx.missing });
  }
  return parts;
}

export function partItemsCount(part) {
  if (part.type === 'words' || part.type === 'review') return part.items?.length || 0;
  if (part.type === 'dialogue') return part.lines?.length || 0;
  if (part.type === 'questions' || part.type === 'exam') return part.items?.length || 0;
  if (part.type === 'explain') return part.lines?.length || 0;
  return 0;
}

// Завдання іспиту в списку: ключ пункту видно лише тоді, коли його вже назвали вголос,
// а текст запису з перекладом — лише після завершення частини (перевірка без підказок)
export function examLines(part, cur, done) {
  const items = (part.items || []).map((q, i) => {
    const open = done || (cur >= 0 && i <= cur);
    return { el: `${q.el}${q.options ? ` (${q.options.join(' · ')})` : ''}`, uk: open ? `→ ${q.answer}${q.why ? ` · ${q.why}` : ''}` : '→ …' };
  });
  const rec = done ? (part.recording || []).map((l) => ({ el: l.el, uk: l.uk || '', rec: true })) : [{ el: 'Текст запису', uk: 'з’явиться після завершення завдання', rec: true }];
  return [...items, ...rec];
}

export function urlsOf(parts) {
  const set = new Set(ALL_UI_URLS);
  for (const p of parts) for (const s of p.segs) if (s.src && !s.src.startsWith('data:')) set.add(s.src);
  return [...set];
}
