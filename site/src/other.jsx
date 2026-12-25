import { useEffect, useState } from 'preact/hooks';
import { cacheStats, clearAll } from './offline.js';
import { Nav } from './today.jsx';
import { Back, Book, Check, Clock, Flag, Lock, Walk } from './icons.jsx';
import { getExam, getTimes, setExam, setTimes } from './store.js';
import { forgetToken, getGh, onSync, pending, syncNow, syncState, tokenDaysLeft, verifyToken } from './sync.js';

const BUILD = typeof __BUILD__ !== 'undefined' ? __BUILD__ : 'dev';

const fmtWhen = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  const today = new Date().toDateString() === d.toDateString();
  const t = d.toLocaleTimeString('uk-UA', { hour: 'numeric', minute: '2-digit' });
  return today ? `сьогодні ${t}` : `${d.toLocaleDateString('uk-UA', { day: 'numeric', month: 'numeric' })} ${t}`;
};
const pad = (t) => t.padStart(5, '0');
const unpad = (t) => t.replace(/^0(\d:)/, '$1');

function TokenForm({ onDone }) {
  const [token, setToken] = useState('');
  const [expires, setExpires] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const submit = async () => {
    setBusy(true);
    setErr(null);
    try {
      await verifyToken(token, expires);
      syncNow();
      onDone?.();
    } catch (e) {
      setErr(e instanceof TypeError ? 'Немає звʼязку з GitHub' : e.message);
    }
    setBusy(false);
  };
  return (
    <div class="box" style="gap:12px">
      <ol class="steps">
        <li>Відкрий <a href="https://github.com/settings/personal-access-tokens/new" target="_blank" rel="noopener">новий fine-grained токен</a> на GitHub.</li>
        <li>Expiration: до року. Repository access: <b>Only select repositories → sdhnik/volta, sdhnik/volta-media і sdhnik/lexeis-data</b> (з volta-media грають треки, у приватний lexeis-data йдуть самооцінки).</li>
        <li>Permissions → Repository → <b>Contents: Read and write</b>. Більше нічого.</li>
        <li>Generate token, скопіюй і встав сюди.</li>
      </ol>
      <input class="field" type="password" autocomplete="off" placeholder="github_pat_…" value={token} onInput={(e) => setToken(e.currentTarget.value)} aria-label="Токен GitHub" />
      <label class="li" style="padding:0;min-height:44px;border:0">
        <span class="lbl2" style="font-size:12px;color:#B5B5B5">Діє до (дата з GitHub, для нагадування)</span>
        <input class="val" type="date" value={expires} onInput={(e) => setExpires(e.currentTarget.value)} />
      </label>
      {err && <span class="msg-err" role="alert">{err}</span>}
      <button class="btn" disabled={busy || !token.trim()} onClick={submit}>{busy ? 'Перевіряю…' : 'Перевірити й зберегти'}</button>
      <span class="small">Токен лишається лише на цьому телефоні, у репо він не потрапляє.</span>
    </div>
  );
}

function SyncSection() {
  const [, set] = useState(0);
  useEffect(() => onSync(() => set((n) => n + 1)), []);
  const [edit, setEdit] = useState(false);
  const gh = getGh();
  const st = syncState();
  const n = pending().length;
  const days = tokenDaysLeft();
  if (!gh.token || edit) return (
    <section class="sec"><h2>Синхронізація</h2><TokenForm onDone={() => setEdit(false)} />
      {edit && <button class="btn ghost" onClick={() => setEdit(false)}>Скасувати</button>}
    </section>
  );
  const tokenVal = st.error?.kind === 'token' ? 'не працює' : gh.expires ? `дійсний до ${new Date(`${gh.expires}T12:00`).toLocaleDateString('uk-UA')}` : 'дійсний';
  return (
    <section class="sec">
      <h2>Синхронізація</h2>
      <div class="list">
        <div class="li"><span class="ic2" style="width:32px;height:32px"><Lock size={16} /></span><span class="lbl2">Токен GitHub</span>
          <span style="display:flex;align-items:center;gap:6px;font-size:12px;font-weight:700">{st.error?.kind !== 'token' && <Check size={14} />}{tokenVal}{days !== null && days <= 7 ? ` · ${Math.max(0, days)} дн.` : ''}</span></div>
        <div class="li"><span class="ic2" style="width:32px;height:32px"><Book size={16} /></span><span class="lbl2">Репозиторій</span><span class="val">volta · lexeis-data</span></div>
        <div class="li"><span class="ic2" style="width:32px;height:32px"><Check size={16} /></span><span class="lbl2">Остання синхронізація</span><span class="val">{fmtWhen(st.at)}</span></div>
        <div class="li"><span class="ic2" style="width:32px;height:32px"><Clock size={16} /></span><span class="lbl2">Чекає відправки</span><span class="val">{n ? `${n} прогул.` : 'нічого'}</span></div>
      </div>
      {st.error && n > 0 && <span class="msg-err">{st.error.msg}</span>}
      <button class="btn" onClick={() => syncNow()} disabled={!n}>Відправити зараз</button>
      <div style="display:flex;gap:8px">
        <button class="btn ghost" style="flex:1" onClick={() => setEdit(true)}>Замінити токен</button>
        <button class="btn ghost" style="flex:1" onClick={() => forgetToken()}>Видалити токен</button>
      </div>
    </section>
  );
}

