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
    expect([1, 2, 4, 5, 12, 14, 22, 25].map(pary)).toEqual([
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
