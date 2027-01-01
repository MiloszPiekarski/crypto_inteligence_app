import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { KartyNarracji, zrodlo } from "@/components/KartyNarracji";
import {
  OdpowiedzCzatu,
  opisKroku,
  PRZYKLADY,
  statusOdpowiedzi,
} from "@/components/OdpowiedzCzatu";
import { szerokosc, WyjasnienieShap, zapisUdzialu } from "@/components/WyjasnienieShap";
import czatOdpowiedz from "@/e2e/fixtures/chat-answered.json";
import czatOdmowa from "@/e2e/fixtures/chat-declined.json";
import czatOgolna from "@/e2e/fixtures/chat-general.json";
import czatNiedostepny from "@/e2e/fixtures/chat-unavailable.json";
import szkicGotowy from "@/e2e/fixtures/draft-ready.json";
import dowodyBtc from "@/e2e/fixtures/evidence-BTC.json";
import wyjasnienieBtc from "@/e2e/fixtures/explanation-BTC.json";
import narracjaBtc from "@/e2e/fixtures/narrative-BTC.json";
import narracjaSzablon from "@/e2e/fixtures/narrative-BTC-szablon.json";
import { napisyLaboratorium } from "@/lib/napisy-laboratorium";
import type {
  AssetNarrative,
  BacktestRequest,
  ChatAnswer,
  Evidence,
  ForecastExplanation,
} from "@/lib/typy";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";

// Generator i czat importują akcje serwera (sesja, Better Auth); w testach komponentów
// wystarczą ich typy, więc moduły akcji są pustymi atrapami.
vi.mock("@/app/laboratorium/actions", () => ({ opiszSlowami: vi.fn(), uruchomSzkic: vi.fn() }));
vi.mock("@/app/zapytaj/actions", () => ({ zapytaj: vi.fn() }));

const { etykietaPola, wierszePodgladu } = await import("@/components/GeneratorStrategii");
const { opisLimitu } = await import("@/components/Czat");
const LAB = napisyLaboratorium(pl);
const LAB_EN = napisyLaboratorium(en);

const WYJ = wyjasnienieBtc as ForecastExplanation;
const NARR = narracjaBtc as AssetNarrative;
const DOWODY = dowodyBtc.items as unknown as Evidence[];
const AKTYWA = [
  { id: "5748fec5-6da9-cc4a-d82b-e5065796569c", symbol: "ETH", name: "Ethereum" },
  { id: "2aa59170-4043-1bce-2e3f-7dec46717990", symbol: "BTC", name: "Bitcoin" },
] as never;

