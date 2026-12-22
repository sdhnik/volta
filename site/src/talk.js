// Розмова з Claude: текст для вставки в чат і розбір блоку «ПІДСУМОК VOLTA».
// Формат блоку — у sources/talk-rules.txt (правила, які отримує Claude).

// Правила + бриф дня одним повідомленням: інструкції проєкту в чат не доходять.
export function talkText(rules, talk) {
  return `${(rules || '').trim()}\n\n${(talk?.brief || '').trim()}\n`;
}

const SECTIONS = {
  'помилки': 'errors',
  'сумнівно': 'doubts',
  'нові слова': 'words',
  'добре': 'good',
  'наступного разу': 'next',
};
// «взаєморозуміння»: чи вдалося відновити розмову після несподіваної ситуації (так / частково / ні / не було)
const FIELDS = { 'дата': 'date', 'тема': 'topic', 'частини': 'parts', 'оцінка': 'score', 'взаєморозуміння': 'recovery' };

const unquote = (s) => s.trim().replace(/^[«"“]+|[»"”]+$/g, '').trim();
const none = (s) => /^(немає|нема|—|-)?\.?$/i.test(s.trim());

// "було: «…» | правильно: «…» | чому: …" → { was, right, why }
function pairs(line) {
  const out = {};
  for (const chunk of line.split('|')) {
    const m = chunk.match(/^\s*([^:]+?)\s*:\s*(.*)$/);
    if (m) out[m[1].trim().toLowerCase()] = unquote(m[2]);
  }
  return out;
}

// Повертає null, якщо блоку немає. Терпить «*», «•», порожні рядки й текст до чи після блоку.
export function parseSummary(raw) {
  const text = String(raw || '').replace(/\r/g, '');
  const start = text.search(/ПІДСУМОК\s+VOLTA/i);
  if (start < 0) return null;
  const lines = text.slice(start).split('\n').slice(1);
  const r = { errors: [], doubts: [], words: [], good: [], next: [] };
  let section = null;
  for (let line of lines) {
    line = line.replace(/[*_`]{2,}/g, '').trim();
    if (!line) continue;
    if (/^КІНЕЦЬ\b/i.test(line)) break;
    const bullet = line.match(/^[-*•–]\s*(.*)$/);
    if (bullet) {
      const body = bullet[1].trim();
      if (!section || none(body)) continue;
      if (section === 'errors') {
        const p = pairs(body);
        const right = p['правильно'];
        if (right) r.errors.push({ was: p['було'] || p['сказав'] || '', right, why: p['чому'] || '' });
      } else if (section === 'doubts') {
        const p = pairs(body);
        const maybe = p['можливо'];
        if (maybe) r.doubts.push({ heard: p['записалось'] || p['записалося'] || '', maybe });
      } else if (section === 'words') {
        const m = body.match(/^(.+?)\s+[—–-]\s+(.+)$/);
        r.words.push(m ? { el: m[1].trim(), uk: m[2].trim() } : { el: body, uk: '' });
      } else r[section].push(body);
      continue;
    }
    const m = line.match(/^([^:]+?)\s*:\s*(.*)$/);
    if (!m) continue;
    const key = m[1].trim().toLowerCase();
    if (key in SECTIONS) {
      section = SECTIONS[key];
      continue;
    }
    if (key in FIELDS) {
      section = null;
      r[FIELDS[key]] = m[2].trim();
    }
  }
  const num = (s) => {
    const m = String(s || '').match(/(\d+)\s*(?:з|\/|із)\s*(\d+)/);
    return m ? [Number(m[1]), Number(m[2])] : null;
  };
  r.scoreN = num(r.score);
  r.partsN = num(r.parts);
  return r;
}

// ---- розмова на сторінці «Volta: розмова» (talk-page/) ----
export const PAGE_URL = 'https://claude.ai/artifact/3GWNghBB5tqs5JhsSfqGck';
// На Android посилання claude.ai перехоплює застосунок Claude, а мікрофон сторінки працює лише в Chrome
export function pageLink(date, android) {
  const url = `${PAGE_URL}#talk-${String(date).replace(/_/g, '')}`;
  return android ? `${url.replace('https://', 'intent://')}#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${encodeURIComponent(url)};end` : url;
}

const text = (x, n = 300) => (typeof x === 'string' ? x.slice(0, n) : '');
const rows = (x, keys) => (Array.isArray(x) ? x.slice(0, 12).filter((r) => r && typeof r === 'object').map((r) => Object.fromEntries(keys.map((k) => [k, text(r[k])]))) : []);
const texts = (x) => (Array.isArray(x) ? x.slice(0, 12).map((s) => text(s)).filter(Boolean) : []);
const count = (x) => (Number.isFinite(x) && x >= 0 ? Math.min(Math.round(x), 9999) : 0);

// Підсумок із посилання «Зберегти у Volta». Беремо лише відомі поля; null, якщо це не він.
export function readImport(code) {
  try {
    const bin = atob(String(code).replace(/-/g, '+').replace(/_/g, '/'));
    const v = JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0))));
    if (v.v !== 1 || !/^(\d{4}-\d\d-\d\d|_sample)$/.test(v.date) || !['mikhalis', 'character', 'exam'].includes(v.kind)) return null;
    const ids = (x) => texts(x).filter((g) => /^g\d$/.test(g));
    return {
      date: v.date,
      summary: {
        kind: v.kind,
        errors: rows(v.errors, ['was', 'right', 'uk', 'why']).filter((e) => e.right),
        doubts: rows(v.doubts, ['heard', 'maybe']).filter((d) => d.maybe),
        words: rows(v.words, ['el', 'uk']).filter((w) => w.el),
        hard_words: rows(v.hard_words, ['el', 'uk']).filter((w) => w.el),
        constructions: texts(v.constructions),
        keys: texts(v.keys).filter((k) => /^[\w-]+$/.test(k)),
        good: texts(v.good),
        next: texts(v.next),
        got: ids(v.got),
        missed: ids(v.missed),
        unclear: count(v.unclear),
        help: Object.fromEntries(['hint', 'repeat', 'slow', 'simpler', 'word', 'text'].filter((k) => count(v.help?.[k])).map((k) => [k, count(v.help[k])])),
        seconds: count(v.seconds),
        turns: count(v.turns),
        scoreN: v.score >= 1 && v.score <= 5 ? [Math.round(v.score), 5] : null,
        partsN: null,
      },
    };
  } catch {
    return null;
  }
}
