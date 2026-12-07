import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { zakresToru } from "@/components/WyscigKoz";
import {
  Budowa,
  koza,
  kwantyl,
  losowe,
  naReliefie,
  oblok,
  odczyty,
  punktPlyty,
  ROLA,
  relief,
  silaWiatru,
  stozek,
  trasaKapitalu,
  ukladReliefu,
  ukladStozka,
  wygladz,
  xOdczytu,
} from "@/lib/kino/uklad";
import type { Backtest, Quantiles } from "@/lib/typy";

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

// Wynik testu z atrapy e2e (przecięcie EMA, BTC, 2 lata): strategia kończy pod „kup i trzymaj”.
const TEST = JSON.parse(
  readFileSync(path.join(import.meta.dirname, "../../e2e/fixtures/backtest-ema.json"), "utf-8"),
) as Backtest;
const TEREN = TEST.benchmark.equity.map((p) => p.equity);
const TRASA = TEST.result.equity.map((p) => p.equity);

describe("stół reliefowy z danych", () => {
  it("wspólna skala obejmuje teren i trasę; wyższa wartość wyżej na stole", () => {
    const u = ukladReliefu(TEREN, TRASA);
    for (const v of [...TEREN, ...TRASA]) {
      expect(u.y(v)).toBeGreaterThan(0);
      expect(u.y(v)).toBeLessThan(1);
    }
    expect(u.y(Math.max(...TEREN))).toBeLessThan(u.y(Math.min(...TEREN)));
    // stała seria nie dzieli przez zero
    const plaska = ukladReliefu([5, 5, 5], null);
    expect(Number.isFinite(plaska.y(5))).toBe(true);
  });

  it("przednia grań leży dokładnie na danych (bez wygładzania), w prostokącie panelu", () => {
    const u = ukladReliefu(TEREN, null);
    const n = 6000;
    const b = new Budowa(n);
    relief(b, TEREN, u, PROST, n, losowe(3));
    const nPrzod = Math.round(n * 0.34);
    const k = TEREN.length;
    for (let i = 0; i < nPrzod; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      // odwrócenie wzoru x z naReliefie dla d = 0
      const s = (x / PROST.w - 0.03) / 0.94;
      const pos = s * (k - 1);
      const j = Math.min(k - 2, Math.floor(pos));
      const t = pos - j;
      const v = (TEREN[j] as number) * (1 - t) + (TEREN[j + 1] as number) * t;
      expect(y).toBeCloseTo(PROST.h * (naReliefie(s, v, 0, u)[1] as number), 2);
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.dane);
    }
    for (let i = 0; i < b.zajete; i++) {
      const x = b.tor[i * 4] as number;
      const y = b.tor[i * 4 + 1] as number;
      expect(x).toBeGreaterThanOrEqual(0);
      expect(x).toBeLessThanOrEqual(PROST.w);
      expect(y).toBeGreaterThanOrEqual(0);
      expect(y).toBeLessThanOrEqual(PROST.h);
    }
  });

  it("głębia: tylne warstwy wyżej, węższe i ciemniejsze", () => {
    const u = ukladReliefu(TEREN, null);
    const v = TEREN[0] as number;
    const [xp, yp] = naReliefie(0, v, 0, u);
    const [xt, yt] = naReliefie(0, v, 1, u);
    expect(yt).toBeLessThan(yp);
    expect(xt).toBeGreaterThan(xp);
  });

  it("trasa strategii: wartości z krzywej kapitału, złota, pod terenem tam, gdzie wynik gorszy", () => {
    const u = ukladReliefu(TEREN, TRASA);
    const n = 3000;
    const b = new Budowa(n);
    const w = trasaKapitalu(b, TRASA, u, PROST, n, losowe(5));
    const lo = Math.min(...TRASA);
    const hi = Math.max(...TRASA);
    for (const v of w) {
      expect(v).toBeGreaterThanOrEqual(lo - 1e-6);
      expect(v).toBeLessThanOrEqual(hi + 1e-6);
    }
    for (let i = 0; i < n; i++) expect(b.kolor[i * 4]).toBeGreaterThan(0.9);
    // koniec testu: strategia 4315 < „kup i trzymaj” 4601, więc trasa niżej na stole
    const koniecTrasy = naReliefie(1, TRASA.at(-1) as number, 0, u)[1];
    const koniecTerenu = naReliefie(1, TEREN.at(-1) as number, 0, u)[1];
    expect(TEST.result.final_capital).toBeLessThan(TEST.benchmark.final_capital);
    expect(koniecTrasy).toBeGreaterThan(koniecTerenu);
  });

  it("wygładzanie: stała seria bez zmian, okno 0 = dane, ten sam obraz przy tym samym ziarnie", () => {
    expect(wygladz([2, 2, 2, 2], 3)).toEqual([2, 2, 2, 2]);
    expect(wygladz([1, 5, 2], 0)).toEqual([1, 5, 2]);
    expect(wygladz([0, 3, 0], 1)).toEqual([1.5, 1, 1.5]);
    const u = ukladReliefu(TEREN, TRASA);
    const a = new Budowa(500);
    const c = new Budowa(500);
    relief(a, TEREN, u, PROST, 500, losowe(9));
    relief(c, TEREN, u, PROST, 500, losowe(9));
    expect(a.tor).toEqual(c.tor);
  });
});

