import { describe, expect, it } from "vitest";
import { izolinia, MIEJSCA_MAPY, poleWysokosci, punktMiejsca } from "@/lib/kino/mapa";
import { KOLEJNOSC_MIEJSC } from "@/lib/kino/trasy";

/** Pole stożka o wierzchołku w (cx, cy): h = 1 − odległość / r. */
function stozek(nx: number, ny: number, cx: number, cy: number, r: number): Float32Array {
  const p = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++)
    for (let i = 0; i < nx; i++) p[j * nx + i] = 1 - Math.hypot(i - cx, j - cy) / r;
  return p;
}

describe("izolinia (marching squares)", () => {
  it("poziomica stożka leży na okręgu o promieniu (1 − poziom) · r", () => {
    const nx = 81;
    const ny = 61;
    const [cx, cy, r] = [40.3, 29.7, 25];
    for (const poziom of [0.2, 0.5, 0.8]) {
      const odc = izolinia(stozek(nx, ny, cx, cy, r), nx, ny, poziom);
      expect(odc.length).toBeGreaterThan(0);
      expect(odc.length % 4).toBe(0);
      const promien = (1 - poziom) * r;
      for (let k = 0; k < odc.length; k += 2) {
        const d = Math.hypot((odc[k] as number) - cx, (odc[k + 1] as number) - cy);
        // interpolacja liniowa na krawędzi komórki: błąd poniżej jednej komórki
        expect(Math.abs(d - promien)).toBeLessThan(0.05);
      }
    }
  });

  it("poziomica zamknięta: każdy koniec odcinka jest wspólny z innym odcinkiem", () => {
    const nx = 41;
    const ny = 41;
    // środek poza węzłami w ogólnym położeniu: poziomica nie przechodzi przez węzeł siatki
    const odc = izolinia(stozek(nx, ny, 20.37, 19.61, 15), nx, ny, 0.4);
    const klucz = (x: number, y: number) => `${x.toFixed(6)},${y.toFixed(6)}`;
    const ile = new Map<string, number>();
    for (let k = 0; k < odc.length; k += 2) {
      const kl = klucz(odc[k] as number, odc[k + 1] as number);
      ile.set(kl, (ile.get(kl) ?? 0) + 1);
    }
    for (const n of ile.values()) expect(n).toBe(2);
  });

  it("pole stałe albo poziom poza zakresem: brak odcinków", () => {
    const p = new Float32Array(25).fill(0.3);
    expect(izolinia(p, 5, 5, 0.5)).toEqual([]);
    expect(izolinia(p, 5, 5, 0.1)).toEqual([]);
  });
});

describe("mapa świata", () => {
  it("każde miejsce sceny ma swój punkt na mapie, różny od innych, wewnątrz mapy", () => {
    const punkty = KOLEJNOSC_MIEJSC.filter((m) => m !== "intro").map(punktMiejsca);
    expect(new Set(punkty.map((p) => p.join())).size).toBe(punkty.length);
    for (const [x, y] of punkty) {
      expect(x).toBeGreaterThan(0.1);
      expect(x).toBeLessThan(0.9);
      expect(y).toBeGreaterThan(0.1);
      expect(y).toBeLessThan(0.9);
    }
    // intro startuje z miejsca strony głównej
    expect(punktMiejsca("intro")).toEqual(punktMiejsca("start"));
  });

  it("szczyty miejsc są najwyżej położone w swoim otoczeniu (pole deterministyczne)", () => {
    const nx = 200;
    const ny = 120;
    const pole = poleWysokosci(nx, ny, nx / ny);
    expect(poleWysokosci(nx, ny, nx / ny)).toEqual(pole);
    for (const s of Object.values(MIEJSCA_MAPY)) {
      const i = Math.round(s.x * (nx - 1));
      const j = Math.round(s.y * (ny - 1));
      const szczyt = pole[j * nx + i] as number;
      // 12 komórek dalej (ok. 6% szerokości) teren jest niżej
      for (const [di, dj] of [
        [12, 0],
        [-12, 0],
        [0, 8],
        [0, -8],
      ] as const)
        expect(pole[(j + dj) * nx + i + di] as number).toBeLessThan(szczyt);
    }
  });
});
