import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { describe, expect, it, vi } from "vitest";

// E13 (rozmowa 08): Web Push alertów w workerze panelu. Push bez treści: ogólne powiadomienie,
// kliknięcie otwiera albo przenosi kartę na /alerty; bez fetch i bez pamięci (uzgodnienie
// z rozmową 07, docs/produkt/stan/08.md).
const SW = readFileSync(path.join(__dirname, "..", "public", "sw.js"), "utf8");

type Sluchacz = (event: unknown) => void;

function zaladuj(
  karty: Array<{
    url: string;
    navigate: ReturnType<typeof vi.fn>;
    focus: ReturnType<typeof vi.fn>;
  }>,
) {
  const sluchacze: Record<string, Sluchacz> = {};
  const showNotification = vi.fn(() => Promise.resolve());
  const openWindow = vi.fn(() => Promise.resolve(null));
  const fetch = vi.fn();
  const caches = { open: vi.fn(), keys: vi.fn(), match: vi.fn(), delete: vi.fn() };
  const self = {
    addEventListener: (nazwa: string, f: Sluchacz) => {
      sluchacze[nazwa] = f;
    },
    location: { origin: "https://app.goatcash.app" },
    registration: { showNotification },
    clients: { matchAll: vi.fn(() => Promise.resolve(karty)), openWindow, claim: vi.fn() },
    skipWaiting: vi.fn(),
  };
  vm.runInNewContext(SW, { self, caches, fetch, URL, Response, Promise });
  return { sluchacze, showNotification, openWindow, fetch, caches };
}

async function zdarzenie(f: Sluchacz, extra: Record<string, unknown> = {}) {
  let praca: Promise<unknown> = Promise.resolve();
  f({ waitUntil: (p: Promise<unknown>) => (praca = p), ...extra });
  await praca;
}

describe("service worker: Web Push alertów", () => {
  it("push bez treści pokazuje ogólne powiadomienie, bez fetch i pamięci", async () => {
    const sw = zaladuj([]);
    await zdarzenie(sw.sluchacze.push as Sluchacz, { data: null });
    expect(sw.showNotification).toHaveBeenCalledWith(
      "GoatCash: nowe alerty",
      expect.objectContaining({ data: { url: "/alerty" }, tag: "goatcash-alerty" }),
    );
    expect(sw.fetch).not.toHaveBeenCalled();
    expect(sw.caches.open).not.toHaveBeenCalled();
  });

  it("kliknięcie bez otwartej karty otwiera /alerty", async () => {
    const sw = zaladuj([]);
    const close = vi.fn();
    await zdarzenie(sw.sluchacze.notificationclick as Sluchacz, { notification: { close } });
    expect(close).toHaveBeenCalled();
    expect(sw.openWindow).toHaveBeenCalledWith("/alerty");
  });

  it("kliknięcie przenosi otwartą kartę panelu na /alerty, obcej nie rusza", async () => {
    const obca = { url: "https://example.com/", navigate: vi.fn(), focus: vi.fn() };
    const panel = {
      url: "https://app.goatcash.app/rynek",
      navigate: vi.fn(() => Promise.resolve(null)),
      focus: vi.fn(),
    };
    const sw = zaladuj([obca, panel]);
    await zdarzenie(sw.sluchacze.notificationclick as Sluchacz, {
      notification: { close: vi.fn() },
    });
    expect(obca.navigate).not.toHaveBeenCalled();
    expect(panel.navigate).toHaveBeenCalledWith("/alerty");
    expect(panel.focus).toHaveBeenCalled();
    expect(sw.openWindow).not.toHaveBeenCalled();
  });
});
