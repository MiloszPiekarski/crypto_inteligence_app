import { describe, expect, it } from "vitest";
import { odpowiedzBriera, odpowiedzKalibracji } from "@/lib/metody";
import { przewagaPoLudzku } from "@/lib/przewaga";

// Odpowiedzi pod wykresami „Trafność modeli” (poprawki interfejsu 10.12.2026, pkt 9)
describe("odpowiedzKalibracji", () => {
  it("ECE w punktach procentowych i ocena względem progu 0,05 (jak w API)", () => {
    expect(odpowiedzKalibracji("Model ML", 0.0123)).toContain("średnio o 1,2 pkt proc.");
    expect(odpowiedzKalibracji("Model ML", 0.0123)).toContain("dobrą zgodność");
    expect(odpowiedzKalibracji("Model ML", 0.05)).toContain("dobrą zgodność");
    expect(odpowiedzKalibracji("Trend", 0.0712)).toContain("średnio o 7,1 pkt proc.");
    expect(odpowiedzKalibracji("Trend", 0.0712)).toContain("eksperymentalny");
  });
  it("brak ECE: bez liczby", () => {
    expect(odpowiedzKalibracji("Trend", null)).toBe(
      "Za mało prognoz modelu „Trend”, żeby to ocenić.",
    );
  });
});

describe("odpowiedzBriera", () => {
  it("liczy dni z błędem niższym niż zgadywanie; dni bez odniesienia pominięte", () => {
    const punkty = [
      { brier: 0.24, brier_baseline_freq: 0.25 },
      { brier: 0.26, brier_baseline_freq: 0.25 },
      { brier: 0.25, brier_baseline_freq: 0.25 },
      { brier: 0.2, brier_baseline_freq: null },
      { brier: 0.23, brier_baseline_freq: 0.245 },
    ];
    expect(odpowiedzBriera(punkty)).toBe(
      "W 2 z 4 dni model miał mniejszy błąd niż zgadywanie z częstości wzrostów.",
    );
  });
  it("bez żadnego odniesienia", () => {
    expect(odpowiedzBriera([{ brier: 0.2, brier_baseline_freq: null }])).toBe(
      "Dla tych dni nie ma porównania ze zgadywaniem.",
    );
  });
});

describe("przewagaPoLudzku", () => {
  it("te same progi zaokrąglenia co opisPrzewagi", () => {
    expect(przewagaPoLudzku(0.021)).toBe("trafniej o 2,1% niż zgadywanie");
    expect(przewagaPoLudzku(-0.049)).toBe("mniej trafnie o 4,9% niż zgadywanie");
    expect(przewagaPoLudzku(0.0004)).toBe("tak samo jak zgadywanie");
  });
});
