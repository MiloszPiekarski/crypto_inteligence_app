import { describe, expect, it } from "vitest";
import {
  BARWY,
  CZESC,
  type Czesc,
  linieZnaku,
  probkujZnak,
  RAMKA_ZNAKU,
  rzutujZnak,
} from "@/lib/kino/kozaZnak";

// Fala 4 (12.12.2026): znak kozy en face z cząstek zamiast bryły 3D. Właściciel: „od przodu
// narysowana z cząstek, coś jak logo … agresywna, ale bez czerwonych oczu”.

const k = probkujZnak();
const punkty = Array.from({ length: k.liczba }, (_, i) => ({
  x: k.punkty[i * 3] as number,
  y: k.punkty[i * 3 + 1] as number,
  czesc: k.czesci[i] as Czesc,
}));

describe("znak kozy z cząstek (fala 4)", () => {
  it("ma wszystkie części i rozsądną liczbę punktów (czytelny, ale lekki)", () => {
    expect(k.liczba).toBeGreaterThan(800);
    expect(k.liczba).toBeLessThan(4000);
    for (const c of Object.values(CZESC)) {
      expect(punkty.filter((p) => p.czesc === c).length, `część ${c}`).toBeGreaterThan(20);
    }
  });

  it("jest dokładnie symetryczny: każdy punkt ma lustro po drugiej stronie osi", () => {
    const klucz = (x: number, y: number, c: number) =>
      `${Math.round(x * 1e4)},${Math.round(y * 1e4)},${c}`;
    const zbior = new Set(punkty.map((p) => klucz(p.x, p.y, p.czesc)));
    const bez = punkty.filter((p) => !zbior.has(klucz(-p.x, p.y, p.czesc)));
    expect(bez.length).toBe(0);
  });

  it("mieści się w ramce znaku (płótno w scenie dopasowuje się do niej)", () => {
    for (const p of punkty) {
      expect(p.x).toBeGreaterThanOrEqual(RAMKA_ZNAKU.xMin);
      expect(p.x).toBeLessThanOrEqual(RAMKA_ZNAKU.xMaks);
      expect(p.y).toBeGreaterThanOrEqual(RAMKA_ZNAKU.yMin);
      expect(p.y).toBeLessThanOrEqual(RAMKA_ZNAKU.yMaks);
    }
    // ramka nie jest dużo większa od znaku (inaczej znak byłby niepotrzebnie mały)
    const xs = punkty.map((p) => p.x);
    const ys = punkty.map((p) => p.y);
    expect(Math.max(...xs)).toBeGreaterThan(RAMKA_ZNAKU.xMaks - 0.1);
    expect(Math.max(...ys)).toBeGreaterThan(RAMKA_ZNAKU.yMaks - 0.1);
    expect(Math.min(...ys)).toBeLessThan(RAMKA_ZNAKU.yMin + 0.1);
  });

  it("układ znaku: rogi na górze, broda na dole, oczy pod rogami i nad brodą", () => {
    const sr = (c: Czesc) => {
      const z = punkty.filter((p) => p.czesc === c);
      return z.reduce((s, p) => s + p.y, 0) / z.length;
    };
    expect(sr(CZESC.rog)).toBeGreaterThan(sr(CZESC.oko));
    expect(sr(CZESC.oko)).toBeGreaterThan(sr(CZESC.broda));
    // rogi rozłożone szerzej niż głowa (sylwetka znaku)
    const szer = (c: Czesc) => Math.max(...punkty.filter((p) => p.czesc === c).map((p) => p.x));
    expect(szer(CZESC.rog)).toBeGreaterThan(0.85);
  });

  it("brwi ścięte ku środkowi (gniew): wewnętrzny koniec niżej niż zewnętrzny", () => {
    // brew to pierwsza z linii obrysu o dwóch punktach i dodatnim x na wysokości oczu
    const brwi = linieZnaku().filter(
      (l) =>
        l.czesc === CZESC.glowa &&
        l.punkty.length === 2 &&
        (l.punkty[0] as readonly [number, number])[0] > 0,
    );
    expect(brwi.length).toBeGreaterThan(0);
    for (const b of brwi) {
      const [zew, wew] = b.punkty as [readonly [number, number], readonly [number, number]];
      expect(zew[0]).toBeGreaterThan(wew[0]);
      expect(wew[1]).toBeLessThan(zew[1]);
    }
  });

  it("bez czerwieni: każda barwa (także oczu) ma zieleń co najmniej 0,75 czerwieni", () => {
    for (const [r, g] of Object.values(BARWY)) expect(g).toBeGreaterThanOrEqual(0.75 * r);
  });

  it("deterministyczny: ta sama próbka daje te same punkty", () => {
    const b = probkujZnak();
    expect(b.liczba).toBe(k.liczba);
    expect(Array.from(b.punkty)).toEqual(Array.from(k.punkty));
  });

  it("klatka zależy tylko od czasu sceny: ten sam czas to ten sam obraz, inny czas inny", () => {
    const a = rzutujZnak(k, 2.5, 40, [50, 80]);
    const b = rzutujZnak(k, 2.5, 40, [50, 80]);
    const c = rzutujZnak(k, 3.5, 40, [50, 80]);
    expect(b).toEqual(a);
    expect(c).not.toEqual(a);
    for (const s of a) {
      expect(s.a).toBeGreaterThan(0);
      expect(s.a).toBeLessThanOrEqual(1);
    }
  });

  it("rzut zachowuje symetrię względem środka płótna", () => {
    const a = rzutujZnak(k, 1.1, 40, [50, 80]);
    const xs = a.map((s) => s.x - 50);
    const suma = xs.reduce((s, x) => s + x, 0);
    // (precyzja Float32 punktów: tysięczne piksela)
    expect(Math.abs(suma / xs.length)).toBeLessThan(1e-3);
  });
});
