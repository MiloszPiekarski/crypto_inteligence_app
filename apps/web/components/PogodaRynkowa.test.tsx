import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NajnowszeWiadomosci, PogodaRynkowa } from "@/components/PogodaRynkowa";
import { pogoda } from "@/lib/pogoda";
import { wiersze } from "@/lib/przeglad";
import type { BrainDataStatus, OverviewItem } from "@/lib/typy";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";

// Prezentacja panelu: te same liczby co w lib/pogoda.ts, odnośniki do stron aktywów, stany.

const TERAZ = new Date("2026-12-05T11:30:00Z");

function pozycja(
  symbol: string,
  a: Partial<NonNullable<OverviewItem["assessment"]>> | null,
): OverviewItem {
  return {
    asset: { id: `00000000-0000-4000-8000-${symbol.padStart(12, "0")}`, symbol, name: symbol },
    ts: "2026-12-05T10:00:00Z",
    close: "1",
    change_24h: 0.01,
    volume_24h: "1",
    dq_status: "ok",
    assessment:
      a === null
        ? null
        : {
            as_of: "2026-12-05T11:00:00Z",
            p_up: 0.5,
            direction: "no_edge",
            method: "best_agent",
            risk_level: "niskie",
            regime: "range",
            ...a,
          },
  } as OverviewItem;
}

describe("PogodaRynkowa", () => {
  it("zdanie, karty stanów z liczbą i odnośnikami, przewaga ze znakiem i opisem", () => {
    const items = [
      pozycja("BTC", { regime: "high_volatility" }),
      pozycja("ETH", { regime: "high_volatility", direction: "up", p_up: 0.64 }),
      pozycja("XRP", { regime: "crisis" }),
      pozycja("DOT", null),
    ];
    render(
      <PogodaRynkowa
        p={pogoda(wiersze(items, TERAZ))}
        napisy={pl.rynek.pogoda}
        etykiety={pl.etykiety}
        jezyk="pl"
      />,
    );
    expect(screen.getByRole("heading", { level: 2, name: "Pogoda rynkowa" })).toBeTruthy();
    expect(screen.getByTestId("pogoda-zdanie").textContent).toBe(
      "Stan rynku większości par: wysoka zmienność (2 z 3 par z aktualną oceną). Zmierzona przewaga kierunku na 24 h: 1 z 3 par z aktualną oceną.",
    );
    const zmiennosc = document.querySelector('[data-rezim="high_volatility"]') as HTMLElement;
    expect(within(zmiennosc).getByText("2 z 3 par")).toBeTruthy();
    const btc = within(zmiennosc).getByRole("link", { name: "BTC: wysoka zmienność" });
    expect(btc.getAttribute("href")).toBe(`/aktywa/${items[0]?.asset.id}`);
    const przewaga = screen.getByTestId("pogoda-przewaga");
    const eth = within(przewaga).getByRole("link", { name: "ETH: ▲ przewaga wzrostu" });
    expect(eth.className).toContain("pole-zmiany--wzrost");
    expect(eth.textContent).toBe("ETH▲");
    expect(
      screen.getByText("Bez aktualnej oceny: 1. Te pary nie wchodzą do liczb panelu."),
    ).toBeTruthy();
    // bez własnych kolorów i animacji: żadnego atrybutu style w panelu
    expect(document.querySelector("[data-testid='pogoda-rynkowa'] [style]")).toBeNull();
  });

  it("bez przewagi: brak karty przewagi, zdanie mówi „brak przewagi”; po angielsku", () => {
    render(
      <PogodaRynkowa
        p={pogoda(wiersze([pozycja("BTC", { regime: "range" })], TERAZ))}
        napisy={en.rynek.pogoda}
        etykiety={en.etykiety}
        jezyk="en"
      />,
    );
    expect(screen.queryByTestId("pogoda-przewaga")).toBeNull();
    expect(screen.getByTestId("pogoda-zdanie").textContent).toBe(
      `Market state of most pairs: ${en.etykiety.rezim.range} (1 of 1 pair with a current rating). No pair has a measured 24 h direction edge right now: ratings say “no edge” instead of guessing.`,
    );
  });

  it("ocena starsza niż 2 h albo brak ocen: stan „brak danych”, bez liczb", () => {
    const stare = [pozycja("BTC", { as_of: "2026-12-05T09:00:00Z" })];
    render(
      <PogodaRynkowa
        p={pogoda(wiersze(stare, TERAZ))}
        napisy={pl.rynek.pogoda}
        etykiety={pl.etykiety}
        jezyk="pl"
      />,
    );
    expect(document.querySelector('[data-stan="brak-danych"]')?.textContent).toContain(
      "Brak aktualnych ocen",
    );
    expect(screen.queryByTestId("pogoda-zdanie")).toBeNull();
  });
});

