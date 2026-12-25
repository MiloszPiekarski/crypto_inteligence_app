import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  nazwaZlecenia,
  podsumowanieKonta,
  pozycjaKonta,
  WidokKonta,
} from "@/components/konto/KontoPapierowe";
import type { PaperAccount } from "@/lib/typy";

vi.mock("@/app/konto/strategie-akcje", () => ({ stanKontaPapierowego: vi.fn() }));

const zlecenie = (godzina: number): PaperAccount["orders"][number] => ({
  ts: new Date(Date.UTC(2026, 11, 5, godzina)).toISOString(),
  action: godzina % 2 === 0 ? "buy" : "sell",
  opens: godzina % 2 === 0,
  quantity: 0.1,
  price: 100_000 + godzina,
  fill: 100_000 + godzina,
  reason: godzina % 2 === 0 ? "entry" : "stop_loss",
});

const KONTO = {
  asset: { id: "a", symbol: "BTC", name: "Bitcoin" },
  quote: "USDT",
  until: "2026-12-06T11:00:00Z",
  initial_capital: 10_000,
  equity: 9_900,
  equity_double_costs: 9_800,
  position: -0.25,
  orders: Array.from({ length: 12 }, (_, i) => zlecenie(i)),
  orders_total: 512,
  ended: false,
  notes: ["Pozycje krótkie bez fundingu."],
  pending: [{ ...zlecenie(12), quantity: null, price: null, fill: null }],
} as unknown as PaperAccount;

describe("konto papierowe", () => {
  it("mówi wynik po kosztach i przy podwojonych kosztach, stratę też", () => {
    expect(podsumowanieKonta(KONTO)).toMatch(/9.?900.*USDT \(−1,0%\).*podwojonych.*\(−2,0%\)/);
    expect(podsumowanieKonta({ ...KONTO, equity: 10_120 })).toContain("(+1,2%)");
  });

  it("odróżnia pozycję na wzrost, na spadek i jej brak", () => {
    expect(pozycjaKonta(KONTO)).toBe("Pozycja: 0,250000 BTC, na spadek.");
    expect(pozycjaKonta({ ...KONTO, position: 1 })).toContain("na wzrost");
    expect(pozycjaKonta({ ...KONTO, position: 0 })).toContain("brak");
  });

  it("nazywa zlecenia: krótka pozycja otwiera się sprzedażą", () => {
    expect(nazwaZlecenia({ ...zlecenie(0), action: "sell" })).toBe("Sprzedaż: otwarcie pozycji");
    expect(nazwaZlecenia(zlecenie(1))).toBe("Sprzedaż: SL");
  });

  it("pokazuje 10 ostatnich zleceń od najnowszego i oczekujące bez ceny", () => {
    render(<WidokKonta konto={KONTO} strefa="UTC" />);
    const wiersze = screen.getAllByRole("row");
    expect(wiersze).toHaveLength(11);
    expect(wiersze[1]?.textContent).toMatch(/100.?011/);
    expect(screen.getByText(/Teraz: Kupno: otwarcie pozycji/).textContent).toContain(
      "Cena pojawi się po zamknięciu godziny",
    );
    expect(screen.getByText(/Zleceń od początku: 512/)).toBeTruthy();
    expect(screen.getByText(/Pozycje krótkie bez fundingu/)).toBeTruthy();
    expect(screen.queryByText(/Konto zakończone/)).toBeNull();
  });

  it("mówi, że konto się zakończyło", () => {
    render(<WidokKonta konto={{ ...KONTO, ended: true, pending: [] }} strefa="UTC" />);
    expect(screen.getByText(/Konto zakończone/)).toBeTruthy();
  });
});
