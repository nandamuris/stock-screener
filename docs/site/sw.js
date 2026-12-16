// Minimal service worker for PWA offline support
const CACHE = "nandamuri-stocks-v20261212";
self.addEventListener("install", e => {
  e.waitUntil(
    caches.open(CACHE).then(cache => cache.addAll([
      "./",
      "./index.html",
      "./style.css",
      "./app.js",
      "./manifest.json"
    ]))
  );
});
self.addEventListener("fetch", e => {
  e.respondWith(
    caches.match(e.request).then(r => r || fetch(e.request).then(f => {
      caches.open(CACHE).then(c => c.fetch(f).then(resp => {
        // Don't cache API responses that change too often
        if (resp.status === 200 && !/\/api\//.test(e.request.url)) {
          c.put(e.request, resp.clone());
        }
        return resp;
      }));
    }))
  );
});