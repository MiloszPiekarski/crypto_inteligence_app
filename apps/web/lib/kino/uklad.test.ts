import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  Budowa,
  koza,
  kwantyl,
  losowe,
  oblok,
  punktPlyty,
  ROLA,
  silaWiatru,
  stozek,
  ukladStozka,
} from "@/lib/kino/uklad";
import type { Quantiles } from "@/lib/typy";

// Kwantyle z prawdziwej odpowiedzi API (atrapa e2e, zapis staging z 05.12.2026).
const OCENA = JSON.parse(
  readFileSync(path.join(import.meta.dirname, "../../e2e/fixtures/assessment-BTC.json"), "utf-8"),
) as { quantiles: Quantiles };
const Q = OCENA.quantiles;
const ZAMKNIECIE = 100_000;
const PROST = { x: 0, y: 0, w: 1000, h: 520 };

describe("stożek scenariuszy z cząstek", () => {
  it("funkcja kwantylowa przechodzi przez kwantyle z API", () => {
    expect(kwantyl(Q, 0.05)).toBe(Q.q05);
    expect(kwantyl(Q, 0.25)).toBe(Q.q25);
    expect(kwantyl(Q, 0.5)).toBe(Q.q50);
    expect(kwantyl(Q, 0.75)).toBe(Q.q75);
    expect(kwantyl(Q, 0.95)).toBe(Q.q95);
    // poza pasmem 5–95% API nic nie mówi: przycięte do skrajnych kwantyli
    expect(kwantyl(Q, 0)).toBe(Q.q05);
    expect(kwantyl(Q, 1)).toBe(Q.q95);
  });

  it("gęstość cząstek odpowiada prawdopodobieństwu z kwantyli", () => {
    const n = 20_000;
    const b = new Budowa(n);
    const u = ukladStozka([ZAMKNIECIE * 0.98, ZAMKNIECIE], ZAMKNIECIE, Q);
    const konce = [...stozek(b, ZAMKNIECIE, Q, u, PROST, n, losowe(1))];
    const cena = (k: keyof Quantiles) => ZAMKNIECIE * Math.exp(Q[k]);
    const udzial = (f: (c: number) => boolean) => konce.filter(f).length / n;
    // Cząstki pokrywają tylko pasmo 5–95% (90% masy), poziomy równomiernie, więc wyprowadzenie
    // niezależne od kodu: P(cena ≤ q_p | pasmo) = (p − 0,05) / 0,9.
    const tol = 2 / n;
    expect(udzial((c) => c <= cena("q25"))).toBeCloseTo((0.25 - 0.05) / 0.9, 3);
    expect(Math.abs(udzial((c) => c <= cena("q50")) - (0.5 - 0.05) / 0.9)).toBeLessThan(tol + 1e-3);
    expect(Math.abs(udzial((c) => c <= cena("q75")) - (0.75 - 0.05) / 0.9)).toBeLessThan(
      tol + 1e-3,
    );
    // żadna cząstka poza pasmem z API (bez wymyślonych ogonów)
    expect(Math.min(...konce)).toBeGreaterThanOrEqual(cena("q05") * (1 - 1e-12));
    expect(Math.max(...konce)).toBeLessThanOrEqual(cena("q95") * (1 + 1e-12));
  });

  it("cząstki startują z ceny oceny i kończą na horyzoncie 24 h, w swojej cenie", () => {
    const n = 500;
    const b = new Budowa(n);
    const u = ukladStozka([ZAMKNIECIE], ZAMKNIECIE, Q);
    const konce = stozek(b, ZAMKNIECIE, Q, u, PROST, n, losowe(2));
    for (let i = 0; i < n; i++) {
      const o = i * 4;
      expect(b.tor[o]).toBeCloseTo(u.x0 * PROST.w, 3);
      expect(b.tor[o + 1]).toBeCloseTo(u.y(ZAMKNIECIE) * PROST.h, 3);
      expect(b.tor[o + 2]).toBeCloseTo(u.x1 * PROST.w, 3);
      expect(b.tor[o + 3]).toBeCloseTo(u.y(konce[i] as number) * PROST.h, 3);
      expect(b.cechy[o + 1]).toBe(ROLA.dane);
    }
  });

  it("oś cen: wyższa cena wyżej na ekranie, pasmo mieści się w wykresie", () => {
    const u = ukladStozka([90_000, 110_000], ZAMKNIECIE, Q);
    expect(u.y(110_000)).toBeLessThan(u.y(90_000));
    for (const k of ["q05", "q95"] as const) {
      const y = u.y(ZAMKNIECIE * Math.exp(Q[k]));
      expect(y).toBeGreaterThan(0);
      expect(y).toBeLessThan(1);
    }
  });
});

