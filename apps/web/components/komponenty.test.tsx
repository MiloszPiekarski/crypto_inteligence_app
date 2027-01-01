import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { BanerPorady, TEKST_PORADY } from "@/components/BanerPorady";
import {
  blokiTrafnosci,
  blokTrafnosci,
  KartaAgenta,
  opisZakresu,
  porownanieBriera,
  trafnoscPoLudzku,
} from "@/components/KartaAgenta";
import { KartaOceny } from "@/components/KartaOceny";
import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { LinaAgentow, zakresLiny } from "@/components/LinaAgentow";
import { PasekRyzyka, zastrzezenieRyzyka } from "@/components/PasekRyzyka";
import { StanBledu, StanBrakDanych, StanLadowania, StanPusty } from "@/components/Stany";
import { COINGECKO, Stopka, ZRODLA_DANYCH, ZRODLA_SYGNALOW } from "@/components/Stopka";
import { posortowane, TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { KAFLE, KafelMetryki, podsumowanieTestu, WynikiTestu } from "@/components/WynikiTestu";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { wierszeMetod } from "@/lib/metody";
import { napisyLaboratorium } from "@/lib/napisy-laboratorium";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { opisPrzewagi, zakresToru } from "@/lib/przewaga";
import type { Regime } from "@/lib/typy";
import pl from "@/messages/pl.json";
import {
  AGENCI,
  DOWODY,
  dowod,
  METRYKI_RYZYKO,
  METRYKI_TREND,
  OCENA,
  PRZEGLAD,
  pozycja,
  TERAZ,
  TEST_EMA,
  TEST_PROG,
} from "@/test/dane";

/** Polskie napisy tabeli przeglądu (z serwera w aplikacji, tu wprost ze słownika). */
const NAPISY_TABELI = { ...pl.tabela, etykiety: pl.etykiety };
/** Polskie napisy Laboratorium (formularz, wyniki, generator). */
const LAB = napisyLaboratorium(pl);

const W = wiersze(PRZEGLAD.items, TERAZ);

describe("baner porady i stopka", () => {
  it("baner: pełny tekst, rola note, link do metod, krzyżyk zwija go na sesję", () => {
    // biome-ignore lint/suspicious/noDocumentCookie: test czyści ciasteczko sesyjne baneru
    document.cookie = "porada=; Path=/; Max-Age=0";
    render(<BanerPorady />);
    const baner = screen.getByRole("note");
    expect(baner.textContent).toContain(TEKST_PORADY);
    expect(TEKST_PORADY).toContain("To nie jest porada inwestycyjna");
    expect(within(baner).getByRole("link", { name: "Trafność modeli" }).getAttribute("href")).toBe(
      "/metody",
    );
    // prośba właściciela 11.12.2026: krzyżyk; tekst zostaje w stopce (test stopki niżej)
    fireEvent.click(within(baner).getByRole("button", { name: /Zamknij informację/ }));
    expect(screen.queryByRole("note")).toBeNull();
    expect(document.cookie).toContain("porada=zwinieta");
    // biome-ignore lint/suspicious/noDocumentCookie: test czyści ciasteczko sesyjne baneru
    document.cookie = "porada=; Path=/; Max-Age=0";
  });
  it("baner zwinięty w tej sesji: serwer go nie rysuje", () => {
    render(<BanerPorady zwiniety />);
    expect(screen.queryByRole("note")).toBeNull();
  });
  it("stopka: świece z giełd, nazwy aktywów z CoinGecko z atrybucją, bez dopisku o pracy", () => {
    render(<Stopka />);
    const stopka = screen.getByRole("contentinfo");
    expect(ZRODLA_DANYCH).toEqual(["OKX", "Bybit"]);
    expect(stopka.textContent).toContain("OKX i Bybit");
    // audyt 19.12.2026 (C8): także źródła sygnałów i trybu cienia
    for (const z of ZRODLA_SYGNALOW) expect(stopka.textContent).toContain(z);
    // drugi audyt E12b, U3: nazwy aktywów pochodzą z CoinGecko (universe.toml)
    expect(
      within(stopka).getByRole("link", { name: "Data by CoinGecko" }).getAttribute("href"),
    ).toBe(COINGECKO);
    // decyzja właściciela 06.12.2026: bez dopisku o pracy inżynierskiej
    expect(stopka.textContent).not.toMatch(/inżynier|politechnik/i);
    expect(stopka.textContent).toContain("AGPL-3.0");
    // F-37: informacja o braku porady zostaje w stopce także po zamknięciu baneru
    expect(within(stopka).getByTestId("porada-stopka").textContent).toContain(TEKST_PORADY);
  });
});

describe("zmiana procentowa", () => {
  it("wzrost, spadek, bez zmiany: znak i prefiks widoczne, słowa dla czytnika", () => {
    const { container, rerender } = render(<ZmianaProcentowa wartosc={0.0214} />);
    expect(container.textContent).toBe("▲ +2,14%wzrost o 2,14 procent");
    expect(container.querySelector(".kierunek-wzrost")).not.toBeNull();
    rerender(<ZmianaProcentowa wartosc={-0.5} />);
    expect(container.textContent).toBe("▼ −50,00%spadek o 50,00 procent");
    rerender(<ZmianaProcentowa wartosc={0} />);
    expect(container.textContent).toBe("■ ±0,00%bez zmiany");
  });
  it("brak danych: napis i powód, nigdy zero", () => {
    const { container } = render(<ZmianaProcentowa wartosc={null} />);
    expect(container.textContent).toContain("brak danych");
    expect(container.textContent).not.toContain("0,00");
    expect(screen.getByRole("tooltip").textContent).toContain("Brak świecy sprzed 24 h");
  });
});

describe("tabela przeglądu", () => {
  it("20 wierszy z linkami do stron aktywów i liczbami po polsku", () => {
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={W} />);
    const tabela = screen.getByTestId("tabela-przegladu");
    expect(within(tabela).getAllByRole("row")).toHaveLength(21);
    const btc = within(tabela).getByRole("link", { name: /BTC/ });
    expect(btc.getAttribute("href")).toBe("/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990");
    expect(btc.closest("tr")?.textContent).toContain("44 119,60");
    // ADR-0011 pkt 2: brak przewagi bez liczby „około 50%”
    expect(btc.closest("tr")?.textContent).toContain("■ brak przewagi");
    expect(btc.closest("tr")?.textContent).not.toContain("51,9%");
  });
  it("recenzja S26, W5: sygnał typu testowego oznaczony w kolumnie Sygnał", () => {
    render(
      <TabelaPrzegladu
        napisy={NAPISY_TABELI}
        wiersze={W}
        sygnaly={{ BTC: "long", ETH: "short" }}
        testowe={new Set(["BTC"])}
      />,
    );
    const tabela = screen.getByTestId("tabela-przegladu");
    const wiersz = (s: string) =>
      within(tabela)
        .getByRole("link", { name: new RegExp(s) })
        .closest("tr");
    expect(wiersz("BTC")?.querySelector('[data-testid="kolumna-sygnal"]')?.textContent).toBe(
      "▲ Kup (testowy)",
    );
    expect(wiersz("ETH")?.querySelector('[data-testid="kolumna-sygnal"]')?.textContent).toBe(
      "▼ Sprzedaj",
    );
  });
  it("wolumen w jednostkach aktywa, bez sortowania między parami (audyt E12b, nr 3)", () => {
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={W} />);
    const tabela = screen.getByTestId("tabela-przegladu");
    const naglowek = within(tabela).getByRole("columnheader", { name: /Wolumen 24 h/ });
    expect(naglowek.textContent).not.toContain("(USDT)");
    expect(within(naglowek).queryByRole("button", { name: /Wolumen/ })).toBeNull();
    expect(naglowek.hasAttribute("aria-sort")).toBe(false);
    const btc = within(tabela).getByRole("link", { name: /BTC/ }).closest("tr");
    expect(btc?.textContent).toMatch(/[0-9] tys\. BTC|[0-9] BTC/);
  });
  it("sortowanie: aria-sort, kierunek, brak danych zawsze na końcu", async () => {
    const dane = wiersze(
      [
        pozycja("BTC", { change_24h: -0.1 }),
        pozycja("ETH", { change_24h: null }),
        pozycja("SOL", { change_24h: 0.2 }),
        pozycja("ADA", { change_24h: 0 }),
      ],
      TERAZ,
    );
    expect(posortowane(dane, { kolumna: "zmiana", rosnaco: true }).map((w) => w.symbol)).toEqual([
      "BTC",
      "ADA",
      "SOL",
      "ETH",
    ]);
    expect(posortowane(dane, { kolumna: "zmiana", rosnaco: false }).map((w) => w.symbol)).toEqual([
      "SOL",
      "ADA",
      "BTC",
      "ETH",
    ]);
    expect(posortowane(dane, null)).toBe(dane);
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={dane} />);
    const naglowek = screen.getByRole("columnheader", { name: /Zmiana 24 h/ });
    expect(naglowek.getAttribute("aria-sort")).toBe("none");
    await userEvent.click(within(naglowek).getByRole("button"));
    expect(naglowek.getAttribute("aria-sort")).toBe("descending");
    const symbole = () =>
      screen.getAllByRole("rowheader").map((th) => th.textContent?.split(" ")[0]);
    expect(symbole()).toEqual(["SOL", "ADA", "BTC", "ETH"]);
    await userEvent.click(within(naglowek).getByRole("button"));
    expect(naglowek.getAttribute("aria-sort")).toBe("ascending");
    expect(symbole()).toEqual(["BTC", "ADA", "SOL", "ETH"]);
  });
  it("kolumna Kierunek 24 h: spadek < brak przewagi < wzrost, w grupie po szansie (R13)", () => {
    const ocena = (symbol: string, p_up: number, direction: "up" | "down" | "no_edge") => {
      const wzor = pozycja(symbol);
      return pozycja(symbol, {
        assessment: wzor.assessment ? { ...wzor.assessment, p_up, direction } : null,
      });
    };
    const dane = wiersze(
      [
        ocena("BTC", 0.52, "no_edge"),
        ocena("ETH", 0.6, "up"),
        ocena("SOL", 0.38, "down"),
        ocena("ADA", 0.47, "no_edge"),
        ocena("XRP", 0.58, "up"),
      ],
      TERAZ,
    );
    expect(posortowane(dane, { kolumna: "szansa", rosnaco: false }).map((w) => w.symbol)).toEqual([
      "ETH",
      "XRP",
      "BTC",
      "ADA",
      "SOL",
    ]);
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={dane} />);
    const eth = screen.getByRole("link", { name: /^ETH/ }).closest("tr");
    expect(eth?.querySelector('[data-werdykt="up"]')?.textContent).toBe("▲ przewaga wzrostu");
    expect(eth?.querySelector(".kierunek-wzrost")).not.toBeNull();
    expect(eth?.textContent).toContain("(60,0%)");
  });
  it("braki w wierszu: brak zmiany i wolumenu, brak oceny, ocena nieaktualna, dane nieaktualne", () => {
    const dane = wiersze(
      [
        pozycja("BTC", { change_24h: null, volume_24h: null }),
        pozycja("ETH", { assessment: null }),
        pozycja("SOL", { dq_status: "stale" }),
        pozycja("ADA", { dq_status: "down" }),
      ],
      TERAZ,
    );
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={dane} />);
    const wiersz = (s: string) =>
      screen.getByRole("link", { name: new RegExp(`^${s}`) }).closest("tr") as HTMLElement;
    expect(wiersz("BTC").textContent?.match(/brak danych/g)).toHaveLength(2);
    // drugi audyt E12b, U2: API nie odróżnia „nigdy” od „starszej niż 2 h”, więc bez „jeszcze”
    expect(wiersz("ETH").textContent).toContain(
      "Brak aktualnej oceny: Nie ma oceny łącznej z ostatnich 2 h.",
    );
    expect(wiersz("ETH").textContent).not.toContain("jeszcze");
    expect(wiersz("ETH").textContent?.match(/brak oceny/g)?.length).toBeGreaterThanOrEqual(3);
    expect(wiersz("SOL").className).toContain("wyszarzony");
    expect(wiersz("SOL").textContent).toContain("nieaktualne");
    expect(wiersz("ADA").textContent).toContain("brak");
  });
  it("ocena starsza niż 2 h nie jest pokazana jako aktualna", () => {
    const dane = wiersze([pozycja("BTC")], new Date("2026-12-05T13:00:01Z"));
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={dane} />);
    const tekst = screen.getByRole("link", { name: /^BTC/ }).closest("tr")?.textContent ?? "";
    expect(tekst).not.toContain("51,9%");
    expect(tekst).toContain("ostatnia jest z 05.12.2026, 11:00 UTC, starsza niż 2 h");
  });
  it("filtr: początkowa fraza z adresu, komunikat przy braku trafień", async () => {
    render(<TabelaPrzegladu napisy={NAPISY_TABELI} wiersze={W} szukaj="eth" />);
    expect(screen.getByText("Widoczne pary: 2 z 20")).toBeTruthy();
    await userEvent.clear(screen.getByLabelText("Filtr tabeli"));
    await userEvent.type(screen.getByLabelText("Filtr tabeli"), "zzz");
    expect(screen.getByRole("status").textContent).toContain(
      "Żadna para nie pasuje do filtra „zzz”.",
    );
  });
});

