// PHANTOM offline cache: after the first visit, the app opens and answers with no internet
// (local AI does the answering). Files are served from the cache and refreshed in the background.
const CACHE = "phantom-v3";
const SHELL = ["./", "./app.html", "./chat.js", "./chat.css", "./phantom.css", "./md.js", "./ai.js", "./firebase-config.js",
  "./phantom.svg", "./manifest.webmanifest", "./vendor/firebase-app.js", "./vendor/firebase-ai.js",
  "./vendor/firebase-app-check.js", "./vendor/firebase-remote-config.js", "./vendor/jsQR.js",
  "./brand/icon-48.png", "./brand/icon-192.png", "./brand/icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.endsWith(".local.js")) return;   // AI calls, secrets: never cached
  e.respondWith(caches.open(CACHE).then(async (c) => {
    const key = e.request.mode === "navigate" ? "./app.html" : e.request;
    const hit = await c.match(key);
    const fresh = fetch(e.request).then((r) => { if (r.ok && e.request.mode !== "navigate") c.put(e.request, r.clone()); return r; });
    return hit ? (e.waitUntil(fresh.catch(() => {})), hit) : fresh;
  }));
});