describe("WyjasnienieShap", () => {
  it("pokazuje 5 cech i resztę w obu częściach, kierunek znakiem i strzałką", () => {
    render(<WyjasnienieShap wyjasnienie={WYJ} />);
    for (const id of ["shap-logit", "shap-logit-szczegoly", "shap-log_return"]) {
      const czesc = screen.getByTestId(id);
      expect(within(czesc).getAllByRole("row")).toHaveLength(7); // nagłówek + 5 + reszta
      expect(within(czesc).getByText("Pozostałe cechy razem")).toBeTruthy();
    }
    const wzrost = screen.getAllByTestId("shap-wiersz-ret_log_24h")[0] as HTMLElement;
    expect(wzrost.textContent).toContain("▲");
    // wierzch: wpływ w punktach procentowych, Δp ≈ p(1 − p) · udział = 0,24 · 0,1324 → 3,2
    expect(wzrost.textContent).toContain("+3,2 pkt proc.");
    expect(wzrost.textContent).toContain("Zmiana ceny w 24 h");
    expect(screen.getByTestId("shap-wiersz-vol_realized_24h").textContent).toContain(
      "−2,4 pkt proc.",
    );
    // szczegóły dla zaawansowanych: udział SHAP w logicie i wzór cechy
    const szczegoly = screen.getByTestId("shap-logit-szczegoly");
    expect(szczegoly.textContent).toContain("+0,132");
    expect(szczegoly.textContent).toContain("ln(c_t / c_{t-24})");
    // recenzja S26, B1: Model ML nie ma potwierdzonej przewagi, więc bez liczby także przy 60%
    expect(screen.getByTestId("shap-podsumowanie").textContent).toContain(
      "Model ML: bez potwierdzonej przewagi",
    );
    expect(screen.getByTestId("shap-podsumowanie").textContent).not.toContain("60%");
  });

  it("decyzja S21: szansa modelu 53% bez liczby, „brak przewagi”", () => {
    const bliskoPolowy = structuredClone(WYJ);
    bliskoPolowy.p_up = 0.53;
    render(<WyjasnienieShap wyjasnienie={bliskoPolowy} />);
    const zdanie = screen.getByTestId("shap-podsumowanie").textContent ?? "";
    expect(zdanie).toContain("Model ML: bez potwierdzonej przewagi");
    expect(zdanie).not.toContain("53%");
  });

  it("udział zaokrąglony do zera: „ok. 0” także po angielsku, bez znaku", () => {
    const male = structuredClone(WYJ);
    (male.direction.top[0] as { contribution: number }).contribution = 0.0001;
    const { unmount } = render(
      <WyjasnienieShap
        wyjasnienie={male}
        napisy={en.aktywo.shap}
        etykiety={en.etykiety}
        jezyk="en"
      />,
    );
    const wiersz = screen.getAllByTestId("shap-wiersz-ret_log_24h")[0] as HTMLElement;
    expect(within(wiersz).getByText(en.aktywo.shap.okZero)).toBeTruthy();
    expect(wiersz.textContent).not.toMatch(/[+−]0\.0/);
    unmount();
    render(<WyjasnienieShap wyjasnienie={male} />);
    const wierszPl = screen.getAllByTestId("shap-wiersz-ret_log_24h")[0] as HTMLElement;
    expect(within(wierszPl).getByText(pl.aktywo.shap.okZero)).toBeTruthy();
    expect(wierszPl.textContent).not.toMatch(/[+−]0[,.]0/);
  });

  it("brak szansy wzrostu i wartości cechy: napisane wprost", () => {
    const bez = structuredClone(WYJ);
    bez.p_up = null;
    (bez.direction.top[0] as { value: number | null }).value = null;
    render(<WyjasnienieShap wyjasnienie={bez} />);
    expect(screen.getByText(/nie podał w tej godzinie szansy wzrostu/)).toBeTruthy();
    const wiersz = screen.getAllByTestId("shap-wiersz-ret_log_24h")[0] as HTMLElement;
    // wartość cechy i punkty procentowe (bez p) napisane wprost
    expect(within(wiersz).getAllByText("brak danych")).toHaveLength(2);
  });

  it("udziały skrajne: zero, bardzo małe, ujemne; szerokość słupka w 0–100%", () => {
    expect(zapisUdzialu(0)).toBe("0,000");
    expect(zapisUdzialu(0.00002)).toBe("+0,00002");
    expect(zapisUdzialu(-1.23456)).toBe("−1,235");
    expect(szerokosc(5, 5)).toBe(100);
    expect(szerokosc(-2.5, 5)).toBe(50);
    expect(szerokosc(1, 0)).toBe(0); // wszystkie udziały zerowe
    expect(szerokosc(Number.NaN, 1)).toBe(0);
    expect(szerokosc(1e9, 1)).toBe(100);
  });
});

describe("KartyNarracji", () => {
  it("Narrator i Adwokat z odnośnikami do kart agentów i źródłem tekstu", () => {
    render(<KartyNarracji narracja={NARR} dowody={DOWODY} />);
    const narrator = screen.getByTestId("karta-narratora");
    expect(within(narrator).getByRole("heading", { level: 3 }).textContent).toBe(
      NARR.narrative.content.headline,
    );
    const linki = within(narrator)
      .getAllByRole("link")
      .map((a) => a.getAttribute("href"));
    expect(linki).toEqual(["#agent-trend", "#agent-ml_forecaster"]);
    expect(
      within(screen.getByTestId("karta-adwokata")).getByRole("link").getAttribute("href"),
    ).toBe("#agent-regime");
    expect(screen.getByTestId("zrodlo-narratora").textContent).toContain("model językowy");
  });

  it("szablon platformy i brak kontrargumentu", () => {
    const n = structuredClone(narracjaSzablon as AssetNarrative);
    n.counterpoint = null;
    render(<KartyNarracji narracja={n} dowody={DOWODY} />);
    expect(screen.getByTestId("zrodlo-narratora").textContent).toContain("szablon platformy");
    expect(screen.getByText(/Brak kontrargumentu/)).toBeTruthy();
  });

  it("odnośnik do nieznanego dowodu nie powstaje (brak karty agenta)", () => {
    const n = structuredClone(NARR);
    n.narrative.content.drivers = [
      { text: "Zdanie.", evidence: ["00000000-0000-0000-0000-000000000000"] },
    ];
    render(<KartyNarracji narracja={n} dowody={DOWODY} />);
    expect(within(screen.getByTestId("karta-narratora")).queryAllByRole("link")).toHaveLength(0);
  });

  it("źródło: model z wersją promptu albo szablon", () => {
    expect(zrodlo({ ...NARR.narrative, source: "llm" })).toMatch(/model językowy .*narrator\/v1/);
    expect(zrodlo({ ...NARR.narrative, source: "template" })).toMatch(/^Tekst: szablon platformy/);
  });
});