describe("karta oceny", () => {
  it("pełna, brak przewagi: werdykt słowem, powód, konkret, bez szansy ~50% (ADR-0011)", () => {
    render(<KartaOceny ocena={OCENA} teraz={TERAZ} liczbaAgentow={5} />);
    const karta = screen.getByTestId("karta-oceny");
    // Fikstura z nagrania staging: najlepszy agent to punkt odniesienia → werdykt no_edge (API)
    expect(screen.getByTestId("werdykt-kierunku").dataset.kierunek).toBe("no_edge");
    expect(karta.textContent).toContain("Kierunek na 24 h: ■ brak przewagi");
    expect(karta.textContent).toContain("żaden model nie przewiduje kierunku na 24 h lepiej");
    expect(karta.textContent).not.toContain("Szansa wzrostu w 24 h:");
    expect(screen.getByTestId("moneta").dataset.stan).toBe("rzut");
    // po rzucie żadna strona nie wygrywa: obie strony monety to ■, bez ▲ i ▼
    expect(screen.getByTestId("moneta").textContent).toBe("■■");
    expect(karta.querySelector(".pasek-szansy")).toBeNull();
    // q05 = −0,1026, q95 = 0,1050 (log) → zwrot prosty e^x − 1: −9,8% i 11,1%
    expect(screen.getByTestId("ocena-konkret").textContent).toBe(
      "Stan rynku: wysoka zmienność · ryzyko: podwyższone · zmiana ceny w 24 h w 9 na 10 przypadków: od −9,8% do 11,1%",
    );
    // ADR-0011 pkt 2: bez liczby „około 50%” przy braku przewagi
    expect(karta.textContent).not.toContain("Szansa wzrostu 24 h");
    expect(karta.textContent).not.toContain("51,9%");
    expect(karta.textContent).toContain("05.12.2026, 11:00 UTC");
    expect(karta.textContent).toContain("5 z 5");
    expect(karta.textContent).toContain("Punkt odniesienia: częstość z historii");
    expect(karta.textContent).not.toContain("baseline_freq");
  });
  it("przewaga sprawdzona na historii: strona znakiem i słowem, szansa i pasek", () => {
    const zPrzewaga = {
      ...OCENA,
      source_agent: "trend",
      messages: [],
    };
    const { rerender } = render(
      <KartaOceny
        ocena={{ ...zPrzewaga, p_up: 1, direction: "up" }}
        teraz={TERAZ}
        liczbaAgentow={5}
      />,
    );
    const tekst = () => screen.getByTestId("karta-oceny").textContent ?? "";
    expect(tekst()).toContain("Kierunek na 24 h: ▲ przewaga wzrostu");
    // kierunek znakiem, słowem i kolorem (spójność kina: wspólne klasy kierunku)
    expect(screen.getByTestId("werdykt-kierunku").querySelector(".kierunek-wzrost")).not.toBeNull();
    expect(tekst()).toContain("Szansa wzrostu w 24 h: 100,0%");
    expect(screen.getByTestId("moneta").dataset.stan).toBe("wzrost");
    expect(screen.getByTestId("karta-oceny").querySelector(".pasek-szansy")).not.toBeNull();
    rerender(
      <KartaOceny
        ocena={{ ...zPrzewaga, p_up: 0, direction: "down" }}
        teraz={TERAZ}
        liczbaAgentow={5}
      />,
    );
    expect(tekst()).toContain("Kierunek na 24 h: ▼ przewaga spadku");
    expect(tekst()).toContain("Szansa wzrostu w 24 h: 0,0%");
    expect(screen.getByTestId("moneta").dataset.stan).toBe("spadek");
    expect(screen.getByTestId("werdykt-kierunku").dataset.kierunek).toBe("down");
  });
  it("brak agenta: adnotacja z etykietą i liczba agentów w ocenie", () => {
    render(
      <KartaOceny
        ocena={{ ...OCENA, missing_agents: ["historical"] }}
        teraz={TERAZ}
        liczbaAgentow={5}
      />,
    );
    expect(screen.getByTestId("adnotacja-brak-agenta").textContent).toBe(
      "Ocena bez agenta: Historyczny (analogie) (brak dowodu)",
    );
    expect(screen.getByTestId("karta-oceny").textContent).toContain("4 z 5");
  });
  it("ocena starsza niż 2 h: brak aktualnej oceny i czas ostatniej, bez liczby", () => {
    render(<KartaOceny ocena={OCENA} teraz={new Date("2026-12-05T13:30:00Z")} liczbaAgentow={5} />);
    const tekst = screen.getByTestId("karta-oceny").textContent ?? "";
    expect(tekst).toContain("Brak aktualnej oceny");
    expect(tekst).toContain("Ostatnie dane: 05.12.2026, 11:00 UTC");
    expect(tekst).not.toContain("51,9%");
  });
  it("brak przewagi przy szansie poniżej 60% bez metody częstości: powód z progu (U17, S21)", () => {
    // Werdykt liczy API (direction_verdict); karta nie zgaduje strony z p_up (U17: 50% ≠ „spadek”)
    const ocena = { ...OCENA, source_agent: "trend", messages: [], direction: "no_edge" as const };
    const { rerender } = render(
      <KartaOceny ocena={{ ...ocena, p_up: 0.5 }} teraz={TERAZ} liczbaAgentow={5} />,
    );
    expect(screen.getByTestId("moneta").dataset.stan).toBe("rzut");
    const powod = "Szansa wzrostu i spadku jest poniżej 60%";
    expect(screen.getByTestId("karta-oceny").textContent).toContain(powod);
    // 0,57: dawniej strona „wzrost”, od decyzji S21 brak przewagi z tym samym powodem
    rerender(<KartaOceny ocena={{ ...ocena, p_up: 0.57 }} teraz={TERAZ} liczbaAgentow={5} />);
    expect(screen.getByTestId("moneta").dataset.stan).toBe("rzut");
    expect(screen.getByTestId("karta-oceny").textContent).toContain(powod);
    expect(screen.getByTestId("karta-oceny").textContent).not.toContain("przewaga wzrostu");
    expect(screen.getByTestId("karta-oceny").textContent).not.toContain("57%");
  });
  it("brak oceny i ocena bez kierunku", () => {
    const { rerender } = render(<KartaOceny ocena={null} teraz={TERAZ} liczbaAgentow={5} />);
    const brak = screen.getByTestId("karta-oceny").textContent ?? "";
    expect(brak).toContain("Brak aktualnej oceny");
    expect(brak).toContain("Nie ma oceny łącznej z ostatnich 2 h.");
    expect(brak).not.toContain("jeszcze");
    rerender(<KartaOceny ocena={{ ...OCENA, p_up: null }} teraz={TERAZ} liczbaAgentow={5} />);
    expect(screen.getByTestId("karta-oceny").textContent).toContain("Brak oceny kierunku");
    expect(screen.queryByTestId("moneta")).toBeNull();
  });
});

