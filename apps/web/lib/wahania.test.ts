import { describe, expect, it } from "vitest";
import type { VolatilityForecast } from "@/lib/typy";
import { NIE_KIERUNEK, wahaniaSlowami } from "@/lib/wahania";

const baza: VolatilityForecast = {
  asset: "BTC",
  state: "prognoza",
  target_day: "2026-12-06",
  made_at: "2026-12-06T00:05:00Z",
  side: "spokojniej",
  range_yesterday: 0.112,
  effect_median_ratio: 0.6333,
  test: { period_from: "2024-01-01", period_to: "2026-12-17", n: 249, accuracy: 0.8233 },
  live: { days: 0, statements: 0, hits: 0, status: "testowy", reason: null },
  model_version: "s27b-20806",
  disclaimer: "To nie jest porada inwestycyjna.",
};

describe("prognoza wahań słowami (S27b, decyzja S47)", () => {
  it("twierdzenie z dniem, wczorajszym zakresem, wielkością efektu i wynikiem testu", () => {
    const [glowne, test] = wahaniaSlowami(baza, "BTC");
    expect(glowne).toBe(
      "Dziś (06.12.2026, dzień UTC, decyzja o 00:05 UTC) ceny BTC będą prawdopodobnie wahać " +
        "się mniej niż wczoraj. Wczoraj od najniższej do najwyższej ceny: 11,9%. W teście zakres " +
        "dnia wynosił wtedy typowo 0,63× wczorajszego (wszystkie pary).",
    );
    expect(test).toContain("takie twierdzenie dla BTC trafiało w 82,3% przypadków (n = 249)");
    expect(test).toContain("Na żywo: jeszcze bez rozliczonych dni.");
    expect(test).toContain("Status: testowy");
    expect(glowne).not.toMatch(/pewnoś/);
  });

  it("„burzliwiej” i wynik na żywo", () => {
    const [glowne, test] = wahaniaSlowami(
      {
        ...baza,
        side: "burzliwiej",
        live: { days: 12, statements: 90, hits: 74, status: "testowy", reason: null },
      },
      "ETH",
    );
    expect(glowne).toContain("ceny ETH będą prawdopodobnie wahać się bardziej niż wczoraj");
    expect(test).toContain("Na żywo (wszystkie pary): 74 z 90 w 12 dniach.");
  });

  it("bez prognozy: powód bez liczby", () => {
    for (const [state, tekst] of [
      ["abstencja", "model nie widzi wyraźnej zmiany"],
      ["para_bez_zaliczenia", "nie przeszło preregistrowanego testu"],
      ["brak_decyzji", "do 00:15 UTC"],
      ["model_nieaktualny", "wymaga ponownego dopasowania"],
      ["wylaczona", "wyłączona przez strażnika"],
    ] as const) {
      const t = wahaniaSlowami({ ...baza, state, side: null, test: null }, "BTC");
      expect(t[0]).toContain(tekst);
      expect(t.join(" ")).not.toMatch(/\d+,\d%/);
    }
    const wyl = wahaniaSlowami(
      {
        ...baza,
        state: "wylaczona",
        side: null,
        live: { ...baza.live, status: "wyłączony", reason: "trafność na żywo poniżej 72%" },
      },
      "BTC",
    );
    expect(wyl[1]).toBe("Powód: trafność na żywo poniżej 72%.");
  });

  it("zawsze z dopiskiem, że to nie kierunek", () => {
    expect(NIE_KIERUNEK).toContain("nie kierunku");
  });
});
