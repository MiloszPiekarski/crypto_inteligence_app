import { describe, expect, it } from "vitest";
import { ZRODLA_NEWSOW } from "@/lib/mozg";
import {
  adresHttps,
  KOLEJNOSC_STANOW,
  nazwaZrodlaN,
  pogoda,
  udzial,
  WIADOMOSCI_NA_PRZEGLADZIE,
  wiadomosci,
  zdaniePrzewagi,
  zdanieStanu,
} from "@/lib/pogoda";
import type { Wiersz } from "@/lib/przeglad";
import type { BrainDataStatus, Direction, Regime } from "@/lib/typy";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";

// Wartości oczekiwane policzone ręcznie z danych testu (nie tą samą funkcją).

function wiersz(
  symbol: string,
  ocena: { rezim: Regime | null; kierunek?: Direction | null } | null,
): Wiersz {
  return {
    id: `id-${symbol}`,
    symbol,
    nazwa: symbol,
    cena: "1",
    ts: "2026-12-05T10:00:00Z",
    zmiana: 0.01,
    wolumen: "1",
    dq: "ok",
    wyszarzony: false,
    ocena:
      ocena === null
        ? null
        : {
            pUp: 0.5,
            kierunek: ocena.kierunek ?? "no_edge",
            ryzyko: "niskie",
            rezim: ocena.rezim,
            asOf: "2026-12-05T11:00:00Z",
          },
    ocenaWygasla: null,
  };
}

const SLOWO = (r: Regime) => pl.etykiety.rezim[r];
const SLOWO_EN = (r: Regime) => en.etykiety.rezim[r];

describe("pogoda rynkowa: grupy stanów z aktualnych ocen", () => {
  it("liczy stany, pary bez stanu, bez oceny i przewagę w kolejności z API", () => {
    const w = [
      wiersz("BTC", { rezim: "high_volatility" }),
      wiersz("ETH", { rezim: "high_volatility", kierunek: "down" }),
      wiersz("SOL", { rezim: "trend_up", kierunek: "up" }),
      wiersz("XRP", { rezim: "crisis" }),
      wiersz("ADA", { rezim: null }),
      wiersz("DOT", null),
      wiersz("TRX", { rezim: "high_volatility" }),
    ];
    const p = pogoda(w);
    expect(p.zOcena).toBe(6);
    expect(p.bezOceny).toBe(1);
    expect(p.stany.map((g) => [g.rezim, g.pary.map((x) => x.symbol)])).toEqual([
      ["high_volatility", ["BTC", "ETH", "TRX"]],
      // remis po 1: kolejność KOLEJNOSC_STANOW (trend_up przed crisis)
      ["trend_up", ["SOL"]],
      ["crisis", ["XRP"]],
    ]);
    expect(p.bezStanu.map((x) => x.symbol)).toEqual(["ADA"]);
    expect(p.przewaga).toEqual([
      { id: "id-ETH", symbol: "ETH", kierunek: "down" },
      { id: "id-SOL", symbol: "SOL", kierunek: "up" },
    ]);
  });

  it("pusta lista i same pary bez oceny: zero w każdej grupie, bez zdań", () => {
    for (const w of [[], [wiersz("BTC", null), wiersz("ETH", null)]]) {
      const p = pogoda(w);
      expect(p.zOcena).toBe(0);
      expect(p.stany).toEqual([]);
      expect(p.przewaga).toEqual([]);
      expect(zdanieStanu(p, SLOWO)).toBeNull();
      expect(zdaniePrzewagi(p)).toBeNull();
    }
  });

  it("właściwość: każda para z oceną jest w dokładnie jednej grupie; suma = pary z oceną", () => {
    // generator z ziarnem (powtarzalny), 300 losowych rynków
    let ziarno = 20261205;
    const los = () => {
      ziarno = (ziarno * 1103515245 + 12345) % 2 ** 31;
      return ziarno / 2 ** 31;
    };
    const rezimy: (Regime | null)[] = [...KOLEJNOSC_STANOW, null];
    const kierunki: (Direction | null)[] = ["up", "down", "no_edge", null];
    for (let proba = 0; proba < 300; proba++) {
      const n = Math.floor(los() * 25);
      const w = Array.from({ length: n }, (_, i) =>
        los() < 0.15
          ? wiersz(`P${i}`, null)
          : wiersz(`P${i}`, {
              rezim: rezimy[Math.floor(los() * rezimy.length)] ?? null,
              kierunek: kierunki[Math.floor(los() * kierunki.length)] ?? null,
            }),
      );
      const p = pogoda(w);
      const wGrupach = [...p.stany.flatMap((g) => g.pary), ...p.bezStanu].map((x) => x.symbol);
      expect(new Set(wGrupach).size).toBe(wGrupach.length);
      expect(wGrupach.length).toBe(p.zOcena);
      expect(p.zOcena + p.bezOceny).toBe(n);
      // grupy od najliczniejszej, bez pustych
      for (let i = 1; i < p.stany.length; i++)
        expect(p.stany[i - 1]?.pary.length).toBeGreaterThanOrEqual(p.stany[i]?.pary.length ?? 0);
      expect(p.stany.every((g) => g.pary.length > 0)).toBe(true);
      // przewaga = dokładnie pary z werdyktem up albo down
      const oczekiwane = w
        .filter((x) => x.ocena?.kierunek === "up" || x.ocena?.kierunek === "down")
        .map((x) => x.symbol);
      expect(p.przewaga.map((x) => x.symbol)).toEqual(oczekiwane);
    }
  });
});