describe("pasek ryzyka i komunikaty", () => {
  it.each(["niskie", "podwyższone", "wysokie"] as const)(
    "poziom %s słowem i pozycją znacznika",
    (level) => {
      const { container } = render(<PasekRyzyka ryzyko={{ level, reasons: [] }} />);
      expect(screen.getByTestId("pasek-ryzyka").textContent).toContain(`Ryzyko: ${level}`);
      expect(container.querySelectorAll(".pasek-ryzyka__segment--aktywny")).toHaveLength(1);
      expect(screen.getByTestId("pasek-ryzyka").textContent).toContain(
        "Żadna reguła ryzyka nie została przekroczona.",
      );
    },
  );
  it("powody z API z etykietami agentów; brak oceny bez paska", () => {
    const { container, rerender } = render(
      <PasekRyzyka
        ryzyko={{
          level: "wysokie",
          reasons: [{ code: "x", severity: "krytyczny", text: "Brak dowodu agenta risk." }],
        }}
      />,
    );
    expect(screen.getByRole("listitem").textContent).toBe("Brak dowodu agenta Ryzyko i zmienność.");
    rerender(<PasekRyzyka ryzyko={null} />);
    expect(screen.getByTestId("pasek-ryzyka").textContent).toContain("Brak oceny ryzyka");
    expect(container.querySelector(".pasek-ryzyka")).toBeNull();
  });
  it("komunikat: rodzaj słowem, tekst z API", () => {
    const { container, rerender } = render(
      <KomunikatOstrzegawczy rodzaj="ostrzeżenie" tekst="Zmienność jest wysoka." />,
    );
    expect(container.textContent).toBe("⚠Ostrzeżenie: Zmienność jest wysoka.");
    rerender(<KomunikatOstrzegawczy rodzaj="podpowiedź" tekst="Ocena bez agenta: historical." />);
    expect(container.textContent).toBe("ⓘPodpowiedź: Ocena bez agenta: Historyczny (analogie).");
  });
});

