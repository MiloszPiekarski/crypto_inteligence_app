// Service worker panelu GoatCash (E12-7, PWA, bramka G12).
//
// Zasady (decyzja asystenta, zgoda ogólna właściciela 16.12.2026; raport G12):
// - strony zawsze z sieci (dane rynku muszą być świeże); bez sieci strona „Brak połączenia”
//   z pamięci (`/offline.html`), nigdy stara kopia danych;
// - pliki `/_next/static/*` mają w nazwie skrót treści (niezmienne), więc z pamięci;
// - inne zasoby (API, `/api/auth/*`, eksport) bez udziału workera; przejścia na strony
//   (także `/konto` i powrót z logowania) idą przez `strona()`, czyli prosto z sieci, bez zapisu;
// - tylko GET z tego samego źródła; pamięć ograniczona do LIMIT plików.
// Nazwa pamięci zawiera skrót `offline.html` (sprawdza go test/pwa-wersja.test.ts): zmiana
// strony offline albo podbicie numeru daje nową pamięć, a stara znika w `activate`.
// Awaryjne wyłączenie workera: docs/gates/G12.md, „Service worker: wyłączenie awaryjne”.
// Web Push alertów (E13, rozmowa 08, uzgodnienie z rozmową 07, docs/produkt/stan/08.md):
// powiadomienie bez treści (serwer push nie widzi alertu, worker nie ma tokenu API), więc
// pokazujemy ogólne „Nowe alerty”; kliknięcie otwiera albo przenosi kartę na `/alerty`.
// Bez `fetch` i bez pamięci.
const WERSJA = "goatcash-1-0c284d6dcb8c";
const OFFLINE = "/offline.html";
const POCZATKOWE = [OFFLINE, "/ikona-192.png"];
const LIMIT = 150;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(WERSJA)
      .then((c) => c.addAll(POCZATKOWE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((klucze) =>
        Promise.all(klucze.filter((k) => k !== WERSJA).map((k) => caches.delete(k))),
      )
      .then(() => self.clients.claim()),
  );
});

async function przytnij(pamiec) {
  const klucze = await pamiec.keys();
  for (let i = 0; i < klucze.length - LIMIT; i += 1) await pamiec.delete(klucze[i]);
}

async function statyczny(request) {
  const pamiec = await caches.open(WERSJA);
  const trafienie = await pamiec.match(request);
  if (trafienie) return trafienie;
  const odpowiedz = await fetch(request);
  if (odpowiedz.ok && odpowiedz.type === "basic") {
    await pamiec.put(request, odpowiedz.clone());
    await przytnij(pamiec);
  }
  return odpowiedz;
}

async function strona(request) {
  try {
    return await fetch(request);
  } catch {
    const zapas = await caches.match(OFFLINE);
    return zapas ?? Response.error();
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const adres = new URL(request.url);
  if (adres.origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    event.respondWith(strona(request));
    return;
  }
  if (adres.pathname.startsWith("/_next/static/")) event.respondWith(statyczny(request));
});

const ALERTY = "/alerty";

self.addEventListener("push", (event) => {
  event.waitUntil(
    self.registration.showNotification("GoatCash: nowe alerty", {
      body: "Zobacz alerty w panelu.",
      icon: "/ikona-192.png",
      tag: "goatcash-alerty",
      renotify: true,
      data: { url: ALERTY },
    }),
  );
});

async function otworzAlerty() {
  const karty = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  for (const karta of karty) {
    if (new URL(karta.url).origin !== self.location.origin) continue;
    const przeniesiona =
      new URL(karta.url).pathname === ALERTY ? karta : await karta.navigate(ALERTY);
    return (przeniesiona ?? karta).focus();
  }
  return self.clients.openWindow(ALERTY);
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(otworzAlerty());
});
