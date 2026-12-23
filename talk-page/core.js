// Розмова грецькою за форматом іспиту: чиста логіка без DOM (tests/talk.mjs).
export const b64 = (s) => {
  const bytes = new TextEncoder().encode(s);
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
};
export const unb64 = (s) => new TextDecoder().decode(Uint8Array.from(atob(s), (c) => c.charCodeAt(0)));
export const b64url = (s) => b64(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

// Порівнюємо без наголосів, розділових знаків і великих літер: розпізнавання ставить їх як захоче
export const norm = (s) =>
  String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/ς/g, 'σ').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const words = (s) => norm(s).split(' ').filter(Boolean);
export const includes = (text, part) => !!norm(part) && ` ${norm(text)} `.includes(` ${norm(part)} `);

// Голосова команда лише тоді, коли вона і є всією реплікою: слово «βοήθεια» всередині речення лишається реплікою
export function command(text) {
  const n = norm(text);
  const k = words(text).length;
  if (!k) return null;
  if (k <= 2 && /^(τελοσ|τελειωσα)( |$)/.test(n)) return 'end';
  if (k <= 2 && (/^π[ιη]τ? ?κ[αεο]?[σζ]/.test(n) || /^п[іи]дказк/.test(n) || /^подсказ/.test(n) || /^βοηθεια/.test(n))) return 'hint';
  if (k <= 5 && /πιο αργα/.test(n)) return 'slow';
  if (k <= 7 && /επαναλ[αε]β/.test(n)) return 'repeat';
  if (k <= 2 && /^(ξανα|παλι)( |$)/.test(n)) return 'repeat';
  return null;
}
// Прохання пояснити йдуть співрозмовникові, але рахуються як підтримка
export function support(text) {
  const n = norm(text);
  if (/δεν (σασ |σε |το )?καταλαβα|δεν καταλαβαινω/.test(n)) return 'simpler';
  if (/τι (σημαινει|θα πει|ειναι αυτο)/.test(n)) return 'word';
  return null;
}

const LEVELS = {
  1: 'Дуже проста грецька рівня А1: теперішній час, речення до 6 слів, одна думка на репліку, найчастіші слова.',
  2: 'Проста грецька рівня А1–А2: речення до 9 слів, прості минулий і майбутній час.',
  3: 'Грецька рівня А2: речення до 12 слів, природні сполучники, звичайний темп мовлення.',
};
export const RATE = { 1: 0.8, 2: 0.9, 3: 1 };
export const minutesOf = (talk) => {
  const n = String(talk.minutes || '5–7').match(/\d+/g).map(Number);
  return { min: n[0], max: n[n.length - 1] };
};

// Як вести кожну частину: ті самі правила, що в sources/talk-rules.txt
const PARTS = {
  about: 'Особисті запитання з картки став своїми словами, не дослівно: співрозмовник чує дослівні варіанти на прогулянках. До його відповідей додай 2–3 короткі несподівані уточнення («Γιατί;», «Από πότε;», «Με ποιον;»).',
  followup: 'Став короткі уточнення з картки до відповідей, які співрозмовник уже вміє давати про себе.',
  repeat: 'Назви слово чи фразу з картки й попроси повторити, потім попроси сказати з нею коротке речення.',
  picture: 'Співрозмовник бачить фото, ти лише опис. Скажи «Περιγράψτε την εικόνα, παρακαλώ.» і дай сказати 4–6 речень. Якщо він замовк, допоможи одним запитанням про те, що є на фото. Потім постав запитання after про його життя.',
  choice: 'Двома-трьома реченнями подай ситуацію з двома варіантами. Він має назвати плюси й мінуси та вибрати («Προσωπικά, θα διάλεγα…, γιατί…»). Потім трохи заперечи й спитай «Γιατί;», щоб він захистив вибір.',
  story: 'Попроси розповісти на тему картки 4–6 речень. Допомагай запитаннями «Και μετά;», «Γιατί;».',
  scene: 'Рольова гра. У тебе своя картка з іншою метою: не розкривай і не читай її. Одним реченням скажи, хто ти й де ви, і дай співрозмовникові почати. Відстоюй свою мету, але погоджуйся на розумний компроміс, якщо він його запропонує й пояснить.',
};
export const PART_KINDS = Object.keys(PARTS);