describe("karta agenta", () => {
  const trend = AGENCI.find((a) => a.name === "trend") ?? null;
  it("aktualny dowód: wniosek, trafność względem punktu odniesienia, fakty i czasy", () => {
    render(
      <KartaAgenta nazwa="trend" opis={trend} dowod={dowod("trend")} metryki={METRYKI_TREND} />,
    );
    const karta = screen.getByTestId("agent-trend");
    // decyzja S21 i recenzja S26, B1: agent bez potwierdzonej przewagi, bez liczby
    expect(karta.textContent).toContain("Kierunek w 24 h: bez potwierdzonej przewagi");
    expect(karta.textContent).not.toContain("53%");
    // wierzch po ludzku (poprawki interfejsu 10.12.2026, pkt 7): różnica 0,2% < 1% = „tak samo”
    // na żywo (Ledger) różnica 4,9% → „gorzej”
    expect(screen.getByTestId("trafnosc-po-ludzku").textContent).toBe(
      "W historii ten agent zgadywał kierunek tak samo jak zwykła częstość wzrostów, czyli nie lepiej niż rzut monetą. W prognozach sprawdzonych na żywo ten agent zgadywał kierunek gorzej niż zwykła częstość wzrostów.",
    );
    // D17 (drugi audyt E12b, U4): oba źródła z etykietą i liczbą prognoz; na żywo
    // (Ledger) trend jest gorszy od punktu odniesienia, w teście historycznym prawie remis.
    // Wartości z metrics-trend.json: (0,24265 − 0,25443) / 0,24265 = −4,86% → „wyższy o 4,9%”
    expect(karta.textContent).toContain(
      "Trafność w historii (test historyczny, n = 21 277): Brier 0,250 (punkt odniesienia 0,250, Brier wyższy o 0,2%; niżej = lepiej)",
    );
    expect(karta.textContent).toContain(
      "Trafność na żywo (prognozy rozliczone na żywo, n = 60): Brier 0,254 (punkt odniesienia 0,243, Brier wyższy o 4,9%; niżej = lepiej)",
    );
    expect(karta.textContent).toContain("Siła trendu (ADX 14, skala 0–100)51,4");
    expect(karta.textContent).toContain("Czas oceny05.12.2026, 11:00 UTC");
    expect(karta.textContent).toContain("Dane do05.12.2026, 11:00 UTC");
    expect(karta.textContent).toContain("nachylenie EMA 50 zmieni znak");
    expect(karta.textContent).not.toContain("eksperymentalny");
  });
  it("dowód wygasły nigdy nie jest pokazany jako aktualny", () => {
    render(
      <KartaAgenta
        nazwa="trend"
        opis={trend}
        dowod={dowod("trend", { status: "expired" })}
        metryki={METRYKI_TREND}
      />,
    );
    const tekst = screen.getByTestId("agent-trend").textContent ?? "";
    expect(tekst).toContain("Brak aktualnego dowodu");
    expect(tekst).toContain("Ostatni dowód: 05.12.2026, 11:00 UTC, wygasł.");
    expect(tekst).not.toContain("53%");
    expect(tekst).not.toContain("Na czym opiera się ta ocena");
  });
  it("brak dowodu, brak metryk, agent eksperymentalny, agent z samymi kwantylami", () => {
    const { rerender } = render(
      <KartaAgenta nazwa="trend" opis={null} dowod={null} metryki={null} />,
    );
    expect(screen.getByTestId("agent-trend").textContent).toContain("Brak dowodu");
    rerender(<KartaAgenta nazwa="trend" opis={trend} dowod={dowod("trend")} metryki={null} />);
    expect(screen.getByTestId("agent-trend").textContent).toContain(
      "Za mało sprawdzonych prognoz, żeby ocenić trafność (0 z 30)",
    );
    const historyczny = AGENCI.find((a) => a.name === "historical") ?? null;
    rerender(
      <KartaAgenta
        nazwa="historical"
        opis={historyczny}
        dowod={dowod("historical")}
        metryki={null}
      />,
    );
    expect(screen.getByTestId("agent-historical").textContent).toContain("eksperymentalny");
    rerender(
      <KartaAgenta nazwa="risk" opis={null} dowod={dowod("risk")} metryki={METRYKI_RYZYKO} />,
    );
    const ryzyko = screen.getByTestId("agent-risk").textContent ?? "";
    // D13: zwroty proste exp(q) − 1, liczone niezależnie w Pythonie z danych dowodu:
    // q05 = −0,101306 → −9,63%, q95 = 0,103639 → 10,92%; VaR 1 − exp(−0,101306) = 9,634%
    // (agent zapisał też var_95_simple = 0,096343), CVaR 1 − exp(−0,151087) = 14,023%
    expect(ryzyko).toContain(
      "Zakres modelu na 24 h (miał obejmować 9 na 10 wyników, a obejmował 62%): od −9,6% do 10,9%.",
    );
    expect(ryzyko).toContain(
      "W historii w jego zakresie „9 na 10” mieściło się 89% wyników (cel: ok. 90%). W prognozach sprawdzonych na żywo w jego zakresie „9 na 10” mieściło się 62% wyników",
    );
    expect(ryzyko).toContain("Strata w złym dniu, raz na 20 dni (VaR 95%)9,63%");
    expect(ryzyko).toContain("Średnia strata w 1 z 20 najgorszych dni (CVaR 95%)14,02%");
    expect(ryzyko).toContain("w przedziale 90% mieściło się 89,1% wyników");
    expect(ryzyko).not.toContain("Szansa wzrostu");
  });
  it("wybór bloków trafności i opis porównania", () => {
    expect(blokiTrafnosci(null)).toEqual([]);
    expect(blokiTrafnosci(METRYKI_TREND).map((t) => t.zrodlo)).toEqual([
      "test historyczny",
      "prognozy rozliczone na żywo",
    ]);
    expect(
      blokiTrafnosci({ ...METRYKI_TREND, live: { ...METRYKI_TREND.live, enough: false } }).map(
        (t) => t.zrodlo,
      ),
    ).toEqual(["test historyczny"]);
    expect(blokTrafnosci(null)).toBeNull();
    expect(blokTrafnosci(METRYKI_TREND)?.zrodlo).toBe("test historyczny");
    expect(blokTrafnosci({ ...METRYKI_TREND, walk_forward: null })?.zrodlo).toBe(
      "prognozy rozliczone na żywo",
    );
    expect(porownanieBriera(0.24, 0.25)).toBe("Brier niższy o 4,0%");
    expect(porownanieBriera(0.26, 0.25)).toBe("Brier wyższy o 4,0%");
    expect(porownanieBriera(0.25, 0.25)).toBe("tak samo jak punkt odniesienia");
    expect(porownanieBriera(0.2500001, 0.25)).toBe("tak samo jak punkt odniesienia");
    // U8: punkt odniesienia 0, ujemny albo nieskończony: bez dzielenia i bez błędu strony
    for (const [b, o] of [
      [0.25, 0],
      [0.25, -0.1],
      [Number.NaN, 0.25],
      [0.25, Number.POSITIVE_INFINITY],
    ] as const) {
      expect(porownanieBriera(b, o)).toBe("porównanie niedostępne");
    }
  });
});

