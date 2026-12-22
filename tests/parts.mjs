// Будує плейлист кожного уроку через site/src/timeline.js (як плеєр) і друкує JSON:
// для кожної частини — фрази (голос|темп|текст) і тривалість. Викликає tests/test_parts.py.
// Аргументи: шлях до каталогу озвучки (JSON) і шляхи уроків.
import { readFileSync } from 'node:fs';

globalThis.location = new URL('https://example.com/volta/');
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {}, key: () => null, length: 0 };
const origWarn = console.warn;
console.warn = (...a) => (String(a[0]).startsWith('немає озвучки') ? origWarn(...a) : undefined);

const { buildPlaylist } = await import('../site/src/timeline.js');
const [indexPath, ...lessons] = process.argv.slice(2);
const audioIndex = JSON.parse(readFileSync(indexPath, 'utf8'));
const out = {};
for (const path of lessons) {
  const lesson = JSON.parse(readFileSync(path, 'utf8'));
  const parts = await buildPlaylist(lesson, audioIndex, null);
  // частини instead грають, якщо сцени серіалу немає: їхні фрази теж мають бути озвучені
  const extra = new Map();
  for (const p of parts) if (p.instead) extra.set(p.id, await buildPlaylist({ parts: p.instead }, audioIndex, null));
  const clipsOf = (p) => p.segs.filter((s) => s.kind === 'clip' && s.voice).map((s) => `${s.voice}|${s.speed}|${s.text}`);
  out[path] = parts.map((p) => ({
    id: p.id,
    type: p.type,
    dur: p.dur,
    missing: p.missing + (extra.get(p.id) || []).reduce((n, x) => n + x.missing, 0),
    clips: [...clipsOf(p), ...(extra.get(p.id) || []).flatMap(clipsOf)],
  }));
}
console.log(JSON.stringify(out));
