import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  type Dowod,
  NAZWY_FLAG,
  odczytajDowod,
  opisPowiazan,
  poprawnyMint,
  skrotAdresu,
  spadek,
  sposobOtrzymania,
  stanBledu,
  swiezosc,
  udzial,
  wniosek,
} from "@/lib/skaner";

const KASETY = path.join(__dirname, "..", "e2e", "fixtures");
function dowod(n: string, zmiany: Record<string, unknown> = {}): Dowod {
  const d = odczytajDowod({ ...kaseta(n).evidence, ...zmiany });
  if (d === null) throw new Error(`kaseta ${n}: dowód bez kształtu schematu`);
  return d;
}

const kaseta = (n: string) =>
  JSON.parse(readFileSync(path.join(KASETY, `${n}.json`), "utf8")) as {
    evidence: Record<string, unknown>;
  };

describe("skaner Solana: odczyt dowodu i wniosek", () => {
  it("pełny skan z kasety API: ocena, przedział, nieskalibrowane wagi", () => {
    const d = dowod("onchain-token");
    expect(d.ocena).toBe(35);
    expect(d.przedzial).toBe("średnie");
    expect(d.skalibrowany).toBe(false);
    expect(wniosek(d)).toBe("Ocena ryzyka tego tokenu: 35/100, ryzyko średnie.");
  });

  it("skan niepełny: „co najmniej”, nigdy niskie ryzyko", () => {
    const d = dowod("onchain-token-niepelny");
    expect(d.pelny).toBe(false);
    expect(wniosek(d)).toContain("Skan niepełny: ocena ryzyka co najmniej 58/100");
    expect(wniosek(d)).not.toContain("niskie");
    expect(d.powodyNiepelnego.length).toBeGreaterThan(0);
  });

  it("niespójny dowód (niepełny, a przedział „niskie”) jest odrzucony", () => {
    const e = { ...kaseta("onchain-token").evidence, complete: false, band: "niskie" };
    expect(odczytajDowod(e)).toBeNull();
    expect(odczytajDowod({ ...e, risk_score: 101 })).toBeNull();
    expect(odczytajDowod({})).toBeNull();
  });

  it("tekst strony nie nazywa oceny pewnością", () => {
    const d = dowod("onchain-token");
    expect(wniosek(d).toLowerCase()).not.toContain("pewno");
  });
});

describe("skaner Solana: formatowanie", () => {
  it("adres mintu jak wzorzec ścieżki API", () => {
    expect(poprawnyMint("FCXvQNids5C3NPSChsP8xaLVV78uXoHtsciGmdZ28SiW")).toBe(true);
    expect(poprawnyMint("0OIl")).toBe(false);
    expect(poprawnyMint("x".repeat(45))).toBe(false);
  });

  it("liczby, znaki i opisy", () => {
    expect(udzial(0.06)).toBe("6,0%");
    expect(spadek(0.1736)).toBe("▼ 17,4%");
    expect(spadek(null)).toContain("nie policzono");
    expect(opisPowiazan(["same_tx", "common_funder"])).toBe(
      "zakup w jednej transakcji, wspólne źródło SOL",
    );
    expect(opisPowiazan([])).toBe("pojedynczy portfel");
    expect(sposobOtrzymania("transfer")).toBe("transfer");
    expect(sposobOtrzymania(null)).toBe("nie sprawdzono");
    expect(swiezosc(true)).toBe("tak");
    expect(swiezosc(null)).toBe("nie sprawdzono");
    expect(skrotAdresu("FCXvQNids5C3NPSChsP8xaLVV78uXoHtsciGmdZ28SiW")).toBe("FCXv…8SiW");
    expect(Object.keys(NAZWY_FLAG)).toHaveLength(4);
  });

  it("stan strony z kodu błędu", () => {
    expect([401, 503, 429, 422, 500, 0].map(stanBledu)).toEqual([
      "niezalogowany",
      "brak-klucza",
      "limit",
      "zly-adres",
      "blad",
      "blad",
    ]);
  });
});

describe("skaner Solana: limit dzienny", () => {
  it("czas do kolejnego skanu", async () => {
    const { opisLimitu } = await import("@/lib/skaner");
    expect(opisLimitu(3600)).toContain("za 1 h");
    expect(opisLimitu(90)).toContain("za 2 min");
    expect(opisLimitu(undefined)).toContain("jutro");
  });
});

describe("skaner Solana: odmiana", () => {
  it("portfel, portfele, portfeli", async () => {
    const { portfele } = await import("@/lib/skaner");
    expect([1, 2, 4, 5, 12, 22, 25].map(portfele)).toEqual([
      "1 portfel",
      "2 portfele",
      "4 portfele",
      "5 portfeli",
      "12 portfeli",
      "22 portfele",
      "25 portfeli",
    ]);
    const { portfeleTrzymaja } = await import("@/lib/skaner");
    expect(portfeleTrzymaja(3)).toBe("3 portfele trzymają");
    expect(portfeleTrzymaja(5)).toBe("5 portfeli trzyma");
  });
});
