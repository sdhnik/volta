// «За столом»: аудіювання з фото (lessons/<дата>/desk.json, формат у docs/daily-run.md).
// Увесь хід вправи — один ланцюжок звуків, разом з тишею на розгляд фото й паузою між прослуховуваннями:
// так фаза не губиться, коли екран згасає, а після перезавантаження продовжуємо з того ж сегмента.
//
// Сегмент: { kind, src, dur, phase: 'look'|'pass1'|'pause'|'pass2'|'end', dlg, start }

import { cardId } from './data.js';
import { fxVoice, UI } from './timeline.js';

export const LETTERS = ['Α', 'Β', 'Γ', 'Δ', 'Ε', 'ΣΤ', 'Ζ', 'Η'];
// Номер діалогу перед ним, як на іспиті (озвучує Nestoras, tools/tts.py бере той самий список)
export const DLG_NAMES = ['Πρώτος διάλογος.', 'Δεύτερος διάλογος.', 'Τρίτος διάλογος.', 'Τέταρτος διάλογος.', 'Πέμπτος διάλογος.', 'Έκτος διάλογος.'];
export const DESK_DEFAULTS = { look: 30, pause: 20 };
export const PHASES = [
  { id: 'look', name: 'Фото' },
  { id: 'pass1', name: '1-й раз' },
  { id: 'pause', name: 'Пауза' },
  { id: 'pass2', name: '2-й раз' },
];

const SILENCE = [5, 2, 1, 0.5];
const SILENCE_DUR = { 5: 5.06, 2: 2.06, 1: 1.06, 0.5: 0.55 };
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

// Фрази, які треба озвучити (той самий порядок і голоси, що в tools/tts.py → desk_jobs)
export function deskJobs(desk) {
  const out = [];
  if (desk.instruction) out.push(['m', 'normal', desk.instruction]);
  (desk.dialogues || []).forEach((d, i) => {
    out.push(['m', 'normal', DLG_NAMES[i]]);
    for (const l of d.lines || []) out.push([fxVoice(l.voice || 'f', l.fx ?? desk.fx), desk.speed || 'normal', l.el]);
  });
  return out;
}

export async function buildDesk(desk, audioIndex) {
  let missing = 0;
  const clip = async (voice, speed, text, base) => {
    const e = audioIndex[await cardId(voice, speed, text)];
    if (!e) {
      missing++;
      return [];
    }
    return [{ ...base, kind: 'clip', src: `./audio/cards/${e.file}`, dur: e.duration || 2, text }];
  };
  const segs = [];
  segs.push(...gaps(desk.look ?? DESK_DEFAULTS.look, { phase: 'look', dlg: -1 }));
  for (const pass of ['pass1', 'pass2']) {
    if (pass === 'pass2') segs.push(...gaps(desk.pause ?? DESK_DEFAULTS.pause, { phase: 'pause', dlg: -1 }));
    if (pass === 'pass1' && desk.instruction) {
      segs.push(...(await clip('m', 'normal', desk.instruction, { phase: pass, dlg: -1 })));
      segs.push(...gaps(1, { phase: pass, dlg: -1 }));
    }
    for (const [i, d] of (desk.dialogues || []).entries()) {
      const b = { phase: pass, dlg: i };
      segs.push({ ...b, kind: 'cue', ...UI.tick });
      segs.push(...(await clip('m', 'normal', DLG_NAMES[i], b)));
      segs.push(...gaps(1, b));
      for (const l of d.lines || []) {
        segs.push(...(await clip(fxVoice(l.voice || 'f', l.fx ?? desk.fx), desk.speed || 'normal', l.el, b)));
        segs.push(...gaps(1 + (l.pause || 0), b));
      }
      segs.push(...gaps(2, b));
    }
  }
  segs.push({ phase: 'end', dlg: -1, kind: 'cue', ...UI.chime });
  let t = 0;
  for (const s of segs) {
    s.start = t;
    t += s.dur;
  }
  return { segs, dur: t, missing };
}

// Скільки секунд лишилося у фазі сегмента si (з позицією t усередині нього)
export function phaseLeft(segs, si, t = 0) {
  const ph = segs[si]?.phase;
  let left = -t;
  for (let i = si; i < segs.length && segs[i].phase === ph; i++) left += segs[i].dur;
  return Math.max(0, left);
}

// Результат: ключі з desk.dialogues[i].key, відповіді { <номер діалогу>: <літера> }
export function deskResult(desk, answers = {}) {
  const items = (desk.dialogues || []).map((d, i) => ({ i, key: d.key, answer: answers[i] || null, ok: answers[i] === d.key }));
  const used = new Set((desk.dialogues || []).map((d) => d.key));
  const extra = (desk.pictures || []).filter((p) => !used.has(p.id)).map((p) => p.id);
  return { items, right: items.filter((x) => x.ok).length, total: items.length, wrong: items.filter((x) => !x.ok).map((x) => x.i), extra };
}
