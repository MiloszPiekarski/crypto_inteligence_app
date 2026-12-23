// Awaryjny service worker (E12-7; recenzja PWA, uwaga 1). Użycie: skopiować ten plik na
// `public/sw.js` i wdrożyć. Przeglądarki pobierają `/sw.js` bez pamięci (nagłówek w
// next.config.ts), instalują tę wersję, która usuwa całą pamięć workera, wyrejestrowuje go
// i odświeża otwarte karty; potem panel działa jak bez PWA. Bez obsługi `fetch`.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((klucze) => Promise.all(klucze.map((k) => caches.delete(k))))
      .then(() => self.registration.unregister())
      .then(() => self.clients.matchAll({ type: "window" }))
      .then((karty) => Promise.all(karty.map((k) => k.navigate(k.url)))),
  );
});
