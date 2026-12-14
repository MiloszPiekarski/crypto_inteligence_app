import { describe, expect, it } from "vitest";
import przyszlosc from "@/e2e/fixtures/future-BTC-24h.json";
import sygnal from "@/e2e/fixtures/signal-BTC.json";
import {
  czynnosc,
  kapitalZCiasteczka,
  krokiPlanu,
  kupITrzymaj,
  najgorszeWejscie,
  szansaDotkniecia,
  szansaSlowami,
  wielkoscPozycji,
  wynikProcent,
  zmianaDo,
} from "@/lib/sygnaly";
import type { TouchChance, TradeSignal } from "@/lib/typy";

const s = sygnal.signal as TradeSignal;
const SIATKA: TouchChance[] = [
  { move: 0.01, down: 0.6, up: 0.62 },
  { move: 0.02, down: 0.3, up: 0.33 },
  { move: 0.05, down: 0.05, up: 0.06 },
];

describe("sygnały w panelu", () => {
  it("wielkość pozycji jak position_size w silniku (ręczne przeliczenie)", () => {
    // 10 000 · 1% / (100 − 95 + 100 · 0,003) = 100 / 5,3; strata na stopie z kosztami = 100
    expect(wielkoscPozycji(10_000, 0.01, 100, 95)).toBeCloseTo(100 / 5.3, 12);
    // stop bardzo blisko: ryzyko dałoby 1000 sztuk, ale bez dźwigni najwyżej 100
    expect(wielkoscPozycji(10_000, 0.01, 100, 99.9)).toBeCloseTo(100, 12);
    expect(wielkoscPozycji(10_000, 0.01, 100, 100)).toBeNull();
    expect(wielkoscPozycji(0, 0.01, 100, 95)).toBeNull();
    expect(wielkoscPozycji(10_000, 2, 100, 95)).toBeNull();
  });

  it("kroki planu z liczbami z API, ilość z kapitału", () => {
    const kroki = krokiPlanu(s, "UTC", { kapital: 10_000, ryzyko: 0.01 });
    expect(kroki[0]).toContain("BTC/USDT");
    expect(kroki[1]).toContain("kupna z limitem");
    expect(kroki.join(" ")).toContain("Zamknij pozycję najpóźniej");
    const q = wielkoscPozycji(10_000, 0.01, najgorszeWejscie(s), s.stop) as number;
    expect(kroki.at(-1)).toContain(String(Number(q.toPrecision(6))).replace(".", ","));
    expect(krokiPlanu(s, "UTC", null)).toHaveLength(5);
    expect(krokiPlanu({ ...s, side: "short" }, "UTC", null)[1]).toContain("Jeśli masz BTC");
    expect(czynnosc("long")).toBe("Kup");
    expect(czynnosc("short")).toBe("Sprzedaj");
    // short: najgorsze wejście to dolna granica strefy (cena decyzji), najbliżej stopu
    const krotki = { ...s, side: "short" as const, stop: s.price * 1.04 };
    expect(najgorszeWejscie(krotki)).toBe(s.entry_low);
  });

  it("pewność sygnału z atrapy nie jest w okolicy 50% (warunek właściciela)", () => {
    expect(s.confidence).toBeGreaterThanOrEqual(0.6);
    expect(s.expected_net).toBeGreaterThan(0);
  });

  it("szansa dotknięcia: interpolacja w siatce i granice poza nią", () => {
    expect(szansaDotkniecia(SIATKA, 0.015, "down")).toEqual({ rodzaj: "wartosc", p: 0.45 });
    expect(szansaDotkniecia(SIATKA, 0.02, "up")).toEqual({ rodzaj: "wartosc", p: 0.33 });
    expect(szansaDotkniecia(SIATKA, 0.005, "down")).toEqual({ rodzaj: "ponad", p: 0.6 });
    expect(szansaDotkniecia(SIATKA, 0.2, "down")).toEqual({ rodzaj: "ponizej", p: 0.05 });
    expect(szansaDotkniecia(SIATKA, 0, "down")).toBeNull();
    expect(szansaSlowami({ rodzaj: "wartosc", p: 0.346 })).toBe("około 35%");
    expect(szansaSlowami({ rodzaj: "ponad", p: 0.6 })).toBe("co najmniej 60%");
    expect(szansaSlowami({ rodzaj: "ponizej", p: 0.05 })).toBe("najwyżej 5%");
  });

  it("siatka z API maleje z odległością (atrapa z prawdziwej symulacji)", () => {
    const t = przyszlosc.touch as TouchChance[];
    for (let i = 1; i < t.length; i++) {
      expect((t[i] as TouchChance).down).toBeLessThanOrEqual((t[i - 1] as TouchChance).down);
    }
  });

  it("procenty i ciasteczko kapitału", () => {
    expect(zmianaDo(100, 105)).toBeCloseTo(0.05, 12);
    expect(wynikProcent(Math.log(1.1))).toBeCloseTo(0.1, 12);
    expect(kapitalZCiasteczka("5000:0.02")).toEqual({ kapital: 5000, ryzyko: 0.02 });
    expect(kapitalZCiasteczka("5000:0.5")).toBeNull();
    expect(kapitalZCiasteczka("-1:0.01")).toBeNull();
    expect(kapitalZCiasteczka("abc")).toBeNull();
    expect(kapitalZCiasteczka(undefined)).toBeNull();
  });

  it("kup i trzymaj od chwili pierwszego sygnału (ręczne przeliczenie)", () => {
    const sw = [
      { ts: "2026-12-01T00:00:00Z", close: "100" },
      { ts: "2026-12-02T00:00:00Z", close: "110" },
      { ts: "2026-12-03T00:00:00Z", close: "90" },
    ];
    expect(kupITrzymaj(sw, Date.parse("2026-12-02T12:00:00Z"), 121)).toBeCloseTo(0.1, 12);
    expect(kupITrzymaj([...sw].reverse(), Date.parse("2026-12-03T00:00:00Z"), 99)).toBeCloseTo(
      0.1,
      12,
    );
    expect(kupITrzymaj(sw, Date.parse("2026-11-30T00:00:00Z"), 121)).toBeNull();
  });
});
