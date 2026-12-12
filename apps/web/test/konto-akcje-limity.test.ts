// @vitest-environment node
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { Limiter, REGULY } from "@/lib/limity";

// Każda akcja konta ma limit prób, sprawdzany i zwracany przed pierwszym wywołaniem Better Auth
// (audyt końcowy rozszerzenia 12.12.2026, macierz kont, poz. 22; recenzja K22 w
// docs/recenzje/audyt-konto-dane.md). Test czyta źródło bez komentarzy, żeby nowa akcja bez
// limitu nie przeszła po cichu; zachowanie samego limitera sprawdza `lib/limity.test.ts`.
const zrodlo = readFileSync(join(__dirname, "../app/konto/konto-akcje.ts"), "utf8")
  .replace(/\/\*[\s\S]*?\*\//g, "")
  .replace(/^\s*\/\/.*$/gm, "")
  .replace(/\s\/\/\s.*$/gm, "");
const akcje = zrodlo
  .split(/^(?=export async function )/m)
  .slice(1)
  .map((cialo) => ({ nazwa: /^export async function (\w+)/.exec(cialo)?.[1] ?? "?", cialo }));

// limit liczony ORAZ zwracany: `const x = limit(...); if (x) return x;` (bez średnika
// w środku, żeby wywołanie wstawione między limit a return nie przeszło: recenzja K22-R7)
const LIMIT = /const (\w+) = limit\(([^;]*?)\);\s*if \(\1\) return \1;/;

const ZALOGOWANE: Record<string, string> = {
  zmienNazwe: "[REGULY.kontoUzytkownik, z.s.user.id]",
  zmienHaslo: "[REGULY.hasloSesja, z.s.session.id]",
  ustawHaslo: "[REGULY.hasloSesja, z.s.session.id]",
  wylogujSesje: "[REGULY.obronaSesja, z.s.session.id]",
  wylogujInne: "[REGULY.obronaSesja, z.s.session.id]",
  polaczGoogle: "[REGULY.kontoUzytkownik, z.s.user.id]",
  odlaczGoogle: "[REGULY.obronaSesja, z.s.session.id]",
};

describe("limity w akcjach konta", () => {
  it("plik ma wszystkie znane akcje (test nie przechodzi na pustym podziale)", () => {
    expect(akcje.map((a) => a.nazwa)).toEqual(expect.arrayContaining(Object.keys(ZALOGOWANE)));
    expect(akcje.length).toBeGreaterThanOrEqual(13);
  });

  it.each(akcje)("$nazwa sprawdza i zwraca limit przed wywołaniem Better Auth", ({ cialo }) => {
    const m = LIMIT.exec(cialo);
    expect(m).not.toBeNull();
    const a = cialo.search(/\bauth\b/);
    if (a > -1) expect(m?.index ?? Number.POSITIVE_INFINITY).toBeLessThan(a);
  });

  it.each(Object.entries(ZALOGOWANE))("%s liczy próby właściwą regułą i kluczem", (nazwa, para) => {
    const cialo = akcje.find((a) => a.nazwa === nazwa)?.cialo ?? "";
    expect(LIMIT.exec(cialo)?.[2]).toBe(`[${para}]`);
  });

  it("wyczerpany licznik jednej sesji nie blokuje drugiej sesji tego samego konta (K22-R1, R6)", () => {
    const l = new Limiter(() => 0);
    for (const r of [REGULY.obronaSesja, REGULY.hasloSesja]) {
      for (let i = 0; i < r.limit; i++) expect(l.sprawdz([[r, "sesja-napastnika"]])).toBeNull();
      expect(l.sprawdz([[r, "sesja-napastnika"]])).not.toBeNull();
      expect(l.sprawdz([[r, "sesja-wlasciciela"]])).toBeNull();
    }
    expect(REGULY.kontoUzytkownik).toMatchObject({ limit: 30, oknoS: 15 * 60 });
    expect(REGULY.obronaSesja).toMatchObject({ limit: 30, oknoS: 15 * 60 });
    expect(REGULY.hasloSesja).toMatchObject({ limit: 10, oknoS: 15 * 60 });
  });
});
