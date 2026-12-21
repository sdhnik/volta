// «За столом»: ланцюжок звуків, результат, файл прогресу. Викликає tests/test_desk.py.
import { readFileSync } from 'node:fs';
globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
const { buildDesk, deskJobs, deskResult, phaseLeft } = await import('../site/src/desk.js');
const { cardId } = await import('../site/src/data.js');
const { buildProgress } = await import('../site/src/sync.js');

const desk = JSON.parse(readFileSync(new URL('../lessons/_sample/desk.json', import.meta.url), 'utf-8'));
const index = {};
for (const [v, s, t] of deskJobs(desk)) index[await cardId(v, s, t)] = { file: 'x.mp3', duration: 2 };
const built = await buildDesk(desk, index);
const phases = [...new Set(built.segs.map((s) => s.phase))];
const lookDur = built.segs.filter((s) => s.phase === 'look').reduce((t, s) => t + s.dur, 0);
const answers = { 0: 'Δ', 1: 'Ε', 2: 'ΣΤ', 3: 'Α' };
const result = deskResult(desk, answers);
const walk = { started: 'a', ended: 'b', checked: 'c', kind: 'pictures', title: desk.title, answers, result: { right: result.right, total: result.total, wrong: result.wrong } };
console.log(JSON.stringify({
  jobs: deskJobs(desk),
  missing: built.missing,
  missingEmpty: (await buildDesk(desk, {})).missing,
  phases,
  lookDur,
  firstLeft: phaseLeft(built.segs, 0, 0),
  dlgs: [...new Set(built.segs.filter((s) => s.phase === 'pass2').map((s) => s.dlg))],
  result,
  progress: buildProgress('_sample', 'desk', walk, null),
}));
