import { describe, expect, it } from "vitest";
import {
  analogie,
  dystrybuanta,
  kwantyl,
  perspektywa,
  poprawneKwantyle,
  rezimZPewnoscia,
  ryzykoKwotowo,
  strataNaKapitale,
  zmiennoscWzgledna,
} from "@/lib/scenariusze";
import type { Evidence, Quantiles } from "@/lib/typy";

// Wartości referencyjne policzone niezależnie w Pythonie (numpy.interp, numpy.std z ddof=1,
// math.exp) na danych z atrapy (e2e/fixtures/assessment-BTC.json, evidence-BTC.json).
const Q: Quantiles = {
  q05: -0.10263543088947619,
  q25: -0.035738414015234574,
  q50: -0.0014404162055823163,
  q75: 0.03250241529912878,
  q95: 0.10496804728043574,
};

const dowod = (facts: Record<string, unknown>, extra: Partial<Evidence> = {}) =>
  ({ facts, quantiles: null, regime_view: null, ...extra }) as unknown as Evidence;

describe("kwantyle oceny: interpolacja liniowa między węzłami", () => {
  it("10. i 90. percentyl = numpy.interp", () => {
    expect(kwantyl(Q, 0.1)).toBeCloseTo(-0.08591117667091579, 12);
    expect(kwantyl(Q, 0.9)).toBeCloseTo(0.086851639285109, 12);
  });

  it("w węzłach zwraca dokładnie kwantyl z API", () => {
    expect(kwantyl(Q, 0.05)).toBe(Q.q05);
    expect(kwantyl(Q, 0.5)).toBeCloseTo(Q.q50, 15);
    expect(kwantyl(Q, 0.95)).toBeCloseTo(Q.q95, 15);
  });

  it("poza [5%; 95%] nie zgaduje ogona", () => {
    expect(() => kwantyl(Q, 0.01)).toThrow(RangeError);
    expect(() => kwantyl(Q, 0.99)).toThrow(RangeError);
  });

  it("dystrybuanta odwraca kwantyl (właściwość, 200 punktów)", () => {
    for (let i = 0; i <= 200; i++) {
      const p = Math.min(0.95, 0.05 + (0.9 * i) / 200);
      const s = dystrybuanta(Q, kwantyl(Q, p));
      expect(s.rodzaj).toBe("liczba");
      if (s.rodzaj === "liczba") expect(s.p).toBeCloseTo(p, 10);
    }
  });

  it("dystrybuanta jest niemalejąca", () => {
    let poprzednie = 0;
    for (let x = -0.1; x <= 0.1; x += 0.001) {
      const s = dystrybuanta(Q, x);
      if (s.rodzaj === "liczba") {
        expect(s.p).toBeGreaterThanOrEqual(poprzednie - 1e-12);
        poprzednie = s.p;
      }
    }
  });

  it("poza zakresem kwantyli: granica zamiast liczby", () => {
    expect(dystrybuanta(Q, -0.2)).toEqual({ rodzaj: "mniej_niz", granica: 0.05 });
    expect(dystrybuanta(Q, 0.2)).toEqual({ rodzaj: "wiecej_niz", granica: 0.95 });
  });

  it("równe kwantyle (płaski odcinek) nie dzielą przez zero", () => {
    const plaskie = { q05: -0.01, q25: 0, q50: 0, q75: 0, q95: 0.01 };
    expect(dystrybuanta(plaskie, 0)).toEqual({ rodzaj: "liczba", p: 0.75 });
    expect(poprawneKwantyle(plaskie)).toBe(true);
    expect(poprawneKwantyle({ ...plaskie, q50: -0.02 })).toBe(false);
    expect(poprawneKwantyle({ ...plaskie, q50: Number.NaN })).toBe(false);
  });
});

describe("perspektywa ceny na 24 h", () => {
  it("przedział 8 na 10 i szanse ruchu o więcej niż 5% = numpy", () => {
    const p = perspektywa(45491.5, Q);
    expect(p).not.toBeNull();
    if (!p) return;
    expect(p.cenaOd).toBeCloseTo(45491.5 * Math.exp(-0.08591117667091579), 6);
    expect(p.cenaDo).toBeCloseTo(45491.5 * Math.exp(0.086851639285109), 6);
    expect(p.cenaSrodek).toBeCloseTo(45491.5 * Math.exp(Q.q50), 6);
    expect(p.spadek).toEqual({ rodzaj: "liczba", p: expect.closeTo(0.20349604182931708, 12) });
    expect(p.wzrost).toEqual({ rodzaj: "liczba", p: expect.closeTo(0.20504696937023936, 12) });
  });

  it("wąski rozkład: ruch o 5% poza zakresem modelu = „mniej niż 5%”", () => {
    const w = { q05: -0.02, q25: -0.01, q50: 0, q75: 0.01, q95: 0.02 };
    const p = perspektywa(100, w);
    expect(p?.spadek).toEqual({ rodzaj: "mniej_niz", granica: 0.05 });
    expect(p?.wzrost).toEqual({ rodzaj: "mniej_niz", granica: expect.closeTo(0.05, 12) });
  });

  it("złe dane: brak perspektywy zamiast liczb", () => {
    expect(perspektywa(0, Q)).toBeNull();
    expect(perspektywa(100, { ...Q, q25: 0.5 })).toBeNull();
  });
});

