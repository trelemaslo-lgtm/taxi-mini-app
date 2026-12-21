// Bump this when you deploy changes you need every user to pick up immediately.
const CACHE_NAME = 'ingichka-taxi-v6';

// NOTE: `_redirects` is a hosting config file and is not served publicly (404),
// which made cache.addAll() reject and the service worker never installed.
const STATIC_ASSETS = [
  './',
  './index.html',
  './style.css',
  './app.js',
  './pro.js'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((k) => k.startsWith("ingichka-taxi-") && k !== CACHE_NAME).map((k) => caches.delete(k))
    ))
  );
  self.clients.claim();
});

function putInCache(req, res) {
  // Only cache good, same-origin or CORS responses (never errors or opaque ones)
  if (!res || !res.ok || res.type === 'opaque') return;
  const clone = res.clone();
  caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  const sameOrigin = url.origin === self.location.origin;

  // API calls: network-first with cache fallback (offline feed)
  if (url.pathname.includes('/api/') && url.pathname !== '/api/ads') return;
  if (url.pathname === '/api/ads') {
    event.respondWith(
      fetch(req)
        .then((res) => { putInCache(req, res); return res; })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Our own pages/scripts/styles: network-first so new deploys reach users,
  // cache only as an offline fallback (cache-first kept users on old app.js).
  if (sameOrigin) {
    event.respondWith(
      fetch(req)
        .then((res) => { putInCache(req, res); return res; })
        .catch(() => caches.match(req).then((cached) =>
          cached || (req.mode === 'navigate' ? caches.match('./index.html') : undefined)))
    );
    return;
  }

  // Third-party static files (Leaflet, map tiles): cache-first
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((res) => { putInCache(req, res); return res; });
    })
  );
});