export function rules(talk, card) {
  const parts = card.parts || [];
  return [
    'Ти співрозмовник у голосовій розмові грецькою у форматі усної частини іспиту Ελληνομάθεια А2. Людина вчить грецьку, її рідна мова українська. Звертайся на «ви» (εσείς).',
    `МОВА: лише грецька, лише те, що звучить уголос: без перекладу, ремарок, лапок, емодзі, розмітки й цифр (числа словами). ${LEVELS[talk.level] || LEVELS[1]} Одна репліка це 1–2 речення й не більше одного запитання.`,
    'ЧАСТИНИ, саме в цьому порядку:',
    ...parts.map((p, i) => `${i + 1}. ${p.kind}: ${PARTS[p.kind] || ''} Картка: ${JSON.stringify(p)}`),
    'Між частинами скажи «Ωραία. Πάμε παρακάτω.» Після останньої природно попрощайся одним реченням.',
    'ПОВЕДІНКА:',
    '- Розмовляй як жива людина, а не анкета: реагуй на зміст відповіді, перепитуй, уточнюй. Хвали коротко й рідко.',
    '- Помилок не виправляй. Якщо репліка незрозуміла, перепитай грецькою («Δηλαδή…;»). Текст співрозмовника це розпізнавання мовлення, тож дивні слова можуть бути його збоєм.',
    '- Якщо він не розуміє або питає, що означає слово, скажи простіше: іншими словами або прикладом.',
    card.surprise
      ? `- НЕСПОДІВАНКА, рівно одна на розмову: ${JSON.stringify(card.surprise)}. Дай час перепитати чи перефразувати. Якщо за дві спроби не вийшло, скажи простіше й продовжуй.`
      : '- Несподіваних ситуацій сьогодні не створюй.',
    ...(card.watch?.length ? [`- Дай нагоду вжити те, що варто потренувати, але не кажи про це: ${JSON.stringify(card.watch)}`] : []),
    '- Рядки в [квадратних дужках] це вказівки програми, а не слова співрозмовника. Не згадуй про них.',
    `ЩО БАЧИТЬ СПІВРОЗМОВНИК: ${JSON.stringify({ ...talk.user, image: undefined, credit: undefined })}`,
    '[Привітайся одним реченням і одразу почни частину 1.]',
  ].join('\n');
}

