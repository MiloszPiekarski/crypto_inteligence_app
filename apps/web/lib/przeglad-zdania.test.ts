import { describe, expect, it } from "vitest";
import { type Podsumowanie, pary, zdaniaRynku } from "@/lib/przeglad";

const P: Podsumowanie = {
  pary: 20,
  rosnace: 4,
  spadajace: 16,
  bezZmiany: 0,
  bezDanychZmiany: 0,
  ryzyko: { niskie: 10, podwyższone: 8, wysokie: 2 },
  bezOceny: 0,
  daneAktualne: 20,
  ostatniaSwieca: null,
  rezimBtc: "trend_down",
  rezimBtcZnany: true,
};

describe("podsumowanie rynku zwykłym językiem", () => {
  it("większość spada, wysokie ryzyko, stan BTC", () => {
    expect(zdaniaRynku(P, "trend spadkowy")).toEqual([
      "W ostatnich 24 h większość par spada: 16 z 20.",
      "Wysokie ryzyko mają 2 pary.",
      "Stan rynku BTC: trend spadkowy.",
    ]);
  });
  it("większość rośnie, bez wysokiego ryzyka, bez oceny BTC", () => {
    const p = {
      ...P,
      rosnace: 15,
      spadajace: 5,
      ryzyko: { niskie: 19, podwyższone: 1, wysokie: 0 },
    };
    expect(zdaniaRynku(p, null)).toEqual([
      "W ostatnich 24 h większość par rośnie: 15 z 20.",
      "Żadna para nie ma wysokiego ryzyka; podwyższone ma 1 para.",
    ]);
  });
  it("rynek podzielony; same niskie ryzyka; bez ocen bez zdania o ryzyku", () => {
    const p = {
      ...P,
      rosnace: 10,
      spadajace: 10,
      ryzyko: { niskie: 20, podwyższone: 0, wysokie: 0 },
    };
    expect(zdaniaRynku(p, null)).toEqual([
      "W ostatnich 24 h rynek jest podzielony: 10 par rośnie, 10 spada.",
      "Wszystkie pary z oceną mają niskie ryzyko.",
    ]);
    expect(zdaniaRynku({ ...p, bezOceny: 20 }, null)).toHaveLength(1);
    const d = { ...P, rosnace: 3, spadajace: 3, bezZmiany: 1, bezOceny: 20 };
    expect(zdaniaRynku(d, null)).toEqual([
      "W ostatnich 24 h rynek jest podzielony: 3 pary rosną, 3 spadają.",
    ]);
  });
  it("odmiana: para, pary, par", () => {
    expect([1, 2, 4, 5, 12, 14, 22, 25].map((n) => pary(n))).toEqual([
      "para",
      "pary",
      "pary",
      "par",
      "par",
      "par",
      "pary",
      "par",
    ]);
  });
});

describe("podsumowanie rynku po angielsku (E12, EN część 2)", () => {
  it("te same warunki i liczby co wersja polska", () => {
    expect(zdaniaRynku(P, "downtrend", "en")).toEqual([
      "In the last 24 h most pairs are falling: 16 of 20.",
      "2 pairs have high risk.",
      "BTC market state: downtrend.",
    ]);
    const rosnie = {
      ...P,
      rosnace: 15,
      spadajace: 5,
      ryzyko: { niskie: 19, podwyższone: 1, wysokie: 0 },
    };
    expect(zdaniaRynku(rosnie, null, "en")).toEqual([
      "In the last 24 h most pairs are rising: 15 of 20.",
      "No pair has high risk; 1 pair has elevated risk.",
    ]);
    const podzielony = {
      ...P,
      rosnace: 1,
      spadajace: 1,
      ryzyko: { niskie: 20, podwyższone: 0, wysokie: 0 },
    };
    expect(zdaniaRynku(podzielony, null, "en")).toEqual([
      "In the last 24 h the market is split: 1 pair rising, 1 falling.",
      "All rated pairs have low risk.",
    ]);
    expect(
      zdaniaRynku({ ...P, ryzyko: { niskie: 19, podwyższone: 0, wysokie: 1 } }, null, "en")[1],
    ).toBe("1 pair has high risk.");
  });
  it("liczba zdań taka sama jak po polsku (karty strony zależą od kolejności)", () => {
    for (const p of [P, { ...P, bezOceny: 20 }, { ...P, rosnace: 0, spadajace: 0 }]) {
      expect(zdaniaRynku(p, "x", "en")).toHaveLength(zdaniaRynku(p, "x").length);
    }
  });
  it("odmiana: pair, pairs", () => {
    expect([0, 1, 2, 5].map((n) => pary(n, "en"))).toEqual(["pairs", "pair", "pairs", "pairs"]);
  });
});
