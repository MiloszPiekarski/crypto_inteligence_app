import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PerspektywaCeny } from "@/components/PerspektywaCeny";
import type { Outlook } from "@/lib/typy";
import { OCENA } from "@/test/dane";

/** S27d (decyzja S47): panel „Co może się stać” z liczbami tylko tam, gdzie test je potwierdził. */
const SPRAWDZONE: NonNullable<Outlook["checked"]> = {
  period_from: "2024-01-01",
  period_to: "2026-12-18",
  cases: 21660,
  days: 1083,
  pairs: 20,
  range_80_coverage: 0.797,
  range_80_bucket_min: 0.7723,
  range_80_bucket_max: 0.8258,
  chance_max_abs_error: 0.0161,
};

function perspektywa(zmiany: Partial<Outlook>): Outlook {
  return {
    asset: OCENA.asset,
    horizon: OCENA.horizon,
    as_of: OCENA.as_of,
    assessment_id: OCENA.assessment_id,
    move_threshold: 0.05,
    range_80: { p_low: 0.1, p_high: 0.9, low: -0.05, mid: 0, high: 0.05 },
    drop: { kind: "value", p: 0.12 },
    rise: { kind: "above", p: 0.1 },
    chances_hidden: null,
    checked: SPRAWDZONE,
    volatility: null,
    note: "",
    disclaimer: "To nie jest porada inwestycyjna.",
    ...zmiany,
  };
}

function pokaz(p: Outlook) {
  render(
    <PerspektywaCeny symbol="BTC" ocena={OCENA} zamkniecie={100} dowody={[]} perspektywa={p} />,
  );
}

describe("perspektywa 24 h (S27d)", () => {
  it("szanse: liczba i granica „ponad 10%”, opis metody z wynikiem testu", () => {
    pokaz(perspektywa({}));
    expect(screen.getByTestId("perspektywa-spadek").textContent).toContain("12%");
    expect(screen.getByTestId("perspektywa-wzrost").textContent).toContain("ponad 10%");
    expect(document.body.textContent).toContain(
      "Sprawdzone na 20 parach w okresie 01.01.2024–18.12.2026: zakres obejmował 79,7% przypadków " +
        "(o każdej godzinie i przy różnych wahaniach 77,2%–82,6%)",
    );
    expect(document.body.textContent).toContain(
      "podane liczby szans myliły się najwyżej o 1,6 pkt",
    );
    expect(screen.queryByTestId("perspektywa-szanse-makro")).toBeNull();
  });

  it("dzień z publikacją FOMC/CPI: bez zakresu i bez szans, z powodem", () => {
    pokaz(perspektywa({ range_80: null, drop: null, rise: null, chances_hidden: "macro" }));
    expect(screen.queryByTestId("perspektywa-zakres")).toBeNull();
    expect(screen.getByTestId("perspektywa-zakres-makro").textContent).toContain(
      "rzadziej niż 8 na 10 przypadków",
    );
    expect(screen.queryByTestId("perspektywa-spadek")).toBeNull();
    expect(screen.getByTestId("perspektywa-szanse-makro").textContent).toContain(
      "publikacja danych FOMC albo CPI",
    );
  });

  it("bez prognozy wahań: bez zakresu i szans, z informacją, czego brakuje", () => {
    pokaz(
      perspektywa({
        range_80: null,
        drop: null,
        rise: null,
        checked: null,
        chances_hidden: "no_range",
      }),
    );
    expect(screen.queryByTestId("perspektywa-zakres")).toBeNull();
    expect(document.body.textContent).toContain("aktualna prognoza wahań agenta Ryzyko");
  });
});
