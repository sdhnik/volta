import { useEffect, useState } from 'preact/hooks';
import { engine } from './engine.js';
import { fmtTime } from './data.js';
import { asked, cueText, loadEpisodes, loadScene, storyPos } from './story.js';
import { buildPlaylist } from './timeline.js';
import { Back, Check, Chevron, Down, Film, Pause, Play } from './icons.jsx';

function useEpisodes(date) {
  const [list, setList] = useState(null);
  useEffect(() => { loadEpisodes(date).then(setList, () => setList([])); }, [date]);
  return list;
}

// Картка на «Сьогодні»: з'являється, коли вийшла хоч одна серія
export function StoryCard({ date }) {
  const list = useEpisodes(date);
  if (!list?.length) return null;
  return (
    <a class="row" href="#/story" style="padding:12px 16px 12px 12px;text-decoration:none">
      <span class="ic"><Film size={17} /></span>
      <span class="txt">
        <span class="t1" style="font-weight:700"><span lang="el">Η Σκιά</span> · аудіоісторія</span>
        <span class="t2">За бажанням, на прогрес не впливає</span>
      </span>
      <Chevron size={18} color="#B5B5B5" />
    </a>
  );
}

// Тексту історії не показуємо, лише запитання, яке звучить, і зразок після паузи
function StoryStage({ part }) {
  const t = engine.audio.currentTime || 0;
  const cue = engine.seg?.role === 'story' ? (part.scene?.cues || []).find((c) => t >= c.start && t < c.end) : null;
  if (!cue) {
    return (
      <div class="stage">
        <span class="lbl">Аудіоісторія</span>
        <span class="el say" lang="el" style="color:#FFFFFF">Η Σκιά</span>
        <span class="lbl">{part.title}</span>
      </div>
    );
  }
  const waiting = cue.answer_start !== undefined && t >= cue.answer_start && t < cue.answer_end;
  const shown = cue.answer_end !== undefined && t >= cue.answer_end;
  const { ask, reply } = cueText(cue);
  return (
    <div class="stage">
      <span class="lbl">{waiting ? 'Відповідай уголос' : shown ? 'Повтори вголос' : 'Слухай запитання'}</span>
      <span class="el say" style="color:#FFFFFF">{ask}</span>
      {asked(cue) && <Down size={20} color="#6A6A6A" />}
      {asked(cue) && <span class={`el${shown ? '' : ' hidden'}`} style="font-size:20px">{shown ? reply : '…'}</span>}
    </div>
  );
}

const isOpen = (e) => !!engine.session?.replay && engine.session.date === e.id;

async function openEpisode(e) {
  engine.setupGain(); // у межах дотику користувача
  const scene = await loadScene(e.id);
  if (!scene) return false;
  const lesson = { title: e.name, parts: [{ id: 's1', type: 'story', title: e.title || e.name, scene }] };
  engine.pause();
  const session = { date: e.id, slot: 'replay', replay: true, lesson, parts: await buildPlaylist(lesson, {}, null), walk: null };
  engine.load(session, 0, false);
  engine.startAt(0, 0, storyPos()[e.id]?.t || 0, true); // звідти, де спинився
  return true;
}

export function StoryScreen({ date }) {
  const list = useEpisodes(date);
  const [busy, setBusy] = useState(null);
  const [failed, setFailed] = useState(null);
  const pos = storyPos();
  const tap = async (e) => {
    if (isOpen(e) && !engine.done && !engine.error) return engine.toggle();
    setBusy(e.id);
    setFailed(null);
    if (!(await openEpisode(e).catch(() => false))) setFailed(e.id);
    setBusy(null);
  };
  const note = (e) => {
    if (busy === e.id) return 'завантажую…';
    if (failed === e.id) return 'Не вдалося: потрібен інтернет і токен';
    if (pos[e.id]?.t) return `далі з ${fmtTime(pos[e.id].t)}`;
    return pos[e.id]?.done ? 'прослухано' : e.title;
  };
  const now = list?.find(isOpen);
  return (
    <div class="screen" style="gap:16px">
      <header class="pl-head">
        <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
        <div class="pl-title"><b lang="el">Η Σκιά</b><span class="small">аудіоісторія за бажанням</span></div>
        <span style="width:48px" />
      </header>
      {now && engine.part && (
        <section class="np" aria-label="Зараз грає">
          <div class="np-top"><span class="chip">{now.name}</span></div>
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
      <div class="notice"><b>Просто історія</b><span>Слухай, коли захочеш. Вона побудована на твоїх уроках грецької, але в прогрес, картки й статистику не рахується.</span></div>
      {list && !list.length && <span class="small" style="padding:0 4px">Серій ще немає. Перша з’явиться тут, щойно буде готова.</span>}
      {(list || []).map((e) => (
        <button class="row" key={e.id} onClick={() => tap(e)}>
          <span class={`ic${isOpen(e) ? ' y' : ''}`}>{isOpen(e) && engine.playing ? <Pause size={16} color="#111111" /> : pos[e.id]?.done && !isOpen(e) ? <Check size={16} /> : <Play size={16} color={isOpen(e) ? '#111111' : '#FFFFFF'} />}</span>
          <span class="txt">
            <span class="t1">{e.name}</span>
            {note(e) && <span class="t2">{note(e)}</span>}
          </span>
        </button>
      ))}
    </div>
  );
}
