import { describe, expect, it } from "vitest";
import tygodnie from "@/e2e/fixtures/brain-week.json";
import {
  adresTygodnia,
  odczytajTydzien,
  opisTransakcji,
  opisWlasciciela,
  zakresTygodnia,
} from "@/lib/tydzien";
import type { BrainWeek } from "@/lib/typy";

const ten = tygodnie["0"] as BrainWeek;
const poprzedni = tygodnie["1"] as BrainWeek;

describe("adres raportu", () => {
  it.each([
    [undefined, null],
    ["", null],
    ["0", 0],
    [" 3 ", 3],
    [["2", "5"], 2],
    ["520", 520],
    ["521", null],
    ["-1", null],
    ["1.5", null],
    ["1e2", null],
  ])("%s → %s", (w, n) => expect(odczytajTydzien(w as string | undefined)).toBe(n));

  it("sam się odczytuje", () => {
    const q = new URL(adresTygodnia(7), "http://x").searchParams.get("tydzien");
    expect(odczytajTydzien(q ?? undefined)).toBe(7);
  });
});

describe("zapis", () => {
  it("tydzień od poniedziałku do niedzieli, bez następnego poniedziałku", () => {
    expect(zakresTygodnia({ from_ms: Date.UTC(2026, 11, 21), to_ms: Date.UTC(2026, 11, 28) })).toBe(
      "21.12.2026 – 27.12.2026 (UTC)",
    );
    expect(poprzedni.to_ms).toBe(ten.from_ms);
  });

  it("polecenia właściciela i najlepsza transakcja zwykłymi słowami", () => {
    expect(opisWlasciciela([])).toBeNull();
    expect(opisWlasciciela(ten.owner)).toBe("Twoje polecenia: zatrzymania 1.");
    expect(poprzedni.best && opisTransakcji(poprzedni.best)).toBe(
      "ETH na wzrost, wybicie (koniec: cel)",
    );
  });
});