describe("OdpowiedzCzatu", () => {
  const wymiana = (o: unknown) => ({
    id: "3f2b8c1e-7d4a-4c9b-9e1f-2a6b5c8d0e7f",
    pytanie: "Jak wygląda ocena BTC?",
    odpowiedz: o as ChatAnswer,
    adresy: { BTC: "/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990" },
  });

  it("odpowiedź: kroki agenta, dowody z odnośnikami do strony aktywa", () => {
    render(<OdpowiedzCzatu wymiana={wymiana(czatOdpowiedz)} />);
    expect(screen.getByTestId("wymiana").getAttribute("data-status")).toBe("answered");
    expect(within(screen.getByTestId("kroki-agenta")).getAllByRole("listitem")).toHaveLength(2);
    const linki = screen.getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(linki).toEqual(
      Array(2).fill("/aktywa/2aa59170-4043-1bce-2e3f-7dec46717990#agenci-tytul"),
    );
  });

  it("odpowiedź z danych: etykieta danych platformy, bez etykiety wiedzy ogólnej", () => {
    render(<OdpowiedzCzatu wymiana={wymiana(czatOdpowiedz)} />);
    expect(screen.getByText("Odpowiedź z danych platformy")).toBeTruthy();
    expect(screen.queryByText("Wiedza ogólna")).toBeNull();
    expect(screen.getByTestId("wymiana").getAttribute("data-zrodlo")).toBeNull();
  });

  it("wiedza ogólna: etykieta „Wiedza ogólna”, opis bez liczb z danych, bez dowodów", () => {
    render(<OdpowiedzCzatu wymiana={wymiana(czatOgolna)} />);
    const w = screen.getByTestId("wymiana");
    expect(w.getAttribute("data-status")).toBe("answered");
    expect(w.getAttribute("data-zrodlo")).toBe("general");
    expect(screen.getByText("Wiedza ogólna")).toBeTruthy();
    expect(screen.queryByText("Odpowiedź z danych platformy")).toBeNull();
    expect(screen.getByText(/bez liczb z danych platformy/)).toBeTruthy();
    expect(screen.queryByTestId("kroki-agenta")).toBeNull();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    // odpowiedź z wiedzy ogólnej nie ma cyfr (walidator API, ADR-0009, „Zmiany” 39)
    expect(screen.getByTestId("tresc-odpowiedzi").textContent).not.toMatch(/\d/);
  });

  it("źródło general bez statusu answered nie zmienia etykiety", () => {
    const o = { ...czatOdmowa, source: "general" };
    expect(statusOdpowiedzi(o as unknown as ChatAnswer).etykieta).toBe("Poza zakresem czatu");
  });

  it("odmowa i niedostępność: stała treść z API, bez kroków i dowodów", () => {
    render(<OdpowiedzCzatu wymiana={wymiana(czatOdmowa)} />);
    expect(screen.getByText("Poza zakresem czatu")).toBeTruthy();
    expect(screen.queryByTestId("kroki-agenta")).toBeNull();
    // odmowa mówi, o co można pytać, i daje 3 przykładowe pytania
    expect(screen.getByTestId("tresc-odpowiedzi").textContent).toContain(
      "Czat odpowiada na pytania o rynek i ceny",
    );
    expect(screen.getByTestId("tresc-odpowiedzi").textContent).not.toContain("obserwowanej");
    // jeden zestaw przykładów: te same pytania w tekście odmowy z API i w podpowiedzi pola
    const tresc = screen.getByTestId("tresc-odpowiedzi").textContent ?? "";
    for (const p of PRZYKLADY) expect(tresc).toContain(`„${p}”`);
    expect(screen.queryByTestId("przyklady-pytan")).toBeNull();
    render(<OdpowiedzCzatu wymiana={wymiana(czatNiedostepny)} />);
    expect(screen.getByText("Funkcja AI niedostępna")).toBeTruthy();
  });

  it("dowód aktywa bez adresu: tekst bez odnośnika; krok bez danych oznaczony", () => {
    const o = structuredClone(czatOdpowiedz) as unknown as ChatAnswer;
    o.steps = [{ tool: "ocena_aktywa", label: "Ocena aktywa", args: { symbol: "XRP" }, ok: false }];
    render(
      <OdpowiedzCzatu
        wymiana={{
          id: "3f2b8c1e-7d4a-4c9b-9e1f-2a6b5c8d0e7f",
          pytanie: "?",
          odpowiedz: o,
          adresy: {},
        }}
      />,
    );
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(screen.getByText("(brak danych)")).toBeTruthy();
    expect(opisKroku({ tool: "t", label: "Przegląd rynku", args: {}, ok: true })).toBe(
      "Przegląd rynku",
    );
  });
});