describe("lina agentów i wyścig", () => {
  it("zakres osi: co najmniej ±10 pkt proc., zaokrąglony w górę, najwyżej 0–100%", () => {
    expect(zakresLiny([0.5])).toBe(0.1);
    expect(zakresLiny([0.6, 0.45])).toBe(0.1);
    expect(zakresLiny([0.7115])).toBe(0.3);
    // 0,8 − 0,5 = 0,30000000000000004 w liczbach binarnych: bez tolerancji 1e-9 oś miałaby
    // ±40 pkt zamiast ±30 (drugi audyt E12b, U6: M33)
    expect(zakresLiny([0.8])).toBe(0.3);
    expect(zakresLiny([0, 1])).toBe(0.5);
    expect(zakresLiny([])).toBe(0.1);
  });
  it("lista dla czytnika z etykietami; agent bez kierunku i dowód nieaktywny poza osią", () => {
    const dowody = DOWODY.map((d) =>
      d.agent.name === "trend" ? { ...d, status: "expired" as const } : d,
    );
    render(<LinaAgentow dowody={dowody} ocena={OCENA} />);
    // wiersz na model: nazwa, dla czytnika „: szansa wzrostu”, liczba
    const pozycje = screen
      .queryAllByRole("listitem")
      .map((li) => li.textContent?.replace(/^[0-9◆]+/, ""));
    // recenzja S26, B1: Model ML (60%) bez potwierdzonej przewagi też bez liczby i kropki;
    // ocena łączna 52% bez liczby, więc zamiast osi jedno zdanie
    expect(pozycje).toHaveLength(0);
    const lina = screen.getByTestId("lina-agentow").textContent ?? "";
    expect(lina).toContain("Żaden model nie ma teraz potwierdzonej przewagi");
    expect(lina).not.toContain("Model ML: szansa wzrostu 60%");
    expect(lina).not.toMatch(/\b(4[1-9]|5[1-9])(,[0-9])?%/);
  });
  it("decyzja S21: wszyscy agenci i ocena poniżej 60% → zdanie zamiast osi, bez liczb", () => {
    const bliskoPolowy = DOWODY.map((d) => (d.p_up === null ? d : { ...d, p_up: 0.53 }));
    render(<LinaAgentow dowody={bliskoPolowy} ocena={{ ...OCENA, p_up: 0.52 }} />);
    const lina = screen.getByTestId("lina-agentow");
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    expect(within(lina).getByTestId("lina-bez-przewagi").textContent).toContain(
      "Żaden model nie ma teraz potwierdzonej przewagi",
    );
    // jedyna liczba to próg 60% w zdaniu
    expect(lina.textContent?.match(/[0-9]+(,[0-9])?%/g)).toEqual(["60%"]);
  });
  it("bez dowodów z kierunkiem nie ma osi", () => {
    const { container } = render(<LinaAgentow dowody={[dowod("risk")]} ocena={null} />);
    expect(container.innerHTML).toBe("");
  });
  it("przyrząd Stacji: zakres toru i opis przewagi", () => {
    expect(zakresToru([])).toBe(0.02);
    expect(zakresToru([0.0281, -0.001])).toBe(0.03);
    expect(opisPrzewagi(0.021)).toBe("Brier niższy o 2,1%");
    expect(opisPrzewagi(-0.0004)).toBe("tak samo jak punkt odniesienia");
  });
});

