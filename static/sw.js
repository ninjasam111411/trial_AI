// Neural's service worker: lets Neural be installed as an app and keeps the
// app's look (not your chats) cached so it opens fast. API calls always go
// to the Neural program running on your computer.
const CACHE = "neural-shell-v6";
const SHELL = ["/", "/static/style.css", "/static/looks.css", "/static/looks.js", "/static/stepcard.js", "/static/code.js", "/static/app.js", "/static/vendor/thinking-orbs.js", "/static/vendor/onest.woff2",
               "/static/icons/icon.svg", "/static/icons/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // Network first (so updates show right away), cached copy if Neural isn't running.
  e.respondWith(fetch(e.request).then((res) => {
    const copy = res.clone();
    caches.open(CACHE).then((c) => c.put(e.request, copy));
    return res;
  }).catch(() => caches.match(e.request)));
});