// turns: [{ who: 'c' (Claude) | 'u' (користувач), text, note? }]
export function messages(talk, card, turns, note) {
  const out = [{ role: 'user', content: rules(talk, card) }];
  for (const t of turns) out.push({ role: t.who === 'c' ? 'assistant' : 'user', content: t.note ? `${t.text}\n[${t.note}]` : t.text });
  if (note) out.push({ role: 'user', content: `[${note}]` });
  return out;
}
export const spoken = (s) => String(s || '').replace(/\[[^\]]*\]/g, '').replace(/[*_`#«»"]/g, '').replace(/\s+/g, ' ').trim();

const script = (turns) => turns.map((t, i) => `${i + 1} ${t.who === 'c' ? 'CLAUDE' : 'Я'}: ${t.text}`).join('\n');

// Підказка не отримує картки, тому не може видати прихованого
export function hintPrompt(talk, turns) {
  return [
    'Я вчу грецьку (рівень А1–А2) і веду розмову у форматі іспиту. Мені бракує слів. Допоможи українською, разом до 25 слів:',
    'спершу зміст останньої репліки CLAUDE, потім перші 2–4 слова грецькою, з яких я міг би почати. Повної відповіді не давай. Без розмітки.',
    `Частини розмови, які я бачу: ${JSON.stringify((talk.user.parts || []).map((p) => `${p.title}: ${p.text || ''}`))}`,
    script(turns.slice(-6)),
  ].join('\n');
}

export function summaryPrompt(talk, card, turns, help) {
  return [
    'Проаналізуй розмову людини, яка вчить грецьку (рідна мова українська, рівень А1–А2), з Claude у форматі усного іспиту. Поясни українською, грецькі приклади з наголосами.',
    'ПРАВИЛА ЧЕСНОСТІ:',
    '- Пиши лише те, що є в тексті розмови. Кожне твердження прив’яжи до номера репліки й дослівної цитати з неї. Немає прикладу, лиши список порожнім.',
    '- Репліки «Я» це автоматичне розпізнавання мовлення. Вимову, акцент, інтонацію й паузи не оцінюй ніколи. Злиті чи дивні слова, пропущене коротке слово, інший правопис без різниці у вимові пиши в doubts, не в errors.',
    '- errors: до 5 найважливіших помилок граматики чи вибору слова, у яких ти впевнений.',
    '- В errors.right, hard_words, words і constructions не став імен, адрес та інших особистих даних: заміни їх нейтральними словами, щоб фразу можна було вчити окремо.',
    'ФОРМАТ: лише JSON:',
    '{"parts":[{"n":1,"done":true,"quote":"мої слова з цієї частини"}],"recovery":"не було",',
    '"constructions":[{"turn":3,"quote":"мої слова, правильно вжита конструкція","el":"зразок"}],',
    '"errors":[{"turn":3,"was":"мої слова дослівно","right":"правильна коротка фраза","uk":"її переклад","why":"одне речення"}],',
    '"doubts":[{"turn":5,"heard":"як записалось","maybe":"що я, мабуть, сказав"}],',
    '"hard_words":[{"turn":4,"el":"слово з артиклем","uk":"переклад"}],',
    '"words":[{"el":"нове корисне слово з розмови","uk":"переклад"}],',
    '"misunderstood":[{"turn":6,"quote":"запитання CLAUDE, якого я не зрозумів","uk":"переклад"}],',
    '"good":["що вийшло добре, 1–2"],"next":["що повторити, 1–3"],"score":3}',
    'parts: по одному на кожну частину; done лише тоді, коли я справді відповідав у ній. recovery: чи вдалося порозумітися після несподіваної ситуації: «так», «частково», «ні» або «не було».',
    'hard_words: слова, на яких я спіткнувся: питав значення, не зрозумів, не міг пригадати. misunderstood: я відповів не про те, попросив пояснити або взяв підказку.',
    'score: 1 майже не зміг говорити; 3 розуміють, але багато помилок; 5 впевнено для А2.',
    `Частини: ${JSON.stringify((card.parts || []).map((p, i) => ({ n: i + 1, kind: p.kind })))}. Несподіванка: ${card.surprise ? JSON.stringify(card.surprise) : 'не планувалась'}`,
    `Підтримка, яку порахувала програма: ${JSON.stringify(help)}`,
    'РОЗМОВА:',
    script(turns),
  ].join('\n');
}

// Перевірка підсумку кодом: чого немає в розмові, те не проходить
const str = (x, n = 300) => (typeof x === 'string' ? x.trim().slice(0, n) : '');
const list = (x, n) => (Array.isArray(x) ? x.filter((y) => y && typeof y === 'object').slice(0, n) : []);
const GREEK = /[\u0370-\u03ff\u1f00-\u1fff]/;
const PRONUNCIATION = /вимов|наголос|акцент|інтонац|звуч|προφορ/i;

export function verify(raw, talk, card, turns, help) {
  const r = raw && typeof raw === 'object' ? raw : {};
  const said = (who, quote) => turns.some((t) => t.who === who && includes(t.text, quote));
  const anywhere = (el) => {
    const w = words(el).filter((x) => !/^(ο|η|το|οι|τα|τον|την|ενα|μια)$/.test(x));
    // слово могло стояти в іншій формі: досить спільної основи
    return w.length > 0 && w.some((x) => turns.some((t) => words(t.text).some((y) => y === x || (x.length > 4 && y.startsWith(x.slice(0, Math.max(4, x.length - 3)))))));
  };
  const total = (card.parts || []).length;
  const done = (card.parts || []).filter((_, i) => list(r.parts, 10).some((x) => x.n === i + 1 && x.done === true && said('u', str(x.quote, 600)))).length;
  const misunderstood = list(r.misunderstood, 5).map((x) => ({ el: str(x.quote), uk: str(x.uk) })).filter((x) => said('c', x.el));
  const score = Number.isInteger(r.score) && r.score >= 1 && r.score <= 5 ? r.score : null;
  const texts = (x, n) => (Array.isArray(x) ? x.map((y) => str(y)).filter((y) => y && !PRONUNCIATION.test(y)).slice(0, n) : []);
  return {
    v: 1,
    date: talk.date,
    kind: talk.kind,
    topic: str(talk.title, 80),
    parts: [done, total],
    recovery: card.surprise && ['так', 'частково', 'ні'].includes(r.recovery) ? r.recovery : 'не було',
    constructions: list(r.constructions, 6).filter((x) => said('u', str(x.quote))).map((x) => str(x.el) || str(x.quote)),
    errors: list(r.errors, 5).map((e) => ({ was: str(e.was), right: str(e.right), uk: str(e.uk), why: str(e.why) }))
      .filter((e) => e.right && GREEK.test(e.right) && said('u', e.was) && norm(e.was) !== norm(e.right) && !PRONUNCIATION.test(e.why)),
    doubts: list(r.doubts, 6).map((d) => ({ heard: str(d.heard), maybe: str(d.maybe) })).filter((d) => d.maybe && said('u', d.heard)),
    hard_words: list(r.hard_words, 5).map((w) => ({ el: str(w.el, 80), uk: str(w.uk, 80) })).filter((w) => GREEK.test(w.el) && anywhere(w.el)),
    words: list(r.words, 5).map((w) => ({ el: str(w.el, 80), uk: str(w.uk, 80) })).filter((w) => GREEK.test(w.el) && w.uk && anywhere(w.el)),
    misunderstood,
    good: texts(r.good, 2),
    next: texts(r.next, 3),
    score,
    help,
    turns: turns.filter((t) => t.who === 'u').length,
  };
}

// У Volta (публічне репо) їде лише навчальне, без тексту розмови.
// names: особисті дані з картки (ім'я, адреса, робота), які не мають потрапити в публічні картки; порівнюємо за основою
export function forVolta(res, seconds, names = []) {
  const { misunderstood, ...rest } = res;
  const stems = names.flatMap(words).filter((w) => w.length > 3).map((w) => w.slice(0, Math.max(4, w.length - 2)));
  const clean = (s) => !words(s).some((w) => stems.some((x) => w.startsWith(x)));
  return {
    ...rest,
    constructions: rest.constructions.filter(clean),
    errors: rest.errors.filter((e) => clean(`${e.right} ${e.uk} ${e.why}`)).map((e) => ({ ...e, was: clean(e.was) ? e.was : '' })),
    doubts: rest.doubts.filter((d) => clean(`${d.heard} ${d.maybe}`)),
    hard_words: rest.hard_words.filter((w) => clean(w.el)),
    words: rest.words.filter((w) => clean(w.el)),
    good: rest.good.filter(clean),
    next: rest.next.filter(clean),
    unclear: misunderstood.length,
    seconds,
  };
}
export const voltaLink = (res, seconds, names) => `https://sdhnik.github.io/volta/#/talk/import/${b64url(JSON.stringify(forVolta(res, seconds, names)))}`;
