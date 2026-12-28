// Офлайн-кеш аудіо. Файли лежать у Cache Storage, а плеєр грає їх через blob: URL,
// тож перемотування працює й без мережі (service worker аудіо не чіпає).

import { getGh } from './sync.js';

const AUDIO_CACHE = 'volta-audio-v1';

// Чуже аудіо (NeoHel, SpeakASAP, 50LANGUAGES) лежить у приватному репо volta-media.
// Телефон бере файл через GitHub API своїм токеном (Contents: Read на volta-media).
export const MEDIA_API = 'https://api.github.com/repos/sdhnik/volta-media/contents/';
export const mediaUrl = (src) => (src ? MEDIA_API + src.split('/').map(encodeURIComponent).join('/') : null);
const isMedia = (url) => url.startsWith(MEDIA_API);

async function fetchAudio(url) {
  if (!isMedia(url)) return fetch(url, { mode: 'cors' });
  const { token } = getGh();
  if (!token) throw new Error('немає токена для volta-media');
  const r = await fetch(url, { headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github.raw' } });
  if (!r.ok) return r;
  // GitHub віддає application/octet-stream: позначаємо як mp3, щоб плеєр не вагався
  return new Response(await r.blob().then((b) => new Blob([b], { type: 'audio/mpeg' })), { status: 200, headers: { 'Content-Type': 'audio/mpeg' } });
}

const abs = (url) => new URL(url, location.href).href;

export async function isCached(url) {
  const c = await caches.open(AUDIO_CACHE);
  return !!(await c.match(abs(url)));
}

// Завантажує все, чого ще немає. onProgress(done, total). Повертає кількість невдалих.
export async function prefetch(urls, onProgress) {
  const c = await caches.open(AUDIO_CACHE);
  const list = urls.filter(Boolean).map(abs);
  let done = 0;
  let failed = 0;
  const queue = [...list];
  const worker = async () => {
    while (queue.length) {
      const url = queue.shift();
      if (!(await c.match(url))) {
        try {
          const r = await fetchAudio(url);
          if (!r.ok) throw new Error(r.status);
          await c.put(url, r);
        } catch (e) {
          failed++;
          console.warn('не завантажено', url, e);
        }
      }
      onProgress?.(++done, list.length, failed);
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  return failed;
}

// Прибирає з кешу все, що не потрібне для поточних плейлистів.
export async function cleanup(keepUrls) {
  const keep = new Set(keepUrls.filter(Boolean).map(abs));
  const c = await caches.open(AUDIO_CACHE);
  for (const req of await c.keys()) if (!keep.has(req.url)) await c.delete(req);
}

export async function cacheStats() {
  const c = await caches.open(AUDIO_CACHE);
  const keys = await c.keys();
  const est = (await navigator.storage?.estimate?.()) || {};
  return { files: keys.length, usage: est.usage || 0 };
}

export async function clearAll() {
  for (const k of await caches.keys()) await caches.delete(k);
}

// URL для <audio>: з кешу як blob:, інакше напряму з мережі.
// blob: URL звільняє той, хто його взяв (плеєр), коли файл уже не грає.
export async function playableUrl(url) {
  if (!url) return null;
  if (url.startsWith('data:')) return url; // підказка вже в памʼяті
  try {
    const c = await caches.open(AUDIO_CACHE);
    const hit = await c.match(abs(url));
    if (hit) {
      return URL.createObjectURL(await hit.blob());
    }
    // файл з volta-media без токена не зіграє: тягнемо його сам і кладемо в кеш
    if (isMedia(abs(url))) {
      const r = await fetchAudio(abs(url));
      if (!r.ok) throw new Error(`volta-media ${r.status}`);
      await c.put(abs(url), r.clone());
      return URL.createObjectURL(await r.blob());
    }
  } catch (e) {
    console.warn(e);
    if (isMedia(abs(url))) return null;
  }
  return url;
}

export function persistStorage() {
  navigator.storage?.persist?.().catch(() => {});
}

// Тексти відповідей про користувача (about-me/index.json у volta-media): уроки знають лише id.
let aboutMe = null;
export async function loadAboutMe() {
  const { token } = getGh();
  if (!token || aboutMe) return aboutMe;
  try {
    const r = await fetch(mediaUrl('about-me/index.json'), { headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github.raw' } });
    if (r.ok) aboutMe = await r.json();
  } catch (e) {
    console.warn('about-me недоступний', e);
  }
  return aboutMe;
}
export const aboutMeText = (id, level) => (level === 'short' ? aboutMe?.[id]?.short?.text : null) || aboutMe?.[id]?.text || null;