describe("zmienność względem normy pary", () => {
  it("krotność i percentyl = numpy (okna 30 dni, odchylenie z próby)", () => {
    const zamkniecia = Array.from(
      { length: 80 },
      (_, i) => 100 * Math.exp(0.03 * Math.sin(i * 0.7) + 0.02 * Math.sin(i * 0.13) + 0.002 * i),
    );
    const z = zmiennoscWzgledna(0.014745975255632177, zamkniecia);
    expect(z?.okna).toBe(50);
    expect(z?.krotnosc).toBeCloseTo(0.9977735400021943, 10);
    expect(z?.percentyl).toBeCloseTo(0.4, 12);
  });

  it("dane atrapy BTC: 170 okien, wahania 3,3 raza większe niż zwykle", () => {
    // 200 zamknięć dziennych z e2e/fixtures/candles-BTC-1d.json (numpy: 3.3437561928752038)
    const z = zmiennoscWzgledna(0.06694662361238399, ZAMKNIECIA_BTC);
    expect(z?.okna).toBe(170);
    expect(z?.krotnosc).toBeCloseTo(3.3437561928752038, 8);
    expect(z?.percentyl).toBe(1);
  });

  it("za mało historii albo zła sigma: brak porównania", () => {
    expect(zmiennoscWzgledna(0.05, [100, 101, 102])).toBeNull();
    expect(zmiennoscWzgledna(0, ZAMKNIECIA_BTC)).toBeNull();
    expect(zmiennoscWzgledna(Number.NaN, ZAMKNIECIA_BTC)).toBeNull();
  });
});

describe("ryzyko, reżim i analogie z faktów dowodów", () => {
  it("VaR i CVaR 95% na 1000 USDT = 1000 · (1 − e^−v)", () => {
    const r = ryzykoKwotowo(dowod({ var_95: 0.10130590382641062, cvar_95: 0.15108675172063496 }));
    expect(r?.var95).toBeCloseTo(96.343441398288, 9);
    expect(r?.cvar95).toBeCloseTo(140.22689137268364, 9);
    expect(strataNaKapitale(0)).toBe(0);
    expect(ryzykoKwotowo(dowod({ var_95: "x", cvar_95: 0.1 }))).toBeNull();
    expect(ryzykoKwotowo(undefined)).toBeNull();
  });

  it("pewność reżimu = prawdopodobieństwo rozpoznanego stanu", () => {
    const r = rezimZPewnoscia(
      dowod(
        { prob_high_volatility: 0.9513696058626754, prob_crisis: 0.0486 },
        {
          regime_view: "high_volatility",
        },
      ),
    );
    expect(r).toEqual({ rezim: "high_volatility", pewnosc: 0.9513696058626754 });
    expect(rezimZPewnoscia(dowod({}, { regime_view: "range" }))).toBeNull();
    expect(rezimZPewnoscia(dowod({ prob_range: 2 }, { regime_view: "range" }))).toBeNull();
  });

  it("analogie: k, wzrosty, spadki i mediana zwrotu prostego", () => {
    const a = analogie(
      dowod(
        { k: 50, n_up: 36 },
        { quantiles: { q05: -0.08, q25: 0, q50: 0.04786149401574969, q75: 0.07, q95: 0.1 } },
      ),
    );
    expect(a).toEqual({
      k: 50,
      wzrosty: 36,
      spadki: 14,
      mediana: expect.closeTo(Math.expm1(0.04786149401574969), 15),
    });
    expect(analogie(dowod({ k: 50, n_up: 60 }))).toBeNull();
    expect(analogie(dowod({ k: 50, n_up: 10 }))?.mediana).toBeNull();
  });
});

import swieceBtc from "../e2e/fixtures/candles-BTC-1d.json";

const ZAMKNIECIA_BTC = (swieceBtc.items as { close: string }[])
  .map((s) => Number(s.close))
  .reverse();