describe("wynik testu na historii", () => {
  it("kafle: wartość strategii i „kup i trzymaj” pod spodem", () => {
    render(<WynikiTestu wynik={TEST_EMA} napisy={LAB} />);
    const kafle = screen.getAllByTestId("kafel-metryki").map((k) => k.textContent);
    expect(kafle).toHaveLength(8);
    expect(kafle[0]).toContain("−56,8%");
    expect(kafle[0]).toContain("samo posiadanie aktywa: −54,0%");
    expect(kafle[4]).toContain("−60,8% (684 d 3 h)");
    expect(kafle[7]).toContain("168");
    expect(within(screen.getByTestId("tabela-transakcji")).getAllByRole("row")).toHaveLength(169);
    expect(screen.getByTestId("wyniki-testu").textContent).toContain(
      "brak kosztu finansowania (funding)",
    );
  });
  it("0 transakcji: „nie dotyczy”, nie 0%; brak tabeli transakcji", () => {
    render(<WynikiTestu wynik={TEST_PROG} napisy={LAB} />);
    const kafle = screen.getAllByTestId("kafel-metryki").map((k) => k.textContent ?? "");
    expect(kafle[5]).toContain("nie dotyczy (0 transakcji)");
    expect(kafle[6]).toContain("nie dotyczy (0 transakcji)");
    expect(kafle[5]).not.toMatch(/Trafność.*0,0%\s*kup/);
    expect(kafle[2]).toContain("brak danych");
    expect(screen.getByTestId("brak-transakcji")).toBeTruthy();
    expect(screen.queryByTestId("tabela-transakcji")).toBeNull();
  });
  it("brakujące świece w okresie są zgłoszone", () => {
    const zLuka = { ...TEST_EMA, coverage: { ...TEST_EMA.coverage, missing_bars: 5, bars: 95 } };
    render(<WynikiTestu wynik={zLuka} napisy={LAB} />);
    expect(screen.getByTestId("wyniki-testu").textContent).toContain(
      "W wybranym okresie brakuje 5 z 100 świec godzinowych.",
    );
  });
  it("podsumowanie zwykłym językiem: liczby z API, różnica kapitałów policzona osobno", () => {
    // fikstura e2e/fixtures/backtest-ema.json: 10 000 USDT, strategia 4 315,444…,
    // odniesienie 4 600,996…; różnica 285,552… → „285,55” (policzone ręcznie)
    expect(podsumowanieTestu(TEST_EMA, LAB)).toEqual([
      "Gdyby 05.12.2024 przeznaczyć 10 000,00 USDT na BTC według strategii „Przecięcie EMA”, do 05.12.2026 po kosztach byłoby 4 315,44 USDT (−56,8%).",
      "Samo posiadanie aktywa przez cały okres dałoby 4 601,00 USDT (−54,0%), czyli strategia wypadła o 285,55 USDT gorzej.",
    ]);
    const kup = {
      ...TEST_EMA,
      strategy: { type: "buy_and_hold" },
      result: TEST_EMA.benchmark,
    } as unknown as typeof TEST_EMA;
    expect(podsumowanieTestu(kup, LAB)[0]).toBe(
      "Gdyby 05.12.2024 zamienić 10 000,00 USDT na BTC i nic nie zmieniać do 05.12.2026, po kosztach byłoby 4 601,00 USDT (−54,0%).",
    );
  });

  it("każdy kafel ma definicję prostym językiem", () => {
    for (const k of KAFLE) {
      const { unmount } = render(
        <KafelMetryki
          kafel={k}
          wynik={TEST_EMA.result.metrics}
          odniesienie={TEST_EMA.benchmark.metrics}
          napisy={LAB.wyniki}
        />,
      );
      // definicja widoczna pod liczbą (poprawki interfejsu 10.12.2026, pkt 8), nie w dymku
      const opis = document.querySelector(".kafel__opis");
      const { opis: definicja } = LAB.wyniki.kafle[k.klucz];
      expect(opis?.textContent).toBe(definicja);
      expect(definicja.length).toBeGreaterThan(20);
      unmount();
    }
  });
});

