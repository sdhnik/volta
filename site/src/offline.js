// Офлайн-кеш аудіо. Файли лежать у Cache Storage, а плеєр грає їх через blob: URL,
// тож перемотування працює й без мережі (service worker аудіо не чіпає).

const AUDIO_CACHE = 'volta-audio-v1';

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
          const r = await fetch(url, { mode: 'cors' });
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
  try {
    const c = await caches.open(AUDIO_CACHE);
    const hit = await c.match(abs(url));
    if (hit) {
      return URL.createObjectURL(await hit.blob());
    }
  } catch (e) {
    console.warn(e);
  }
  return url;
}

export function persistStorage() {
  navigator.storage?.persist?.().catch(() => {});
}