describe("limit i generator", () => {
  it("czas do kolejnej próby z Retry-After: s, min, h, brak nagłówka", () => {
    expect(opisLimitu(30, "pytanie")).toBe("Limit pytań jest wyczerpany. Kolejne pytanie za 30 s.");
    expect(opisLimitu(120, "opis")).toBe(
      "Limit opisów strategii jest wyczerpany. Kolejny opis za 2 min.",
    );
    expect(opisLimitu(61, "pytanie")).toContain("za 2 min.");
    expect(opisLimitu(7200, "pytanie")).toContain("za 2 h.");
    expect(opisLimitu(0, "pytanie")).toContain("za 0 s.");
    expect(opisLimitu(undefined, "pytanie")).toContain("będzie możliwe później");
    // szablony generatora ze słownika: po polsku ten sam tekst, po angielsku bez polskich liter
    expect(opisLimitu(120, "opis", LAB.generator.limit)).toBe(opisLimitu(120, "opis"));
    expect(opisLimitu(120, "opis", LAB_EN.generator.limit)).toBe(
      "The strategy description limit has been used up. The next description in 2 min.",
    );
  });

  it("podgląd konfiguracji: aktywo, okres, parametry w procentach, koszty", () => {
    const z = szkicGotowy.request as BacktestRequest;
    const w = Object.fromEntries(wierszePodgladu(z, AKTYWA, LAB));
    expect(w.Aktywo).toBe("ETH");
    expect(w.Strategia).toBe("Przecięcie EMA");
    expect(w["EMA szybka / wolna"]).toBe("20 / 50 świec 1 h");
    expect(w["Stop loss"]).toBe("5,00%");
    expect(w["Take profit"]).toBe("brak");
    expect(w["Kapitał początkowy"]).toBe("10 000,00 USDT");
    expect(w.Prowizja).toBe("0,100%");
    const en = Object.fromEntries(wierszePodgladu(z, AKTYWA, LAB_EN));
    expect(en.Strategy).toBe("EMA crossover");
    expect(en["Fast / slow EMA"]).toBe("20 / 50 (1 h candles)");
    expect(en["Take profit"]).toBe("none");
  });

  it("podgląd: wartości domyślne, próg oceny, aktywo spoza listy", () => {
    const z = {
      asset_id: "00000000-0000-0000-0000-000000000000",
      start: "2026-01-01T00:00:00Z",
      end: "2026-02-01T00:00:00Z",
      strategy: { type: "assessment_threshold" },
    } as BacktestRequest;
    const w = Object.fromEntries(wierszePodgladu(z, AKTYWA, LAB));
    expect(w.Aktywo).toBe("aktywo spoza listy");
    expect(w["Próg wejścia (szansa wzrostu)"]).toBe("55,0%");
    expect(w["Kapitał początkowy"]).toBe("10 000,00 USDT");
    expect(etykietaPola("strategy.slow", LAB.generator.pola)).toBe("wolna EMA");
    expect(etykietaPola("costs.taker_fee", LAB.generator.pola)).toBe("prowizja");
    expect(etykietaPola("nieznane.pole", LAB.generator.pola)).toBe("nieznane.pole");
    expect(etykietaPola("toString", LAB.generator.pola)).toBe("toString");
    expect(etykietaPola("strategy.slow", LAB_EN.generator.pola)).toBe("slow EMA");
  });
});
