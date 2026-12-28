// Календар програми з program.json: тижні, етапи, робочі дні, відсоток пройденого.
import { isoDate } from './data.js';
import { allWalks, getExam, isOff } from './store.js';

export const dayOf = (iso) => new Date(`${iso}T12:00:00`);
export const addDays = (iso, n) => {
  const d = dayOf(iso);
  d.setDate(d.getDate() + n);
  return isoDate(d);
};
const MONTHS = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];
const MONTHS_SHORT = ['січ', 'лют', 'бер', 'кві', 'тра', 'чер', 'лип', 'сер', 'вер', 'жов', 'лис', 'гру'];

export function fmtDay(iso) {
  const d = dayOf(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}
// «21–25 грудня» або «28 гру – 1 січ»
export function fmtRange(a, b) {
  const x = dayOf(a);
  const y = dayOf(b);
  if (x.getMonth() === y.getMonth()) return `${x.getDate()}–${y.getDate()} ${MONTHS[y.getMonth()]}`;
  return `${x.getDate()} ${MONTHS_SHORT[x.getMonth()]} – ${y.getDate()} ${MONTHS_SHORT[y.getMonth()]}`;
}

// Номер тижня програми (1…), 0 до старту
export function weekNo(program, iso) {
  if (!program?.start || iso < program.start) return 0;
  return Math.floor((dayOf(iso) - dayOf(program.start)) / (7 * 86400000)) + 1;
}
export const weekStart = (program, n) => addDays(program.start, (n - 1) * 7);
export const weekInfo = (program, n) => program?.weeks?.find((w) => w.n === n) || null;
export const stageOf = (program, n) =>
  program?.stages?.find((s) => n >= s.weeks[0] && n <= s.weeks[1]) || program?.stages?.at(-1) || null;

const isWeekday = (iso) => {
  const wd = dayOf(iso).getDay();
  return wd !== 0 && wd !== 6;
};
// З program.daily_from заняття щодня, також у вихідні й свята (tools/cards.py → walk_day)
const isDaily = (program, iso) => !!program?.daily_from && iso >= program.daily_from;
export const holiday = (program, iso) => (!isDaily(program, iso) && program?.holidays?.[iso]) || null;
// Прогулянок за програмою немає: субота, неділя чи свято до щоденного режиму
export const isRestDay = (program, iso) => !isDaily(program, iso) && (!isWeekday(iso) || !!holiday(program, iso));

export const DAY_NAMES = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Нд'];
// Дні тижня, у якому лежить iso: пн–пт, а з щоденним режимом ще й субота з неділею
export function weekDates(program, iso) {
  const monday = addDays(iso, -((dayOf(iso).getDay() + 6) % 7));
  return DAY_NAMES.map((_, i) => addDays(monday, i)).filter((d, i) => i < 5 || isDaily(program, d));
}

// Дні з прогулянками від старту до дня перед екзаменом
export function walkingDays(program) {
  const out = [];
  if (!program?.start) return out;
  const end = getExam(program);
  for (let d = program.start; d < end; d = addDays(d, 1)) if (!isRestDay(program, d) && !isOff(d)) out.push(d);
  return out;
}

// Відсоток програми: пройдені прогулянки з усіх запланованих
export function programPercent(program) {
  const total = walkingDays(program).length * 2;
  if (!total) return 0;
  const done = allWalks().filter((x) => /^\d{4}-/.test(x.date) && x.slot !== 'off' && x.walk.finished && x.date >= program.start).length;
  return Math.min(100, Math.round((100 * done) / total));
}

export function weeksToExam(program, today = isoDate(new Date())) {
  return Math.max(0, Math.round((dayOf(getExam(program)) - dayOf(today)) / (7 * 86400000)));
}
export const daysToExam = (program, today = isoDate(new Date())) =>
  Math.max(0, Math.round((dayOf(getExam(program)) - dayOf(today)) / 86400000));