describe("stacja kalibracji z metryk agentów", () => {
  // przewagi Briera nad częstością z historii (test historyczny w atrapie: nikt nie jest lepszy)
  const przewagi = [-0.0009, null, -0.0001, -0.028, 0.012];
  const zakres = zakresToru(przewagi.filter((p): p is number => p !== null));
  const tory = przewagi.map((przewaga, i) => ({
    prost: { x: 200, y: 100 + i * 42, w: 600, h: 34 },
    przewaga,
  }));

  it("odczyt w tej samej skali co wyścig (50% = punkt odniesienia)", () => {
    expect(zakres).toBe(0.03);
    expect(xOdczytu(tory[0] as (typeof tory)[number], zakres)).toBeCloseTo(
      200 + 600 * (0.5 - 0.0009 / 0.03 / 2),
      6,
    );
    expect(xOdczytu(tory[1] as (typeof tory)[number], zakres)).toBeNull();
    const b = new Budowa(4000);
    const x = odczyty(b, tory, zakres, 4000, losowe(11));
    expect(x[1]).toBeNull();
    for (const [i, t] of tory.entries()) {
      if (t.przewaga === null) continue;
      expect(x[i]).toBeGreaterThanOrEqual(t.prost.x);
      expect(x[i]).toBeLessThanOrEqual(t.prost.x + t.prost.w);
      // gorszy na lewo od punktu odniesienia, lepszy na prawo
      expect(Math.sign((x[i] as number) - 500)).toBe(Math.sign(t.przewaga));
    }
  });

  it("złoto tylko u agenta lepszego od punktu odniesienia; strumień od południka do odczytu", () => {
    const b = new Budowa(4000);
    odczyty(b, tory, zakres, 4000, losowe(12));
    for (let i = 0; i < b.zajete; i++) {
      const x0 = b.tor[i * 4] as number;
      const y0 = b.tor[i * 4 + 1] as number;
      const x1 = b.tor[i * 4 + 2] as number;
      const zloty = (b.kolor[i * 4] as number) > 0.9 && (b.kolor[i * 4 + 2] as number) < 0.5;
      const tor = Math.min(4, Math.max(0, Math.floor((y0 - 96) / 42)));
      if (zloty) expect(tor).toBe(4);
      if (x0 !== x1) {
        // strumień zaczyna się na południku i kończy w odczycie swojego toru
        expect(x0).toBe(500);
        expect(x1).toBeCloseTo(xOdczytu(tory[tor] as (typeof tory)[number], zakres) as number, 6);
      }
      expect(b.cechy[i * 4 + 1]).toBe(ROLA.dane);
    }
  });
});
