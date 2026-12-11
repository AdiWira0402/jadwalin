/* Service worker Jadwalin: halaman offline + cache file statis.
   Data jadwal TIDAK disimpan offline supaya tidak menampilkan jadwal yang sudah basi. */
const CACHE = "jadwalin-__VERSI__";
const OFFLINE = "__OFFLINE__";
const STATIS = [OFFLINE, "/static/css/app.css", "/static/js/app.js", "/static/img/ikon.svg", "/static/img/logo-64.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(STATIS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  if (req.mode === "navigate") {
    e.respondWith(fetch(req).catch(() => caches.match(OFFLINE)));
    return;
  }
  if (req.url.includes("/static/")) {
    // Network-first: selalu ambil versi terbaru dari server; cache hanya dipakai saat offline.
    // (Dulu cache-first: setelah update, browser laptop masih memakai app.js lama.)
    e.respondWith(fetch(req).then((res) => {
      const salin = res.clone();
      caches.open(CACHE).then((c) => c.put(req, salin));
      return res;
    }).catch(() => caches.match(req, { ignoreSearch: true })));
  }
});
