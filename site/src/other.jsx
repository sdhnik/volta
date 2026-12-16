import { useEffect, useState } from 'preact/hooks';
import { cacheStats, clearAll } from './offline.js';
import { Nav } from './today.jsx';
import { Back } from './icons.jsx';

const BUILD = typeof __BUILD__ !== 'undefined' ? __BUILD__ : 'dev';

export function Settings({ day, reload }) {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    cacheStats().then(setStats);
  }, []);
  const mb = (b) => `${(b / 1024 / 1024).toFixed(1)} МБ`;
  return (
    <>
      <div class="screen">
        <header class="head">
          <a href="#/" class="circle" aria-label="Назад"><Back size={20} /></a>
          <h1 style="font-size:28px;flex:1">Налаштування</h1>
        </header>
        <div class="box">
          <div class="kv"><span>Аудіо на телефоні</span><span>{stats ? `${stats.files} файлів` : '…'}</span></div>
          <div class="kv"><span>Зайнято місця</span><span>{stats ? mb(stats.usage) : '…'}</span></div>
          <div class="kv"><span>Плейлисти зібрано</span><span>{day.built ? new Date(day.built).toLocaleString('uk-UA', { dateStyle: 'short', timeStyle: 'short' }) : '—'}</span></div>
          <div class="kv"><span>Версія</span><span>{BUILD}</span></div>
        </div>
        <button class="btn" onClick={() => { reload(); location.hash = '#/'; }}>Оновити плейлисти</button>
        <button class="btn ghost" onClick={async () => { await clearAll(); location.reload(); }}>Очистити кеш і завантажити заново</button>
        <span class="small">Токен GitHub, дата екзамену й час виходу зʼявляться тут на етапі 4.</span>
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