describe("stany", () => {
  it("brak danych: tytuł, powód, czas ostatnich danych", () => {
    render(<StanBrakDanych powod="Dowód wygasł." ostatnie="2026-12-05T08:00:00Z" />);
    expect(document.querySelector('[data-stan="brak-danych"]')?.textContent).toBe(
      "ⓘBrak danychDowód wygasł.Ostatnie dane: 05.12.2026, 08:00 UTC",
    );
  });
  it("błąd API: tytuł i opis z odpowiedzi RFC 9457, przycisk ponowienia, rola alert", () => {
    render(
      <StanBledu
        sekcja="Wykres ceny"
        blad={{
          status: 503,
          title: "Usługa chwilowo niedostępna",
          detail: "Baza danych nie odpowiada.",
        }}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("Wykres ceny: Usługa chwilowo niedostępna");
    expect(alert.textContent).toContain("Baza danych nie odpowiada.");
    expect(within(alert).getByRole("button", { name: "Spróbuj ponownie" })).toBeTruthy();
  });
  it("ładowanie: aria-busy i tekst dla czytnika; stan pusty z treścią", () => {
    const { container } = render(<StanLadowania wiersze={4} />);
    expect(container.querySelector('[aria-busy="true"]')).not.toBeNull();
    expect(container.querySelectorAll(".szkielet")).toHaveLength(4);
    render(<StanPusty tytul="Jeszcze nie ma wyniku">opis</StanPusty>);
    expect(document.querySelector('[data-stan="pusty"]')?.textContent).toBe(
      "Jeszcze nie ma wynikuopis",
    );
  });
});

describe("trafność agenta słowami (audyt 19.12.2026, C4; S47)", () => {
  const blok = (brier: number) =>
    ({ n: 320, brier, brier_baseline_freq: 0.25, coverage_90: null }) as unknown as Parameters<
      typeof trafnoscPoLudzku
    >[0];

  it("niższy Brier bez testu istotności to nie „lepiej”", () => {
    expect(trafnoscPoLudzku(blok(0.2475), true)).toBe(
      "W prognozach sprawdzonych na żywo nie wykazano, że ten agent zgaduje kierunek lepiej niż zwykła częstość wzrostów (Brier niższy o 1,0%, bez testu istotności).",
    );
    expect(trafnoscPoLudzku(blok(0.2)) ?? "").not.toMatch(/zgadywał kierunek lepiej/);
  });

  it("poniżej 1% tak samo, wyższy Brier gorzej", () => {
    expect(trafnoscPoLudzku(blok(0.2499))).toContain("tak samo jak zwykła częstość");
    expect(trafnoscPoLudzku(blok(0.267), true)).toContain("gorzej niż zwykła częstość");
  });
});

describe("zakres agenta „9 na 10” tylko przy zmierzonym pokryciu (S47)", () => {
  it("87–93% w każdym pomiarze: „9 na 10”; inaczej zakres z tym, co obejmował", () => {
    expect(opisZakresu([0.891, 0.9])).toBe("Zmiana ceny w 24 h w 9 na 10 przypadków:");
    expect(opisZakresu([0.891, 0.853])).toBe(
      "Zakres modelu na 24 h (miał obejmować 9 na 10 wyników, a obejmował 85%):",
    );
    expect(opisZakresu([])).toBe("Zakres modelu na 24 h (pokrycia jeszcze nie zmierzono):");
  });
});

describe("zastrzeżenie przy poziomie ryzyka (audyt 19.12.2026, C5)", () => {
  const ryzyko = (level: "niskie" | "podwyższone" | "wysokie") =>
    ({ level, reasons: [] }) as unknown as Parameters<typeof zastrzezenieRyzyka>[0];
  const wahania = (percentile: number) =>
    ({ percentile, window_days: 2, days: 200, ratio: 1.69 }) as unknown as Parameters<
      typeof zastrzezenieRyzyka
    >[1];

  it("„niskie” przy wahaniach w 91. percentylu dostaje zastrzeżenie", () => {
    expect(zastrzezenieRyzyka(ryzyko("niskie"), wahania(0.912))).toBe(
      "Poziom „niskie” liczymy względem jednego progu dla wszystkich par. Na tle własnej historii wahania tej waluty są wysokie: większe niż w 91% okresów 2-dniowych z ostatnich 200 dni.",
    );
  });

  it("bez zastrzeżenia: wahania poniżej progu, poziom wysoki albo brak danych", () => {
    expect(zastrzezenieRyzyka(ryzyko("niskie"), wahania(0.79))).toBeNull();
    expect(zastrzezenieRyzyka(ryzyko("wysokie"), wahania(0.99))).toBeNull();
    expect(zastrzezenieRyzyka(ryzyko("niskie"), null)).toBeNull();
    expect(zastrzezenieRyzyka(null, wahania(0.99))).toBeNull();
  });

  it("pasek pokazuje zastrzeżenie", () => {
    render(<PasekRyzyka ryzyko={ryzyko("podwyższone")} zmiennosc={wahania(0.95)} />);
    expect(screen.getByTestId("ryzyko-zastrzezenie").textContent).toContain(
      "Poziom „podwyższone” liczymy względem jednego progu",
    );
  });
});
