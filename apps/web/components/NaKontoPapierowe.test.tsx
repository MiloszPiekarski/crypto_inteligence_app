import { expect, it, vi } from "vitest";
import { zadanieTestu } from "@/components/NaKontoPapierowe";
import type { Backtest } from "@/lib/typy";

vi.mock("@/app/laboratorium/actions", () => ({ wlaczNaKoncie: vi.fn() }));

it("na konto idzie dokładnie konfiguracja wyniku: żaden blok nie ginie", () => {
  const blok = (nazwa: string) => ({ znacznik: nazwa });
  const wynik = {
    asset: { id: "aktywo", symbol: "BTC", name: "Bitcoin" },
    start: "2026-01-01T00:00:00Z",
    end: "2026-02-01T00:00:00Z",
    initial_capital: 5000,
    strategy: blok("strategia"),
    costs: blok("koszty"),
    exits: blok("wyjścia"),
    sizing: blok("wielkość"),
    limits: blok("limity"),
    notes: ["uwaga"],
  } as unknown as Backtest;
  expect(zadanieTestu(wynik)).toEqual({
    asset_id: "aktywo",
    start: "2026-01-01T00:00:00Z",
    end: "2026-02-01T00:00:00Z",
    initial_capital: 5000,
    strategy: blok("strategia"),
    costs: blok("koszty"),
    exits: blok("wyjścia"),
    sizing: blok("wielkość"),
    limits: blok("limity"),
  });
});
