import { useEffect, useState } from 'preact/hooks';
import { engine } from './engine.js';
import { fmtTime } from './data.js';
import { groupHeard, heardHere, loadHeard, loadScene } from './story.js';
import { buildPlaylist } from './timeline.js';
import { StoryStage } from './player.jsx';
import { fmtDay } from './plan.js';
import { Back, Chevron, Film, Pause, Play } from './icons.jsx';

// Прослухані епізоди: картка на «Сьогодні», лише коли вже є що слухати
export function StoryCard() {
  const n = groupHeard(heardHere()).length;
  if (!n) return null;
  return (
    <a class="row" href="#/story" style="padding:12px 16px 12px 12px;text-decoration:none">
      <span class="ic"><Film size={17} /></span>
      <span class="txt">
        <span class="t1" style="font-weight:700"><span lang="el">Η Σκιά</span> · прослухані епізоди</span>
        <span class="t2">Послухати ще раз, прогрес не зміниться</span>
      </span>
      <Chevron size={18} color="#B5B5B5" />
    </a>
  );
}

const isOpen = (g) => !!engine.session?.replay && engine.session.date === g.id;

// Повтор: ті самі сцени підряд, без запису в прогрес, картки й позначки «важко»
async function openEpisode(g) {
  engine.setupGain(); // у межах дотику користувача
  const parts = [];
  for (const [i, id] of g.scenes.entries()) {
    const scene = await loadScene(id);
    if (scene) parts.push({ id: `r${i + 1}`, type: 'story', title: g.scenes.length > 1 ? `Сцена ${i + 1}` : g.name, story: { id }, scene });
  }
  if (!parts.length) return false;
  const lesson = { title: g.name, parts };
  engine.pause();
  engine.load({ date: g.id, slot: 'replay', replay: true, lesson, parts: await buildPlaylist(lesson, {}, null), walk: null }, 0, true);
  return true;
}

export function StoryScreen() {
  const [list, setList] = useState(() => groupHeard(heardHere()));
  const [busy, setBusy] = useState(null);
  const [failed, setFailed] = useState(null);
  useEffect(() => { loadHeard().then(setList); }, []);
  const tap = async (g) => {
    if (isOpen(g) && !engine.done) return engine.toggle();
    setBusy(g.id);
    setFailed(null);
    if (!(await openEpisode(g).catch(() => false))) setFailed(g.id);
    setBusy(null);
  };
  const now = list.find(isOpen);
  return (
    <div class="screen" style="gap:16px">
      <header class="pl-head">
        <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
        <div class="pl-title"><b lang="el">Η Σκιά</b><span class="small">прослухані епізоди</span></div>
        <span style="width:48px" />
      </header>
      {now && engine.part && (
        <section class="np" aria-label="Зараз грає">
          <div class="np-top"><span class="chip">{now.name}{engine.session.parts.length > 1 ? ` · ${engine.part.title}` : ''}</span></div>
          <StoryStage part={engine.part} />
          {engine.error && <div class="err">{engine.error}</div>}
          <div class="times"><span>{fmtTime(engine.partPos)}</span><span>−{fmtTime(engine.part.dur - engine.partPos)}</span></div>
          <div class="ctrls">
            <button class="c-seek" aria-label="Назад 10 секунд" onClick={() => engine.seekBy(-10)}>−10</button>
            <button class="c-play" aria-label={engine.playing ? 'Пауза' : 'Грати'} onClick={() => engine.toggle()}>
              {engine.playing ? <Pause /> : <Play size={26} color="#FFFFFF" />}
            </button>
            <button class="c-seek" aria-label="Вперед 10 секунд" onClick={() => engine.seekBy(10)}>+10</button>
          </div>
        </section>
      )}
      {!list.length && <div class="notice"><b>Поки порожньо</b><span>Епізод з’явиться тут після того, як ти дослухаєш його на прогулянці.</span></div>}
      {list.map((g) => (
        <button class="row" key={g.id} onClick={() => tap(g)}>
          <span class={`ic${isOpen(g) ? ' y' : ''}`}>{isOpen(g) && engine.playing ? <Pause size={16} color="#111111" /> : <Play size={16} color={isOpen(g) ? '#111111' : '#FFFFFF'} />}</span>
          <span class="txt">
            <span class="t1">{g.name}</span>
            <span class="t2">{busy === g.id ? 'завантажую…' : failed === g.id ? 'Не вдалося: потрібен інтернет і токен' : fmtDay(g.date)}</span>
          </span>
        </button>
      ))}
    </div>
  );
}
