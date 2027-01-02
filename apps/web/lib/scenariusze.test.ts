import { describe, expect, it } from "vitest";
import { opisaneFakty } from "@/lib/fakty";
import {
  analogie,
  rezimRozpoznany,
  ryzykoKwotowo,
  strataNaKapitale,
  udzialWzrostow,
  zakresCeny,
} from "@/lib/scenariusze";
import { BEZ_POTWIERDZONEJ_PRZEWAGI } from "@/lib/sygnaly";
import type { Evidence } from "@/lib/typy";

const dowod = (facts: Record<string, unknown>, extra: Partial<Evidence> = {}) =>
  ({ facts, quantiles: null, regime_view: null, ...extra }) as unknown as Evidence;

// Zakres 80%, szanse ruchu i wahania liczy API (`services/platform/tests/api/test_api_outlook.py`
// z wartościami referencyjnymi); tu tylko przeliczenie zwrotu logarytmicznego na cenę.
describe("zakres ceny 8 na 10 z liczb API", () => {
  it("cena = zamknięcie · e^x (atrapa BTC, e2e/fixtures/outlook-BTC.json)", () => {
    const z = zakresCeny(45491.5, {
      p_low: 0.1,
      p_high: 0.9,
      low: -0.08591117667091579,
      mid: -0.0014404162055823163,
      high: 0.08685163928510901,
    });
    // numpy: 45491.5 · exp(x)
    expect(z?.od).toBeCloseTo(41746.44586317433, 6);
    expect(z?.srodek).toBeCloseTo(45426.02047638863, 6);
    expect(z?.do).toBeCloseTo(49619.16422461909, 6);
  });

  it("brak ceny: brak zakresu zamiast liczb", () => {
    expect(zakresCeny(0, { p_low: 0.1, p_high: 0.9, low: -0.1, mid: 0, high: 0.1 })).toBeNull();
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

  it("stan rynku bez liczby pewności (prawdopodobieństwo HMM nieskalibrowane)", () => {
    // audyt 19.12.2026 (C2): bez liczby, bo prawdopodobieństwo stanu HMM nie jest skalibrowane
    const r = rezimRozpoznany(
      dowod({ prob_high_volatility: 0.95, prob_crisis: 0.05 }, { regime_view: "high_volatility" }),
    );
    expect(r).toEqual({ rezim: "high_volatility" });
    expect(rezimRozpoznany(dowod({}, { regime_view: null }))).toBeNull();
    expect(rezimRozpoznany(undefined)).toBeNull();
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
      // 37/52 = 71%, ale agent Historyczny bez potwierdzonej przewagi (recenzja S26, B1)
      przewaga: false,
    });
    expect(analogie(dowod({ k: 50, n_up: 60 }))).toBeNull();
    expect(analogie(dowod({ k: 50, n_up: 10 }))?.mediana).toBeNull();
  });

  it("analogie bliżej 50%: bez przewagi, jak próg 60% (audyt W3)", () => {
    expect(udzialWzrostow(11, 20)).toBeCloseTo(12 / 22, 12);
    expect(analogie(dowod({ k: 20, n_up: 11 }))?.przewaga).toBe(false); // 55%
    // recenzja S26, B1: agent Historyczny bez potwierdzonej przewagi, więc także 18% bez liczby
    expect(analogie(dowod({ k: 20, n_up: 3 }))?.przewaga).toBe(false);
  });

  it("fakty: liczba wzrostów ukryta przy częstości bliżej 50% (audyt W3)", () => {
    const glowne = (f: Record<string, number | string>) =>
      Object.fromEntries(
        opisaneFakty(f, undefined, "historical").glowne.map((x) => [x.klucz, x.wartosc]),
      );
    // recenzja S26, W3: licznik tylko dla agenta z potwierdzoną przewagą (dziś żaden)
    expect(glowne({ k: 20, n_up: 11 }).n_up).toBe(BEZ_POTWIERDZONEJ_PRZEWAGI);
    // recenzja E12-2, B1 i W1: próba `k` ukryta razem z licznikiem, jak w trybie zaawansowanym
    expect(glowne({ k: 20, n_up: 11 }).k).toBe(BEZ_POTWIERDZONEJ_PRZEWAGI);
    expect(glowne({ k: 20, n_up: 16 }).n_up).toBe(BEZ_POTWIERDZONEJ_PRZEWAGI);
    expect(glowne({ n_up: 16 }).n_up).toBe(BEZ_POTWIERDZONEJ_PRZEWAGI);
  });
});
