// Volta service worker: застосунок і дані працюють без мережі.
// Аудіо сюди не потрапляє: його кешує сам застосунок (src/offline.js) і грає через blob: URL.
const SHELL = 'volta-shell-v1';

self.addEventListener('install', (e) => {
  e.waitUntil(
    (async () => {
      const c = await caches.open(SHELL);
      const r = await fetch('./', { cache: 'no-cache' });
      const html = await r.clone().text();
      await c.put('./', r);
      const assets = [...html.matchAll(/(?:src|href)="(\.\/[^"]+)"/g)].map((m) => m[1]);
      await Promise.all(assets.map((a) => c.add(a).catch(() => {})));
      self.skipWaiting();
    })()
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    (async () => {
      for (const k of await caches.keys()) if (k.startsWith('volta-shell-') && k !== SHELL) await caches.delete(k);
      await self.clients.claim();
    })()
  );
});

const scope = new URL(self.registration.scope);
const rel = (url) => url.pathname.slice(scope.pathname.length);

async function networkFirst(req, cacheName, key = req) {
  const c = await caches.open(cacheName);
  try {
    const r = await fetch(req, { cache: 'no-cache' });
    if (r.ok) c.put(key, r.clone());
    return r;
  } catch (err) {
    const hit = await c.match(key);
    if (hit) return hit;
    throw err;
  }
}

async function cacheFirst(req) {
  const c = await caches.open(SHELL);
  const hit = await c.match(req);
  if (hit) return hit;
  const r = await fetch(req);
  if (r.ok) c.put(req, r.clone());
  return r;
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const path = rel(url);

  if (req.mode === 'navigate') return e.respondWith(networkFirst(req, SHELL, './'));
  if (path.startsWith('assets/')) return e.respondWith(cacheFirst(req));
  // дані й аудіо кешує сам застосунок (src/data.js, src/offline.js)
  if (/^(lessons|state|sources|audio)\//.test(path) || path === 'program.json') return;
  e.respondWith(networkFirst(req, SHELL));
});
