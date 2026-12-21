// Редакція 2: результати завдань у прогресі, приховані ключі, рядок «взаєморозуміння». Викликає tests/test_edition2.py.
globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
const { buildProgress } = await import('../site/src/sync.js');
const { examLines } = await import('../site/src/timeline.js');
const { parseSummary } = await import('../site/src/talk.js');

const lesson = {
  title: 'т',
  parts: [
    { id: 'p1', type: 'exam', task: 'tf', diagnostic: 1, items: [{ el: 'a', answer: 'Σωστό' }, { el: 'b', answer: 'Λάθος', why: 'w' }, { el: 'c', answer: 'Σωστό' }], recording: [{ voice: 'f', el: 'r', uk: 'р' }] },
    { id: 'p2', type: 'questions', items: [{ el: 'q1', uk: 'п1', open: true }, { el: 'q2', uk: 'п2', open: true }, { el: 'q3', uk: 'п3', answer: 'x' }] },
    { id: 'p3', type: 'words', items: [{ el: 'λ', uk: 'с' }] },
  ],
};
const walk = (checked) => ({
  started: '2026-12-30T17:00:00Z', finished: '2026-12-30T17:40:00Z', checked,
  parts: { p1: { status: 'done', heard: 200 }, p2: { status: 'partial', heard: 40, reached: 0 }, p3: { status: 'done', heard: 30 } },
  exam: { 'p1:1': true, 'p2:0': true },
  check: {},
});
const out = {
  checked: buildProgress('2026-12-30', 'pm', walk('2026-12-30T17:45:00Z'), lesson),
  unchecked: buildProgress('2026-12-30', 'pm', walk(null), lesson),
  linesDuring: examLines(lesson.parts[0], 0, false),
  linesBefore: examLines(lesson.parts[0], -1, false),
  linesDone: examLines(lesson.parts[0], -1, true),
  summary: parseSummary('ПІДСУМОК VOLTA\nдата: 2027-01-05\nоцінка: 3 з 5\nвзаєморозуміння: так, перепитав\nпомилки:\n- немає\nКІНЕЦЬ'),
};
console.log(JSON.stringify(out));
