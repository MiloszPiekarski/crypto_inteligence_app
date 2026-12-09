import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { BanerPorady, TEKST_PORADY } from "@/components/BanerPorady";
import { GranRynku, szczyty } from "@/components/GranRynku";
import {
  blokiTrafnosci,
  blokTrafnosci,
  KartaAgenta,
  porownanieBriera,
} from "@/components/KartaAgenta";
import { KartaOceny } from "@/components/KartaOceny";
import { KartyPodsumowania } from "@/components/KartyPodsumowania";
import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { KozaRezimu } from "@/components/KozaRezimu";
import { LinaAgentow, poziomyPodpisow, zakresLiny } from "@/components/LinaAgentow";
import { PasekRyzyka } from "@/components/PasekRyzyka";
import { StanBledu, StanBrakDanych, StanLadowania, StanPusty } from "@/components/Stany";
import { COINGECKO, Stopka, ZRODLA_DANYCH } from "@/components/Stopka";
import { posortowane, TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { KAFLE, KafelMetryki, WynikiTestu } from "@/components/WynikiTestu";
import { opisPrzewagi, WyscigKoz, zakresToru } from "@/components/WyscigKoz";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { wierszeMetod } from "@/lib/metody";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import type { Regime } from "@/lib/typy";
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

const W = wiersze(PRZEGLAD.items, TERAZ);

describe("baner porady i stopka", () => {
  it("baner: pełny tekst, rola note, link do metod, bez przycisku zamknięcia", () => {
    render(<BanerPorady />);
    const baner = screen.getByRole("note");
    expect(baner.textContent).toContain(TEKST_PORADY);
    expect(TEKST_PORADY).toContain("To nie jest porada inwestycyjna");
    expect(
      within(baner).getByRole("link", { name: "Jak liczymy oceny" }).getAttribute("href"),
    ).toBe("/metody");
    expect(within(baner).queryByRole("button")).toBeNull();
  });
  it("stopka: świece z giełd, nazwy aktywów z CoinGecko z atrybucją, bez dopisku o pracy", () => {
    render(<Stopka />);
    const stopka = screen.getByRole("contentinfo");
    expect(ZRODLA_DANYCH).toEqual(["OKX", "Bybit"]);
    expect(stopka.textContent).toContain("OKX i Bybit");
    // drugi audyt E12b, U3: nazwy aktywów pochodzą z CoinGecko (universe.toml)
    expect(
      within(stopka).getByRole("link", { name: "Data by CoinGecko" }).getAttribute("href"),
    ).toBe(COINGECKO);
    // decyzja właściciela 06.12.2026: bez dopisku o pracy inżynierskiej
    expect(stopka.textContent).not.toMatch(/inżynier|politechnik/i);
    expect(stopka.textContent).toContain("AGPL-3.0");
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
    render(<TabelaPrzegladu wiersze={W} />);
    const tabela = screen.getByTestId("tabela-przegladu");
    expect(within(tabela).getAllByRole("row")).toHaveLength(21);
    const btc = within(tabela).getByRole("link", { name: /BTC/ });
    expect(btc.getAttribute("href")).toBe("/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990");
    expect(btc.closest("tr")?.textContent).toContain("44 119,60");
    expect(btc.closest("tr")?.textContent).toContain("■ brak przewagi (51,9%)");
  });
  it("wolumen w jednostkach aktywa, bez sortowania między parami (audyt E12b, nr 3)", () => {
    render(<TabelaPrzegladu wiersze={W} />);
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
    render(<TabelaPrzegladu wiersze={dane} />);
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
    render(<TabelaPrzegladu wiersze={dane} />);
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
    render(<TabelaPrzegladu wiersze={dane} />);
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
    render(<TabelaPrzegladu wiersze={dane} />);
    const tekst = screen.getByRole("link", { name: /^BTC/ }).closest("tr")?.textContent ?? "";
    expect(tekst).not.toContain("51,9%");
    expect(tekst).toContain("ostatnia jest z 05.12.2026, 11:00 UTC, starsza niż 2 h");
  });
  it("filtr: początkowa fraza z adresu, komunikat przy braku trafień", async () => {
    render(<TabelaPrzegladu wiersze={W} szukaj="eth" />);
    expect(screen.getByText("Widoczne pary: 2 z 20")).toBeTruthy();
    await userEvent.clear(screen.getByLabelText("Filtr tabeli"));
    await userEvent.type(screen.getByLabelText("Filtr tabeli"), "zzz");
    expect(screen.getByRole("status").textContent).toContain(
      "Żadna para nie pasuje do filtra „zzz”.",
    );
  });
});

describe("grań rynku", () => {
  it("kolejność od największego wzrostu, wysokość proporcjonalna do zmiany, pary bez zmiany poza wykresem", () => {
    const dane = wiersze(
      [
        pozycja("BTC", { change_24h: -0.1 }),
        pozycja("ETH", { change_24h: 0.05 }),
        pozycja("SOL", { change_24h: null }),
        pozycja("ADA", { change_24h: 0 }),
      ],
      TERAZ,
    );
    const s = szczyty(dane);
    expect(s.map((x) => [x.w.symbol, x.wGore, x.wysokosc])).toEqual([
      ["ETH", true, 55],
      ["ADA", true, 6],
      ["BTC", false, 104],
    ]);
    render(<GranRynku wiersze={dane} />);
    expect(screen.getByTestId("gran-szczegoly").textContent).toContain("ETH");
    expect(screen.getByTestId("gran-szczegoly").textContent).toContain("największy wzrost dnia");
    expect(screen.getByTestId("gran-rynku").textContent).toContain(
      "Pary bez danych o zmianie 24 h (poza wykresem): 1.",
    );
    expect(
      screen.getByRole("link", { name: /^BTC, Bitcoin: spadek o 10,00 procent, ryzyko/ }),
    ).toBeTruthy();
  });
  it("sam spadek: lider opisany jako najmniejszy spadek; same zera i pusta lista nie wywracają sceny", async () => {
    render(<GranRynku wiersze={W} />);
    expect(screen.getByTestId("gran-szczegoly").textContent).toContain("najmniejszy spadek dnia");
    await userEvent.hover(screen.getByRole("link", { name: /^BTC, Bitcoin/ }));
    expect(screen.getByTestId("gran-szczegoly").textContent).toContain("BTC Bitcoin");
    expect(screen.getByTestId("gran-szczegoly").textContent).not.toContain("dnia");
    expect(szczyty(wiersze([pozycja("BTC", { change_24h: 0 })], TERAZ))[0]?.wysokosc).toBe(6);
    const { container } = render(<GranRynku wiersze={[]} />);
    expect(container.innerHTML).toBe("");
  });
  it("lider bez zmiany (0,00%): „bez zmiany”, nie „najmniejszy spadek” (U17)", () => {
    const dane = wiersze(
      [pozycja("BTC", { change_24h: 0.00004 }), pozycja("ETH", { change_24h: -0.02 })],
      TERAZ,
    );
    render(<GranRynku wiersze={dane} />);
    const opis = screen.getByTestId("gran-szczegoly").textContent ?? "";
    expect(opis).toContain("bez zmiany, żadna para nie wzrosła");
    expect(opis).not.toContain("spadek dnia");
  });
});

describe("karty podsumowania i koza reżimu", () => {
  it("liczniki z prawdziwych danych", () => {
    render(<KartyPodsumowania p={podsumowanie(W)} />);
    expect(screen.getByTestId("karta-rezim").textContent).toContain("wysoka zmienność");
    expect(screen.getByTestId("karta-kierunek").textContent).toContain("▼ spadające20");
    expect(screen.getByTestId("karta-jakosc").textContent).toContain("20/20");
  });
  it("bez ocen: napisane wprost, bez zer udających dane", () => {
    const p = podsumowanie(
      wiersze([pozycja("BTC", { assessment: null }), pozycja("ETH", { assessment: null })], TERAZ),
    );
    render(<KartyPodsumowania p={p} />);
    expect(screen.getByTestId("karta-rezim").textContent).toContain("brak aktualnej oceny BTC");
    expect(screen.getByTestId("karta-ryzyko").textContent).toContain("brak aktualnych ocen");
  });
  it.each<Regime>(["trend_up", "trend_down", "range", "high_volatility", "crisis"])(
    "reżim %s ma ilustrację z opisem",
    (r) => {
      const { container } = render(<KozaRezimu rezim={r} />);
      expect(container.querySelector(`[data-rezim="${r}"]`)).not.toBeNull();
      expect(container.textContent).toMatch(/^Ilustracja reżimu „.+”: koza .+\.$/);
    },
  );
});

describe("karta oceny", () => {
  it("pełna, brak przewagi: werdykt słowem, powód, konkret, szansa tylko w faktach", () => {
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
      "Reżim: wysoka zmienność · ryzyko: podwyższone · zakres zwrotu w 24 h (90%): od −9,8% do 11,1%",
    );
    expect(karta.textContent).toContain("Szansa wzrostu 24 h");
    expect(karta.textContent).toContain("51,9%");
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
  it("brak przewagi przy szansie w 45–55% bez metody częstości: powód z przedziału (U17)", () => {
    // Werdykt liczy API (direction_verdict); karta nie zgaduje strony z p_up (U17: 50% ≠ „spadek”)
    const ocena = { ...OCENA, source_agent: "trend", messages: [], direction: "no_edge" as const };
    const { rerender } = render(
      <KartaOceny ocena={{ ...ocena, p_up: 0.5 }} teraz={TERAZ} liczbaAgentow={5} />,
    );
    expect(screen.getByTestId("moneta").dataset.stan).toBe("rzut");
    expect(screen.getByTestId("karta-oceny").textContent).toContain(
      "Szansa wzrostu jest w przedziale 45–55%",
    );
    rerender(<KartaOceny ocena={{ ...ocena, p_up: 0.51 }} teraz={TERAZ} liczbaAgentow={5} />);
    expect(screen.getByTestId("moneta").dataset.stan).toBe("rzut");
    expect(screen.getByTestId("karta-oceny").textContent).not.toContain("przewaga wzrostu");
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
    expect(karta.textContent).toContain("Szansa wzrostu w 24 h według tego agenta: 53%.");
    // D17 (drugi audyt E12b, U4): oba źródła z etykietą i liczbą prognoz; na żywo
    // (Ledger) trend jest gorszy od punktu odniesienia, w teście historycznym prawie remis.
    // Wartości z metrics-trend.json: (0,24265 − 0,25443) / 0,24265 = −4,86% → „wyższy o 4,9%”
    expect(karta.textContent).toContain(
      "Trafność w historii (test historyczny, n = 21 277): Brier 0,250 (punkt odniesienia 0,250, Brier wyższy o 0,2%; niżej = lepiej)",
    );
    expect(karta.textContent).toContain(
      "Trafność na żywo (prognozy rozliczone na żywo, n = 60): Brier 0,254 (punkt odniesienia 0,243, Brier wyższy o 4,9%; niżej = lepiej)",
    );
    expect(karta.textContent).toContain("Siła trendu ADX 14 (0–100)51,4");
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
    expect(tekst).not.toContain("Dlaczego?");
  });
  it("brak dowodu, brak metryk, agent eksperymentalny, agent z samymi kwantylami", () => {
    const { rerender } = render(
      <KartaAgenta nazwa="trend" opis={null} dowod={null} metryki={null} />,
    );
    expect(screen.getByTestId("agent-trend").textContent).toContain("Brak dowodu");
    rerender(<KartaAgenta nazwa="trend" opis={trend} dowod={dowod("trend")} metryki={null} />);
    expect(screen.getByTestId("agent-trend").textContent).toContain(
      "za mało rozliczonych prognoz (0/30)",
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
    expect(ryzyko).toContain("Zwrot w 24 h między −9,6% a 10,9%");
    expect(ryzyko).toContain("VaR 95% na 24 h (strata)9,63%");
    expect(ryzyko).toContain("CVaR 95% na 24 h (strata)14,02%");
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
    // podpisy bliżej niż 18% osi idą na kolejne poziomy, dalsze wracają na najniższy wolny
    expect(poziomyPodpisow([10, 12, 20, 40, 41, 90])).toEqual([0, 1, 2, 0, 1, 0]);
    expect(poziomyPodpisow([50, 50, 50], 18, 2)).toEqual([0, 1, 0]);
  });
  it("lista dla czytnika z etykietami; agent bez kierunku i dowód nieaktywny poza osią", () => {
    const dowody = DOWODY.map((d) =>
      d.agent.name === "trend" ? { ...d, status: "expired" as const } : d,
    );
    render(<LinaAgentow dowody={dowody} ocena={OCENA} />);
    const pozycje = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(pozycje).toContain("Model ML: szansa wzrostu 60%");
    expect(pozycje).toContain("Ocena łączna: 52%");
    expect(pozycje.some((p) => p?.startsWith("Trend"))).toBe(false);
    expect(pozycje.some((p) => p?.startsWith("Ryzyko"))).toBe(false);
    expect(screen.getByTestId("lina-agentow").textContent).toContain(
      "odchylenie standardowe szans agentów: 8,2 pkt proc.",
    );
  });
  it("bez dowodów z kierunkiem nie ma osi", () => {
    const { container } = render(<LinaAgentow dowody={[dowod("risk")]} ocena={null} />);
    expect(container.innerHTML).toBe("");
  });
  it("wyścig: opis przewagi, start dla agenta bez prognoz i bez oceny kierunku", () => {
    expect(zakresToru([])).toBe(0.02);
    expect(zakresToru([0.0281, -0.001])).toBe(0.03);
    expect(opisPrzewagi(0.021)).toBe("Brier niższy o 2,1%");
    expect(opisPrzewagi(-0.0004)).toBe("tak samo jak punkt odniesienia");
    const malo = {
      ...METRYKI_TREND,
      walk_forward: { ...METRYKI_TREND.live, n: 12, enough: false },
    };
    render(
      <WyscigKoz
        wiersze={wierszeMetod(AGENCI, { trend: malo, risk: METRYKI_RYZYKO }, "historia")}
      />,
    );
    const tory = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(tory).toContain("Trendnie dotyczyza mało prognoz (12/30)");
    expect(tory).toContain("Ryzyko i zmiennośćnie dotyczybez oceny kierunku");
    // bez kozy na torze dla agenta bez pozycji (audyt E12b, nr 12)
    const ryzyko = screen
      .getAllByRole("listitem")
      .find((li) => li.textContent?.startsWith("Ryzyko"));
    expect(ryzyko?.querySelector(".wyscig__koza")).toBeNull();
    expect(tory.some((t) => t?.includes("Punkt odniesienia"))).toBe(false);
  });
});

describe("wynik testu na historii", () => {
  it("kafle: wartość strategii i „kup i trzymaj” pod spodem", () => {
    render(<WynikiTestu wynik={TEST_EMA} />);
    const kafle = screen.getAllByTestId("kafel-metryki").map((k) => k.textContent);
    expect(kafle).toHaveLength(8);
    expect(kafle[0]).toContain("−56,8%");
    expect(kafle[0]).toContain("kup i trzymaj: −54,0%");
    expect(kafle[4]).toContain("−60,8% (684 d 3 h)");
    expect(kafle[7]).toContain("168");
    expect(within(screen.getByTestId("tabela-transakcji")).getAllByRole("row")).toHaveLength(169);
    expect(screen.getByTestId("wyniki-testu").textContent).toContain(
      "brak kosztu finansowania (funding)",
    );
  });
  it("0 transakcji: „nie dotyczy”, nie 0%; brak tabeli transakcji", () => {
    render(<WynikiTestu wynik={TEST_PROG} />);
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
    render(<WynikiTestu wynik={zLuka} />);
    expect(screen.getByTestId("wyniki-testu").textContent).toContain(
      "W wybranym okresie brakuje 5 z 100 świec godzinowych.",
    );
  });
  it("każdy kafel ma definicję prostym językiem", () => {
    for (const k of KAFLE) {
      const { unmount } = render(
        <KafelMetryki
          kafel={k}
          wynik={TEST_EMA.result.metrics}
          odniesienie={TEST_EMA.benchmark.metrics}
        />,
      );
      expect(screen.getByRole("tooltip").textContent?.length).toBeGreaterThan(20);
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