describe("pogoda rynkowa: zdania zwykłym językiem", () => {
  it("większość: ponad połowa par z oceną w jednym stanie", () => {
    const p = pogoda([
      wiersz("A", { rezim: "high_volatility" }),
      wiersz("B", { rezim: "high_volatility" }),
      wiersz("C", { rezim: "crisis" }),
    ]);
    expect(zdanieStanu(p, SLOWO)).toBe(
      "Stan rynku większości par: wysoka zmienność (2 z 3 par z aktualną oceną).",
    );
    expect(zdanieStanu(p, SLOWO_EN, "en")).toBe(
      "Market state of most pairs: high volatility (2 of 3 pairs with a current rating).",
    );
  });

  it("dokładnie połowa to nie większość: najczęstszy stan", () => {
    const p = pogoda([
      wiersz("A", { rezim: "range" }),
      wiersz("B", { rezim: "range" }),
      wiersz("C", { rezim: "trend_up" }),
      wiersz("D", { rezim: null }),
    ]);
    expect(zdanieStanu(p, SLOWO)).toBe(
      "Najczęstszy stan rynku: ruch boczny (2 z 4 par z aktualną oceną).",
    );
    expect(zdanieStanu(p, SLOWO_EN, "en")).toBe(
      "Most common market state: sideways (2 of 4 pairs with a current rating).",
    );
  });

  it("remis: żaden stan nie przeważa, lista w kolejności stanów", () => {
    const p = pogoda([
      wiersz("A", { rezim: "crisis" }),
      wiersz("B", { rezim: "trend_down" }),
      wiersz("C", { rezim: "trend_up" }),
    ]);
    expect(zdanieStanu(p, SLOWO)).toBe(
      "Żaden stan rynku nie przeważa: trend wzrostowy, trend spadkowy i skrajne wahania (po 1 z 3 par z aktualną oceną).",
    );
    expect(zdanieStanu(p, SLOWO_EN, "en")).toBe(
      `No market state prevails: ${en.etykiety.rezim.trend_up}, ${en.etykiety.rezim.trend_down} and ${en.etykiety.rezim.crisis} (each 1 of 3 pairs with a current rating).`,
    );
  });

  it("model nie rozpoznał stanu żadnej pary; jedna para: liczba pojedyncza", () => {
    const p = pogoda([wiersz("A", { rezim: null })]);
    expect(zdanieStanu(p, SLOWO)).toBe(
      "Model nie rozpoznał stanu rynku żadnej z 1 pary z aktualną oceną.",
    );
    expect(zdanieStanu(p, SLOWO_EN, "en")).toBe(
      "The model did not recognise the market state of any of the 1 pair with a current rating.",
    );
    expect(udzial(1, 1)).toBe("1 z 1 pary");
    expect(udzial(3, 20)).toBe("3 z 20 par");
    expect(udzial(3, 20, "en")).toBe("3 of 20 pairs");
  });

  it("przewaga: liczba par z werdyktem albo „brak przewagi” wprost", () => {
    const bez = pogoda([wiersz("A", { rezim: "range" }), wiersz("B", { rezim: "range" })]);
    expect(zdaniePrzewagi(bez)).toBe(
      "Żadna para nie ma teraz zmierzonej przewagi kierunku na 24 h: oceny mówią „brak przewagi” zamiast zgadywać.",
    );
    const z = pogoda([
      wiersz("A", { rezim: "range", kierunek: "up" }),
      wiersz("B", { rezim: "range" }),
      wiersz("C", { rezim: "range", kierunek: null }),
    ]);
    expect(zdaniePrzewagi(z)).toBe(
      "Zmierzona przewaga kierunku na 24 h: 1 z 3 par z aktualną oceną.",
    );
    expect(zdaniePrzewagi(z, "en")).toBe(
      "Measured 24 h direction edge: 1 of 3 pairs with a current rating.",
    );
  });
});

