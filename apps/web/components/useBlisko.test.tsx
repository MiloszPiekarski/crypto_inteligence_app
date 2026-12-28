import { act, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MARGINES_BLISKO, useBlisko } from "@/components/useBlisko";

// Atrapa IntersectionObservera: test sam decyduje, kiedy element „zbliża się” do widoku.
type Wywolanie = (wpisy: Array<{ isIntersecting: boolean }>) => void;
const obserwatory: Array<{
  zwrot: Wywolanie;
  opcje?: IntersectionObserverInit;
  rozlaczony: boolean;
}> = [];
class AtrapaObserwatora {
  private wpis: (typeof obserwatory)[number];
  constructor(zwrot: Wywolanie, opcje?: IntersectionObserverInit) {
    this.wpis = { zwrot, opcje, rozlaczony: false };
    obserwatory.push(this.wpis);
  }
  observe() {}
  disconnect() {
    this.wpis.rozlaczony = true;
  }
}

function Proba() {
  const ref = useRef<HTMLDivElement>(null);
  const blisko = useBlisko(ref);
  return (
    <div ref={ref} data-testid="cel">
      {blisko ? "tak" : "nie"}
    </div>
  );
}

afterEach(() => {
  obserwatory.length = 0;
  vi.unstubAllGlobals();
});

describe("useBlisko (wykresy startują przy zbliżeniu do widoku)", () => {
  it("false do pierwszego przecięcia, potem true na stałe i obserwator rozłączony", () => {
    vi.stubGlobal("IntersectionObserver", AtrapaObserwatora);
    render(<Proba />);
    expect(screen.getByTestId("cel").textContent).toBe("nie");
    expect(obserwatory).toHaveLength(1);
    expect(obserwatory[0]?.opcje?.rootMargin).toBe(MARGINES_BLISKO);
    act(() => obserwatory[0]?.zwrot([{ isIntersecting: false }]));
    expect(screen.getByTestId("cel").textContent).toBe("nie");
    act(() => obserwatory[0]?.zwrot([{ isIntersecting: true }]));
    expect(screen.getByTestId("cel").textContent).toBe("tak");
    expect(obserwatory[0]?.rozlaczony).toBe(true);
    // po zbliżeniu nie powstaje nowy obserwator (wykres nie znika po przewinięciu dalej)
    expect(obserwatory).toHaveLength(1);
  });

  it("bez IntersectionObservera (stara przeglądarka) wykres startuje od razu", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    // `"IntersectionObserver" in window` musi być fałszem: usuwamy własność
    const okno = window as unknown as Record<string, unknown>;
    delete okno.IntersectionObserver;
    render(<Proba />);
    expect(screen.getByTestId("cel").textContent).toBe("tak");
  });
});
