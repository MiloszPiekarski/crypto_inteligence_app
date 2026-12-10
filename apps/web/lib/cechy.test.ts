import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { CECHY, nazwaCechy, podsumowanieShap, punktyProcentowe, wartoscCechy } from "@/lib/cechy";

const DEFINICJE = readFileSync(
  path.resolve(__dirname, "../../../services/platform/src/goatcash/features/_impl/definitions.py"),
  "utf8",
);
const NAZWY = [...DEFINICJE.matchAll(/_f\(\s*"([a-z0-9_]+)"/g)].map((m) => m[1]);

const logistyczna = (x: number) => 1 / (1 + Math.exp(-x));
const logit = (p: number) => Math.log(p / (1 - p));

describe("słownik cech po ludzku", () => {
  it("zna każdą cechę zbioru fs-1p (19 cech z definitions.py)", () => {
    expect(NAZWY).toHaveLength(19);
    for (const n of NAZWY) expect(CECHY, `brak opisu cechy ${n}`).toHaveProperty(n as string);
  });

  it("nazwy bez wzorów i nawiasów z symbolami matematycznymi", () => {
    for (const [klucz, o] of Object.entries(CECHY)) {
      expect(o.nazwa, klucz).not.toMatch(/[_^/{}=]|ln\(|sqrt|c_t/);
      expect(o.objasnienie, klucz).toMatch(/\.$/);
    }
  });

  it("wartości w zrozumiałej formie", () => {
    expect(wartoscCechy("ret_log_24h", Math.log(1.0213))).toBe("+2,1%");
    expect(wartoscCechy("rsi_14", 58.42)).toBe("58 z 100 (średnia)");
    expect(wartoscCechy("adx_14", 51.4)).toBe("51 z 100 (trend wyraźny)");
    expect(wartoscCechy("corr_btc_168h", 1)).toBe("1,00 (silne)");
    expect(wartoscCechy("bb_pctb_20", 0.781)).toBe("78,1% (w środku)");
    expect(wartoscCechy("rsi_14", null)).toBe("brak danych");
    expect(wartoscCechy("nieznana", 0.12345)).toBe("0,1235");
    expect(nazwaCechy("nieznana", "opis z API")).toBe("opis z API");
  });
});

describe("udział w logicie → punkty procentowe szansy wzrostu", () => {
  it("Δp ≈ p(1 − p) · udział (wzór)", () => {
    expect(punktyProcentowe(0.1324, 0.6)).toBeCloseTo(100 * 0.24 * 0.1324, 12);
    expect(punktyProcentowe(0, 0.6)).toBe(0);
  });

  it("dla małych udziałów zgodne z dokładnym przesunięciem funkcji logistycznej (właściwość)", () => {
    for (const p of [0.2, 0.35, 0.5, 0.6, 0.8]) {
      for (const u of [-0.05, -0.01, 0.01, 0.05]) {
        const dokladnie = 100 * (logistyczna(logit(p) + u) - p);
        const przyblizenie = punktyProcentowe(u, p);
        expect(Math.abs(przyblizenie - dokladnie)).toBeLessThan(0.05);
        expect(Math.sign(przyblizenie)).toBe(Math.sign(dokladnie));
      }
    }
  });

  it("p poza (0; 1) albo NaN: brak liczby", () => {
    expect(punktyProcentowe(0.1, 0)).toBeNaN();
    expect(punktyProcentowe(0.1, 1)).toBeNaN();
    expect(punktyProcentowe(Number.NaN, 0.5)).toBeNaN();
  });
});

describe("podsumowanie słowami", () => {
  it("najmocniejsza cecha, potem podnoszące i obniżające", () => {
    const z = podsumowanieShap([
      { feature: "ret_log_24h", contribution: 0.1324, value: 0.02 },
      { feature: "vol_realized_24h", contribution: -0.0981, value: 0.03 },
      { feature: "rsi_14", contribution: 0.0617, value: 58 },
      { feature: "ema_50_slope_24h", contribution: 0.0402, value: 0.003 },
    ]);
    expect(z).toEqual([
      "Najmocniej na wynik modelu wpływa cecha „Zmiana ceny w 24 h”: podnosi szansę wzrostu.",
      "Szansę wzrostu podnoszą też „Siła ostatnich wzrostów (RSI)” i „Kierunek średniej z 50 godzin”.",
      "Obniża ją „Wahania ceny w ostatniej dobie”.",
    ]);
  });

  it("puste udziały: bez zdań", () => {
    expect(podsumowanieShap([])).toEqual([]);
  });
});