const NEWS = (items: Partial<BrainDataStatus["news_recent"][number]>[]) => ({
  news_recent: items.map((x, i) => ({
    source: "coindesk",
    title: `Tytuł ${i}`,
    url: null,
    published_at: null,
    received_at: "2026-12-17T14:00:00Z",
    ...x,
  })),
});

describe("najnowsze wiadomości", () => {
  it("od najnowszej (publikacja, a bez niej odbiór), najwyżej 5", () => {
    const s = NEWS([
      { title: "a", published_at: "2026-12-17T10:00:00Z" },
      { title: "b", received_at: "2026-12-17T15:00:00Z" },
      { title: "c", published_at: "2026-12-17T12:00:00Z", received_at: "2026-12-17T16:00:00Z" },
      { title: "d", published_at: "2026-12-17T09:00:00Z" },
      { title: "e", published_at: "2026-12-17T08:00:00Z" },
      { title: "f", published_at: "2026-12-17T07:00:00Z" },
    ]);
    expect(WIADOMOSCI_NA_PRZEGLADZIE).toBe(5);
    expect(wiadomosci(s).map((x) => [x.tytul, x.kiedy])).toEqual([
      ["b", "2026-12-17T15:00:00Z"],
      ["c", "2026-12-17T12:00:00Z"],
      ["a", "2026-12-17T10:00:00Z"],
      ["d", "2026-12-17T09:00:00Z"],
      ["e", "2026-12-17T08:00:00Z"],
    ]);
    expect(wiadomosci(s, 0)).toEqual([]);
    expect(wiadomosci(NEWS([]))).toEqual([]);
  });

  it("odnośnik tylko https: inne schematy i zły zapis bez odnośnika", () => {
    expect(adresHttps("https://www.coindesk.com/a")).toBe("https://www.coindesk.com/a");
    for (const zly of [
      "javascript:alert(1)",
      "JAVASCRIPT:alert(1)",
      "http://example.com",
      "data:text/html,x",
      "//example.com",
      "nie adres",
      "",
      null,
      undefined,
    ])
      expect(adresHttps(zly)).toBeNull();
    const s = NEWS([{ url: "javascript:alert(1)" }, { url: "https://x.test/b" }]);
    expect(wiadomosci(s).map((x) => x.adres)).toEqual([null, "https://x.test/b"]);
  });

  it("nazwy źródeł: polski słownik = ZRODLA_NEWSOW zakładki Mózg AI, EN ma te same klucze", () => {
    expect(pl.rynek.wiadomosci.zrodla).toEqual(ZRODLA_NEWSOW);
    expect(Object.keys(en.rynek.wiadomosci.zrodla).sort()).toEqual(
      Object.keys(ZRODLA_NEWSOW).sort(),
    );
    expect(nazwaZrodlaN(pl.rynek.wiadomosci.zrodla, "okx-status")).toBe("Przerwy techniczne OKX");
    expect(nazwaZrodlaN(en.rynek.wiadomosci.zrodla, "okx-status")).toBe("OKX maintenance");
    // nieznane źródło i klucze z prototypu: identyfikator z API
    expect(nazwaZrodlaN(pl.rynek.wiadomosci.zrodla, "nowe")).toBe("nowe");
    expect(nazwaZrodlaN(pl.rynek.wiadomosci.zrodla, "toString")).toBe("toString");
  });
});
