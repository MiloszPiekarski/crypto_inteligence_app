import { describe, expect, it } from "vitest";
import { type AktywoSzukane, MAKS_PODPOWIEDZI, podpowiedzi, znormalizuj } from "@/lib/kino/szukaj";

const A = (symbol: string, name: string): AktywoSzukane => ({ id: `id-${symbol}`, symbol, name });
const AKTYWA = [
  A("BTC", "Bitcoin"),
  A("ETH", "Ethereum"),
  A("ETC", "Ethereum Classic"),
  A("SOL", "Solana"),
  A("ATOM", "Cosmos Hub"),
  A("BCH", "Bitcoin Cash"),
  A("TETH", "Test Ether"),
];
const symbole = (fraza: string) => podpowiedzi(AKTYWA, fraza).map((a) => a.symbol);

describe("podpowiedzi wyszukiwarki", () => {
  it("pusta fraza: brak listy", () => {
    expect(symbole("")).toEqual([]);
    expect(symbole("   ")).toEqual([]);
  });
  it("symbol równy frazie pierwszy, potem symbole od frazy, potem nazwy", () => {
    expect(symbole("eth")).toEqual(["ETH", "ETC", "TETH"]);
    expect(symbole("et")).toEqual(["ETC", "ETH", "TETH"]);
  });
  it("szuka po nazwie i po słowie nazwy, bez wielkości liter", () => {
    expect(symbole("bitcoin")).toEqual(["BTC", "BCH"]);
    expect(symbole("bitc")).toEqual(["BCH", "BTC"]);
    expect(symbole("COSMOS")).toEqual(["ATOM"]);
    expect(symbole("hub")).toEqual(["ATOM"]);
    expect(symbole("cash")).toEqual(["BCH"]);
  });
  it("ignoruje znaki diakrytyczne i odstępy", () => {
    expect(znormalizuj("  Sólana ")).toBe("solana");
    expect(symbole(" sol ")).toEqual(["SOL"]);
  });
  it("brak dopasowania: pusta lista", () => {
    expect(symbole("xyz")).toEqual([]);
  });
  it("najwyżej kilka podpowiedzi naraz", () => {
    const duzo = Array.from({ length: 30 }, (_, i) => A(`X${i}`, `Moneta ${i}`));
    expect(podpowiedzi(duzo, "x")).toHaveLength(MAKS_PODPOWIEDZI);
  });
});