const STAN: BrainDataStatus = {
  available: true,
  fresh: true,
  updated_at: null,
  started_at: null,
  pairs: [],
  connections: [],
  latency_p50_ms: null,
  latency_p99_ms: null,
  process_cpu_pct: null,
  markets: [],
  liquidations_total: {},
  liquidations_recent: [],
  news_available: true,
  news_fresh: true,
  news_updated_at: "2026-12-17T14:58:20Z",
  news_sources: [],
  news_recent: [
    {
      source: "coindesk",
      title: "Bitcoin rośnie",
      url: "https://www.coindesk.com/a",
      published_at: "2026-12-17T14:50:00Z",
      received_at: "2026-12-17T14:58:20Z",
    },
    {
      source: "okx-status",
      title: "<script>alert(1)</script>",
      url: "javascript:alert(1)",
      published_at: null,
      received_at: "2026-12-17T14:40:00Z",
    },
  ],
  note: "",
  disclaimer: "",
};

describe("NajnowszeWiadomosci", () => {
  it("nagłówki z API jako tekst, odnośnik tylko https w nowej karcie, źródło i czas", () => {
    render(
      <NajnowszeWiadomosci
        wynik={{ ok: true, data: STAN }}
        napisy={pl.rynek.wiadomosci}
        strefa="Europe/Warsaw"
        jezyk="pl"
      />,
    );
    const lista = screen.getByTestId("lista-wiadomosci");
    const a = within(lista).getByRole("link", { name: "Bitcoin rośnie" });
    expect(a.getAttribute("href")).toBe("https://www.coindesk.com/a");
    expect(a.getAttribute("rel")).toBe("noopener noreferrer nofollow");
    expect(a.getAttribute("target")).toBe("_blank");
    // tytuł ze znacznikami to tekst, a adres javascript: nie staje się odnośnikiem
    expect(document.querySelector("script")).toBeNull();
    expect(within(lista).getAllByRole("link")).toHaveLength(1);
    expect(lista.textContent).toContain("<script>alert(1)</script>");
    expect(lista.textContent).toContain("(CoinDesk, 17.12.2026, 15:50 CET)");
    expect(lista.textContent).toContain("(Przerwy techniczne OKX, 17.12.2026, 15:40 CET)");
    expect(
      screen.getByRole("link", { name: pl.rynek.wiadomosci.wiecej }).getAttribute("href"),
    ).toBe("/mozg");
    expect(screen.queryByTestId("wiadomosci-nieaktualne")).toBeNull();
  });

  it("nieaktualne: ostrzeżenie z czasem ostatniego odświeżenia; po angielsku", () => {
    render(
      <NajnowszeWiadomosci
        wynik={{ ok: true, data: { ...STAN, news_fresh: false } }}
        napisy={en.rynek.wiadomosci}
        strefa="UTC"
        jezyk="en"
      />,
    );
    expect(screen.getByTestId("wiadomosci-nieaktualne").textContent).toBe(
      "Note: news has not been refreshed for more than 20 minutes. Last refresh: 17 Dec 2026, 14:58 UTC.",
    );
    expect(screen.getByTestId("lista-wiadomosci").textContent).toContain("(OKX maintenance,");
  });

  it("brak wiadomości i błąd API: stany z tekstem, bez listy", () => {
    const { unmount } = render(
      <NajnowszeWiadomosci
        wynik={{ ok: true, data: { ...STAN, news_recent: [] } }}
        napisy={pl.rynek.wiadomosci}
        strefa="UTC"
        jezyk="pl"
      />,
    );
    expect(document.querySelector('[data-stan="brak-danych"]')?.textContent).toContain(
      "Brak wiadomości",
    );
    expect(screen.queryByTestId("lista-wiadomosci")).toBeNull();
    unmount();
    render(
      <NajnowszeWiadomosci
        wynik={{
          ok: false,
          blad: { status: 503, title: "Usługa chwilowo niedostępna", detail: null },
        }}
        napisy={pl.rynek.wiadomosci}
        strefa="UTC"
        jezyk="pl"
      />,
    );
    expect(screen.getByRole("alert").textContent).toContain(
      "Wiadomości: Usługa chwilowo niedostępna",
    );
  });
});
