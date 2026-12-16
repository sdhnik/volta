// Копіює дані з кореня репо в dist/, щоб Pages віддавав застосунок і дані з одного місця,
// і складає lessons/index.json: які дні й прогулянки є (для запасного плейлиста й офлайну).
import { cpSync, existsSync, mkdirSync, readdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = resolve(import.meta.dirname, '..', '..');
const dist = resolve(import.meta.dirname, '..', 'dist');

const copy = (rel) => {
  const from = join(root, rel);
  if (existsSync(from)) cpSync(from, join(dist, rel), { recursive: true });
};
['lessons', 'state', 'sources', 'audio/cards', 'audio/ui', 'audio/index.json', 'program.json'].forEach(copy);

const days = {};
const lessonsDir = join(root, 'lessons');
if (existsSync(lessonsDir)) {
  for (const day of readdirSync(lessonsDir).sort()) {
    const slots = ['am', 'pm'].filter((s) => existsSync(join(lessonsDir, day, `${s}.json`)));
    if (slots.length) days[day] = slots;
  }
}
mkdirSync(join(dist, 'lessons'), { recursive: true });
writeFileSync(join(dist, 'lessons', 'index.json'), JSON.stringify({ built: new Date().toISOString(), days }));
console.log('дані скопійовано, днів з уроками:', Object.keys(days).length);