describe("pogoda z danych", () => {
  it("wiatr wynika z poziomu ryzyka; bez oceny bezwietrznie", () => {
    expect(silaWiatru(null)).toBe(0);
    expect(silaWiatru("niskie")).toBeLessThan(silaWiatru("podwyższone"));
    expect(silaWiatru("podwyższone")).toBeLessThan(silaWiatru("wysokie"));
  });
});

describe("koza z logo", () => {
  it("kolor cząstki = kolor piksela logo, kształt wpisany w prostokąt z zachowaniem proporcji", () => {
    const probki = {
      szer: 4,
      wys: 2,
      dane: new Float32Array([0.5, 0.5, 1, 0, 0, 1, 3.5, 1.5, 0.2, 0.4, 0.6, 0.8]),
      liczba: 2,
    };
    const b = new Budowa(10);
    koza(b, probki, { x: 0, y: 0, w: 400, h: 400 }, 10);
    expect(b.zajete).toBe(2);
    // skala 100 (szerokość 4 → 400), wysokość 200 wyśrodkowana w 400
    expect([b.tor[0], b.tor[1]]).toEqual([50, 150]);
    expect([...b.kolor.slice(4, 8)].map((v) => Number(v.toFixed(2)))).toEqual([0.2, 0.4, 0.6, 0.8]);
  });
});

describe("punkty fotografii tła na ekranie", () => {
  it("cover bez zapasu i skali: kadr 2:1 na ekranie 2:1 pokrywa się z ekranem", () => {
    expect(punktPlyty([0, 0], 2, 1000, 500, 1, 0)).toEqual([0, 0]);
    expect(punktPlyty([1, 1], 2, 1000, 500, 1, 0)).toEqual([1000, 500]);
  });
  it("kadr kwadratowy na ekranie 2:1: szerokość dopasowana, góra i dół przycięte", () => {
    // obraz 1000×1000, środek w (500, 250): punkt z 1/4 wysokości kadru wypada na górnej krawędzi
    expect(punktPlyty([0.5, 0.25], 1, 1000, 500, 1, 0)).toEqual([500, 0]);
  });
  it("środek kadru zawsze na środku ekranu; skala i zapas rozsuwają punkty od środka", () => {
    expect(punktPlyty([0.5, 0.5], 1.79, 1440, 900)).toEqual([720, 450]);
    const [x] = punktPlyty([0.75, 0.5], 2, 1000, 500, 1.06, 0.04);
    // szerokość warstwy 1080 (zapas 4% z obu stron), skala 1,06: 0,25 · 1080 · 1,06 = 286,2
    expect(x).toBeCloseTo(500 + 286.2, 6);
  });
  it("zdjęcie zsunięte w dół: górna krawędź o przesunięcie · wysokość warstwy niżej", () => {
    // warstwa = ekran 400×800 (bez zapasu i skali), kadr 400×800 od y = 0,1 · 800 = 80
    const [x, y] = punktPlyty([0.5, 0.25], 0.5, 400, 800, 1, 0, 0.1);
    expect(x).toBe(200);
    expect(y).toBeCloseTo(280, 9);
  });
});

describe("chmura w locie między zakładkami", () => {
  it("wszystkie cząstki w elipsie wokół środka, przypięte do ekranu, ze złotem jako akcentem", () => {
    const b = new Budowa(4000);
    oblok(b, [500, 300], 100, 4000, losowe(7));
    let zlote = 0;
    for (let i = 0; i < 4000; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      // elipsa o półosiach 160 i 70 (promien · 1,6 i · 0,7)
      expect(((x - 500) / 160) ** 2 + ((y - 300) / 70) ** 2).toBeLessThanOrEqual(1 + 1e-9);
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.tlo);
      if ((b.kolor[i * 4] as number) > 0.9) zlote++;
    }
    expect(zlote / 4000).toBeGreaterThan(0.04);
    expect(zlote / 4000).toBeLessThan(0.12);
  });
});
