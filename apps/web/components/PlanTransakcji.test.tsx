import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PlanTransakcji } from "@/components/PlanTransakcji";
import btc from "@/e2e/fixtures/signal-BTC.json";
import brak from "@/e2e/fixtures/signal-BTC-brak.json";
import eth from "@/e2e/fixtures/signal-ETH.json";
import type { AssetSignal } from "@/lib/typy";

/** Liczby procentowe w tekście („66%”, „4,0%”) jako ułamki. */
function procenty(tekst: string): number[] {
  return [...tekst.matchAll(/(\d+(?:,\d+)?)%/g)].map(
    (m) => Number((m[1] as string).replace(",", ".")) / 100,
  );
}

describe("PlanTransakcji (E19b, G19b)", () => {
  it("sygnał: wniosek, pewność ≥ 60%, trafność typu, kroki i ilość z kapitału", () => {
    render(
      <PlanTransakcji
        dane={btc as AssetSignal}
        strefa="UTC"
        kapital={{ kapital: 1000, ryzyko: 0.01 }}
      />,
    );
    expect(screen.getByTestId("plan-wniosek").textContent).toContain("Kup BTC");
    const pewnosc = screen.getByTestId("plan-pewnosc").textContent ?? "";
    expect(procenty(pewnosc)[0]).toBeGreaterThanOrEqual(0.6);
    expect(screen.getByTestId("plan-trafnosc").textContent).toContain(
      "W teście poza próbą ten typ: 61% (model obiecywał 66%); na żywo: rozliczone: 1 (za mało",
    );
    expect(screen.getByTestId("plan-trafnosc").textContent).not.toContain("100%"); // 1 z 1 na żywo
    const kroki = screen.getByTestId("plan-kroki").querySelectorAll("li");
    expect(kroki).toHaveLength(6);
    expect(kroki[5]?.textContent).toContain("Ilość przy kapitale 1 000,00 USDT i ryzyku 1,0%");
  });

  it("audyt 19.12.2026 (ustalenie 8): typ testowy oznaczony nad wnioskiem, potwierdzony bez etykiety", () => {
    const d = btc as AssetSignal;
    const { unmount } = render(<PlanTransakcji dane={d} strefa="UTC" kapital={null} />);
    const etykieta = screen.getByTestId("plan-testowy");
    expect(etykieta.textContent).toBe(
      "Typ testowy: przewaga z testu na historii, na żywo jeszcze bez potwierdzenia.",
    );
    // etykieta stoi przed wnioskiem „Kup …”, nie w zwiniętych szczegółach
    expect(
      etykieta.compareDocumentPosition(screen.getByTestId("plan-wniosek")) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(etykieta.closest("details")).toBeNull();
    unmount();
    const signal = d.signal;
    if (!signal) throw new Error("fikstura bez sygnału");
    render(
      <PlanTransakcji
        dane={{ ...d, signal: { ...signal, type_status: "potwierdzony" } }}
        strefa="UTC"
        kapital={null}
      />,
    );
    expect(screen.queryByTestId("plan-testowy")).toBeNull();
  });

  it("brak sygnału: powód z API, bez żadnej liczby pewności", () => {
    render(<PlanTransakcji dane={brak as AssetSignal} strefa="UTC" kapital={null} />);
    expect(screen.getByTestId("plan-brak").textContent).toContain("Brak sygnału dla BTC");
    expect(screen.getByTestId("plan-powod").textContent).toContain(
      (brak as AssetSignal).reason ?? "",
    );
    expect(screen.queryByTestId("plan-pewnosc")).toBeNull();
  });

  it("brak sygnału z ostatnim zamkniętym: wynik po kosztach, bez pewności", () => {
    render(<PlanTransakcji dane={eth as AssetSignal} strefa="UTC" kapital={null} />);
    expect(screen.getByTestId("plan-ostatni").textContent).toContain("zamknięty na stopie");
    expect(screen.queryByTestId("plan-pewnosc")).toBeNull();
  });
});