export function Settings({ day, reload }) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    cacheStats().then(setStats);
  }, []);
  const mb = (b) => `${(b / 1024 / 1024).toFixed(1)} МБ`;
  const times = getTimes();
  const timeRow = (slot, label, last) => (
    <label class="li" style={last ? 'border-bottom:0' : ''}>
      <span class="ic2" style="width:32px;height:32px"><Walk size={16} /></span>
      <span class="lbl2">{label}</span>
      <input class="val" type="time" value={pad(times[slot])} onChange={(e) => e.currentTarget.value && setTimes({ [slot]: unpad(e.currentTarget.value) })} />
    </label>
  );
  return (
    <>
      <div class="screen">
        <header class="pl-head">
          <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
          <div class="pl-title"><b>Налаштування</b><span class="small">Volta</span></div>
          <span style="width:48px" />
        </header>
        <section class="sec">
          <h2>Прогулянки</h2>
          <div class="list">
            {timeRow('am', 'Вихід з дому')}
            {timeRow('pm', 'Вихід з офісу', true)}
          </div>
        </section>
        <section class="sec">
          <h2>Екзамен</h2>
          <div class="list">
            <label class="li" style="border-bottom:0">
              <span class="ic2" style="width:32px;height:32px"><Flag size={16} /></span>
              <span class="lbl2">Дата екзамену А2</span>
              <input class="val" type="date" value={getExam(day.program)} onChange={(e) => setExam(e.currentTarget.value && e.currentTarget.value !== day.program?.exam ? e.currentTarget.value : null)} />
            </label>
          </div>
          <span class="small" style="margin:0 4px">Від дати рахуються тижні до екзамену й відсоток програми. За замовчуванням 11 травня 2027, реєстрація з 1 лютого по 14 березня.</span>
        </section>
        <SyncSection />
        <section class="sec">
          <h2>Пристрій</h2>
          <div class="box">
            <div class="kv"><span>Аудіо на телефоні</span><span>{stats ? `${stats.files} файлів` : '…'}</span></div>
            <div class="kv"><span>Зайнято місця</span><span>{stats ? mb(stats.usage) : '…'}</span></div>
            <div class="kv"><span>Плейлисти зібрано</span><span>{day.built ? new Date(day.built).toLocaleString('uk-UA', { dateStyle: 'short', timeStyle: 'short' }) : '—'}</span></div>
            <div class="kv"><span>Версія</span><span>{BUILD}</span></div>
          </div>
          <button class="btn" onClick={() => { reload(); location.hash = '#/'; }}>Оновити плейлисти</button>
          <button class="btn ghost" onClick={async () => { await clearAll(); location.reload(); }}>Очистити кеш і завантажити заново</button>
        </section>
      </div>
      <Nav tab="" />
    </>
  );
}

export function Soon({ tab, title, stage }) {
  return (
    <>
      <div class="screen">
        <header class="head"><h1>{title}</h1></header>
        <div class="center">Цей екран зʼявиться на етапі {stage}.</div>
      </div>
      <Nav tab={tab} />
    </>
  );
}
