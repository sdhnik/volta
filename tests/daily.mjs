// Щоденний режим у застосунку: ті самі правила, що в tools/cards.py → walk_day
import assert from 'node:assert/strict';
import fs from 'node:fs';

const mem = new Map();
globalThis.localStorage = {
  getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k),
  key: (i) => [...mem.keys()][i], get length() { return mem.size; },
};
const { holiday, isRestDay, walkingDays, weekDates } = await import('../site/src/plan.js');
const program = JSON.parse(fs.readFileSync(new URL('../program.json', import.meta.url)));

assert.equal(holiday(program, '2026-12-25'), 'Різдво');
assert.equal(holiday(program, '2027-01-01'), null);
assert.deepEqual(['2026-12-26', '2026-12-28', '2027-01-01', '2027-01-02', '2027-05-03'].map((d) => isRestDay(program, d)), [true, false, false, false, false]);
assert.equal(weekDates(program, '2026-12-23').length, 5);
assert.deepEqual(weekDates(program, '2027-01-03'), ['2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03']);
console.log(JSON.stringify(walkingDays(program)));
