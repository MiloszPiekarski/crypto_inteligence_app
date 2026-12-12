import { describe, expect, it } from "vitest";
import {
  paryKarty,
  RYNKI,
  ruchyRynku,
  rynkiStrony,
  type Wiersz,
  zakladkaRynkow,
} from "@/lib/przeglad";
import type { RiskLevel } from "@/lib/typy";

function para(
  symbol: string,
  zmiana: number | null,
  ryzyko: RiskLevel | null = null,
  wyszarzony = false,
): Wiersz {
  return {
    id: symbol.toLowerCase(),
    symbol,
    nazwa: symbol,
    cena: "1",
    ts: "2026-12-11T14:00:00Z",
    zmiana,
    wolumen: null,
    dq: wyszarzony ? "stale" : "ok",
    wyszarzony,
    ocena:
      ryzyko === null
        ? null
        : { pUp: 0.5, kierunek: null, ryzyko, rezim: null, asOf: "2026-12-11T14:00:00Z" },
    ocenaWygasla: null,
  };
}

const symbole = (w: Wiersz[]) => w.map((x) => x.symbol);

describe("ruchy rynku na stronie głównej", () => {
  const W = [
    para("BTC", -0.031, "podwyższone"),
    para("ETH", 0.052, "wysokie"),
    para("SOL", 0.12, "niskie"),
    para("XRP", -0.08, "wysokie"),
    para("DOGE", 0.00004, "wysokie"), // ±0,00% po zaokrągleniu: ani wzrost, ani spadek
    para("ADA", null, "podwyższone"),
    para("TRX", 0.3, "wysokie", true), // nieaktualne dane: pominięta wszędzie
    para("LTC", -0.0001),
  ];

  it("wzrosty malejąco, spadki od największego, bez zera po zaokrągleniu i nieaktualnych", () => {
    const r = ruchyRynku(W, 3);
    expect(symbole(r.wzrosty)).toEqual(["SOL", "ETH"]);
    expect(symbole(r.spadki)).toEqual(["XRP", "BTC", "LTC"]);
  });

  it("ryzyko: wysokie przed podwyższonym, remis w kolejności z API, bez niskiego i bez oceny", () => {
    expect(symbole(ruchyRynku(W, 10).ryzyko)).toEqual(["ETH", "XRP", "DOGE", "BTC", "ADA"]);
    expect(symbole(ruchyRynku(W, 2).ryzyko)).toEqual(["ETH", "XRP"]);
  });

  it("limit n i puste listy, gdy nic nie rośnie", () => {
    const spadek = [para("A", -0.01), para("B", -0.02), para("C", -0.03)];
    const r = ruchyRynku(spadek, 2);
    expect(r.wzrosty).toEqual([]);
    expect(symbole(r.spadki)).toEqual(["C", "B"]);
    expect(r.ryzyko).toEqual([]);
  });

  it("nie zmienia kolejności wejścia (tabela przeglądu używa tych samych wierszy)", () => {
    const kopia = symbole(W);
    ruchyRynku(W, 3);
    expect(symbole(W)).toEqual(kopia);
  });
});

describe("pary karty „Rynek teraz”", () => {
  it("najpierw znane pary w stałej kolejności, potem reszta z API, najwyżej n", () => {
    const w = ["AAVE", "ADA", "ETH", "BTC", "XRP", "APT"].map((s) => para(s, 0.01));
    expect(symbole(paryKarty(w, 5))).toEqual(["BTC", "ETH", "XRP", "AAVE", "ADA"]);
    expect(symbole(paryKarty(w, 2))).toEqual(["BTC", "ETH"]);
    expect(paryKarty([], 5)).toEqual([]);
  });
});

describe("tabela „Odkryj rynki” (fala 4)", () => {
  const W = [
    para("ADA", 0.01, "niskie"),
    para("BTC", -0.031, "podwyższone"),
    para("ETH", 0.052, "wysokie"),
    para("XRP", -0.08, "wysokie"),
    para("TRX", 0.3, "wysokie", true),
  ];

  it("zakładka z adresu: znana wprost, nieznana, pusta albo podana kilka razy to popularne", () => {
    for (const r of RYNKI) expect(zakladkaRynkow(r.id)).toBe(r.id);
    expect(zakladkaRynkow(undefined)).toBe("popularne");
    expect(zakladkaRynkow("")).toBe("popularne");
    expect(zakladkaRynkow("RYZYKO")).toBe("popularne");
    expect(zakladkaRynkow(["rosna", "spadaja"])).toBe("popularne");
  });

  it("każda zakładka to dokładnie odpowiadająca jej lista (popularne jak karta, reszta jak ruchy)", () => {
    expect(symbole(rynkiStrony(W, "popularne", 10))).toEqual(symbole(paryKarty(W, 10)));
    expect(symbole(rynkiStrony(W, "popularne", 10)).slice(0, 3)).toEqual(["BTC", "ETH", "XRP"]);
    expect(symbole(rynkiStrony(W, "rosna", 10))).toEqual(["ETH", "ADA"]);
    expect(symbole(rynkiStrony(W, "spadaja", 10))).toEqual(["XRP", "BTC"]);
    expect(symbole(rynkiStrony(W, "ryzyko", 10))).toEqual(["ETH", "XRP", "BTC"]);
    expect(rynkiStrony(W, "rosna", 1)).toHaveLength(1);
  });

  it("identyfikatory zakładek są różne, każda ma nazwę, opis i zdanie dla pustej listy", () => {
    expect(new Set(RYNKI.map((r) => r.id)).size).toBe(RYNKI.length);
    for (const r of RYNKI) {
      expect(r.nazwa.length).toBeGreaterThan(0);
      expect(r.opis.length).toBeGreaterThan(0);
      expect(r.pusto.endsWith(".")).toBe(true);
    }
  });
});
