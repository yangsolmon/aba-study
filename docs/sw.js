// Offline support. Only ciphertext is ever cached; decrypted content lives in memory only.
// Figures are requested as fig/<id>.bin?v=<salt tag>, so a new password (new salt) means new URLs:
// they can be served cache-first. Everything else is network-first with the cache as fallback.
const CACHE = 'aba-study-v126';
// recordings: kept across app versions, newest 120 parts only (about 60 MB)
const AUDIO = 'aba-audio-1';
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png', 'core.json'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE && k !== AUDIO && !k.startsWith('aba-voice')).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.includes('/fig/') && url.searchParams.has('v')) {
    e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request).then(r => {
      if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
      return r;
    })));
    return;
  }
  if (url.searchParams.has('pdf')) return;   // big books go straight to the browser, never into the app cache
  if (url.searchParams.has('aud')) {
    e.respondWith(caches.open(AUDIO).then(async c => {
      const hit = await c.match(e.request); if (hit) return hit;
      const r = await fetch(e.request);
      if (r.ok) { await c.put(e.request, r.clone()).catch(() => {}); const ks = await c.keys(); for (const k of ks.slice(0, Math.max(0, ks.length - 120))) await c.delete(k); }
      return r;
    }));
    return;
  }
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
      return r;
    }).catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(l => l[0] ? l[0].focus() : self.clients.openWindow('./')));
});
