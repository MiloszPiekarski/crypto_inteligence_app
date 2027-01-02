import { describe, expect, it } from "vitest";
import { agent, jakoscDanych, rezim, zEtykietamiAgentow } from "@/lib/etykiety";
import { opisaneFakty } from "@/lib/fakty";
import { koniecSwiecy } from "@/lib/format";
import { domyslne, liczbaZPola, sprawdz } from "@/lib/laboratorium";
import { bezRozliczen, podsumowanieMetod, wierszeMetod } from "@/lib/metody";
import {
  cenyScenariuszy,
  czyAktualna,
  historiaDoOceny,
  strataProsta,
  zwrotProsty,
} from "@/lib/ocena";
import { pasuje, podsumowanie, wiersze } from "@/lib/przeglad";
import { BEZ_SPRAWDZONEJ_TRAFNOSCI } from "@/lib/sygnaly";
import { brakujaceCzasy, KROK_MS, luki, seriaWskaznika, swieceRosnaco } from "@/lib/wykresy";
import pl from "@/messages/pl.json";
import {
  AGENCI,
  dowod,
  METRYKI_RYZYKO,
  METRYKI_TREND,
  PRZEGLAD,
  pozycja,
  SWIECE,
  TERAZ,
} from "@/test/dane";

/** Komunikaty walidacji po polsku (słownik; akcja serwera podaje słownik języka żądania). */
const BLEDY = pl.laboratorium.bledy;

describe("etykiety zamiast nazw technicznych (przekazane z E9)", () => {
  it("każdy agent z API ma etykietę po polsku", () => {
    for (const a of AGENCI) expect(agent(a.name)).not.toContain(a.name);
  });
  it("nieznana nazwa jest pokazana jawnie, nie zgadywana", () => {
    expect(agent("nowy_agent")).toBe("agent „nowy_agent”");
    expect(rezim("dziwny")).toBe("nieznany („dziwny”)");
    expect(rezim(null)).toBe("brak oceny");
    expect(jakoscDanych(null)).toBe("brak informacji");
  });
  it("nazwy techniczne w tekście z API zamienia na etykiety, reszty nie rusza", () => {
    expect(zEtykietamiAgentow("Ocena bez agenta: historical (brak dowodu).")).toBe(
      "Ocena bez agenta: Historyczny (analogie) (brak dowodu).",
    );
    expect(
      zEtykietamiAgentow("Dane rynkowe pary BTC/USDT są nieaktualne (status: stale), więc …"),
    ).toBe("Dane rynkowe pary BTC/USDT są nieaktualne (stan danych: nieaktualne), więc …");
    expect(zEtykietamiAgentow("(status: degraded)")).toBe("(stan danych: niepełne)");
    expect(zEtykietamiAgentow("(status: nieznany)")).toBe("(status: nieznany)");
    expect(zEtykietamiAgentow("Agenci trend, ml_forecaster i risk.")).toBe(
      "Agenci Trend, Model ML i Ryzyko i zmienność.",
    );
    const bezNazw = "Szansa wzrostu w 24 h (52%) jest blisko rzutu monetą.";
    expect(zEtykietamiAgentow(bezNazw)).toBe(bezNazw);
    expect(zEtykietamiAgentow("trendy i riskant")).toBe("trendy i riskant");
  });
});

describe("ocena: aktualność i scenariusze", () => {
  it("ocena starsza niż 2 h nie jest aktualna; równo 2 h jeszcze jest", () => {
    const asOf = "2026-12-05T11:00:00Z";
    expect(czyAktualna(asOf, new Date("2026-12-05T13:00:00Z"))).toBe(true);
    expect(czyAktualna(asOf, new Date("2026-12-05T13:00:00.001Z"))).toBe(false);
    expect(czyAktualna("nie-data", TERAZ)).toBe(false);
  });
  it("kwantyle to zwroty logarytmiczne: cena = zamknięcie · exp(q)", () => {
    const ceny = cenyScenariuszy(100, {
      q05: Math.log(0.9),
      q25: -0.01,
      q50: 0,
      q75: 0.01,
      q95: Math.log(1.1),
    });
    expect(ceny.q05).toBeCloseTo(90, 9);
    expect(ceny.q50).toBe(100);
    expect(ceny.q95).toBeCloseTo(110, 9);
  });
});

describe("przegląd rynku", () => {
  it("prawdziwe dane: 20 par, podsumowanie zgodne z licznikami", () => {
    const w = wiersze(PRZEGLAD.items, TERAZ);
    const p = podsumowanie(w);
    expect(w).toHaveLength(20);
    expect(p.rosnace + p.spadajace + p.bezZmiany + p.bezDanychZmiany).toBe(20);
    expect(p.ryzyko.niskie + p.ryzyko.podwyższone + p.ryzyko.wysokie + p.bezOceny).toBe(20);
    expect(p.rezimBtc).toBe("high_volatility");
  });
  it("braki: zmiana null, ocena null, ocena starsza niż 2 h, dane nieaktualne", () => {
    const w = wiersze(
      [
        pozycja("BTC", { change_24h: null, volume_24h: null }),
        pozycja("ETH", { assessment: null }),
        pozycja("SOL", { dq_status: "stale" }),
        pozycja("ADA", { dq_status: "down", change_24h: 0.00001 }),
        pozycja("XRP", { dq_status: null, change_24h: 0.05 }),
      ],
      new Date("2026-12-05T14:00:00Z"),
    );
    const p = podsumowanie(w);
    expect(w.map((x) => x.ocena)).toEqual([null, null, null, null, null]);
    expect(w[0]?.ocenaWygasla).toBe("2026-12-05T11:00:00Z");
    expect(w[1]?.ocenaWygasla).toBeNull();
    expect(w.map((x) => x.wyszarzony)).toEqual([false, false, true, true, false]);
    expect(p).toMatchObject({
      bezDanychZmiany: 1,
      bezZmiany: 1,
      rosnace: 1,
      bezOceny: 5,
      rezimBtcZnany: false,
    });
    expect(p.daneAktualne).toBe(2);
  });
  it("pusta lista nie wywraca podsumowania", () => {
    expect(podsumowanie([])).toMatchObject({ pary: 0, ostatniaSwieca: null, rezimBtc: null });
  });
  it("filtr po symbolu i nazwie, bez rozróżniania wielkości liter", () => {
    const [btc] = wiersze([pozycja("BTC")], TERAZ);
    if (!btc) throw new Error("brak wiersza");
    expect(pasuje(btc, " bit ")).toBe(true);
    expect(pasuje(btc, "BTC")).toBe(true);
    expect(pasuje(btc, "eth")).toBe(false);
    expect(pasuje(btc, "")).toBe(true);
  });
});

describe("dane wykresów", () => {
  it("świece rosnąco w czasie, liczby z napisów", () => {
    const s = swieceRosnaco(SWIECE);
    expect(s).toHaveLength(SWIECE.length);
    expect(s.every((x, i) => i === 0 || x.ts > (s[i - 1]?.ts ?? 0))).toBe(true);
    expect(luki(s, KROK_MS["1h"])).toEqual([]);
  });
  it("luka jest jawna: zakres i liczba brakujących świec, bez dorabiania wartości", () => {
    const s = swieceRosnaco(SWIECE).filter((_, i) => i < 10 || i > 12);
    const l = luki(s, KROK_MS["1h"]);
    expect(l).toHaveLength(1);
    expect(l[0]?.brakuje).toBe(3);
    expect(brakujaceCzasy(l, KROK_MS["1h"])).toHaveLength(3);
    expect(l[0]?.do).toBe(s[10]?.ts);
  });
  it("wskaźnik bez wartości zostaje pusty (null), nie zero", () => {
    const seria = seriaWskaznika(
      [
        {
          ts: "2026-12-05T11:00:00Z",
          ema_20: 2,
          ema_50: null,
          bb_lower: null,
          bb_middle: null,
          bb_upper: null,
          rsi_14: 0,
        },
        {
          ts: "2026-12-05T10:00:00Z",
          ema_20: null,
          ema_50: null,
          bb_lower: null,
          bb_middle: null,
          bb_upper: null,
          rsi_14: null,
        },
      ],
      "ema_20",
    );
    expect(seria.map((p) => p.wartosc)).toEqual([null, 2]);
  });
  it("puste dane", () => {
    expect(swieceRosnaco([])).toEqual([]);
    expect(luki([], 1)).toEqual([]);
  });
});

describe("fakty z dowodu", () => {
  it("znane klucze mają opis i format, nieznane trafiają do szczegółów technicznych", () => {
    const f = opisaneFakty({
      adx_14: 51.4018,
      ema_20_dist: -0.04536,
      nowy_klucz: 1.23456789,
      flaga: true,
    });
    expect(f.glowne).toEqual([
      {
        klucz: "ema_20_dist",
        opis: "Cena względem średniej z 20 godzin (EMA 20)",
        wartosc: "−4,54%",
      },
      { klucz: "adx_14", opis: "Siła trendu (ADX 14, skala 0–100)", wartosc: "51,4" },
    ]);
    expect(f.techniczne).toEqual([
      { klucz: "flaga", opis: "flaga", wartosc: "tak" },
      // recenzja E12-2, W1: liczba spoza listy dozwolonych (lib/quant.ts) bez liczby
      { klucz: "nowy_klucz", opis: "nowy_klucz", wartosc: pl.etykiety.bezPrzegladu },
    ]);
  });
  it("recenzja S26, B1: szanse stanu rynku bez liczby przy każdej wartości", () => {
    const f = opisaneFakty({
      p_up_state_trend_up: 0.49,
      p_up_state_crisis: 0.31,
      prob_trend_up: 0.52,
      prob_crisis: 0.12,
    });
    const wartosc = (k: string) =>
      [...f.glowne, ...f.techniczne].find((x) => x.klucz === k)?.wartosc;
    for (const k of ["p_up_state_trend_up", "p_up_state_crisis", "prob_trend_up", "prob_crisis"]) {
      expect(wartosc(k)).toBe(BEZ_SPRAWDZONEJ_TRAFNOSCI);
    }
  });
  it("prawdziwy dowód agenta Reżim: reżim słowem", () => {
    const f = opisaneFakty(dowod("regime").facts);
    expect(f.glowne.find((x) => x.klucz === "regime")?.wartosc).toBe("wysoka zmienność");
  });
});

describe("formularz Laboratorium", () => {
  const AKTYWO = "2aa59170-4043-1bce-2e3f-7dec46717990";
  const teraz = new Date("2026-12-05T12:34:00Z");
  it("wartości domyślne: ostatnie 2 lata, kup i trzymaj, poprawne żądanie", () => {
    const p = domyslne(AKTYWO, teraz);
    expect(p).toMatchObject({ od: "2024-12-05", do: "2026-12-05", strategia: "buy_and_hold" });
    const s = sprawdz(p, teraz, BLEDY);
    expect(s).toEqual({
      ok: true,
      zadanie: {
        asset_id: AKTYWO,
        start: "2024-12-05T00:00:00Z",
        end: "2026-12-05T00:00:00Z",
        initial_capital: 10000,
        costs: { taker_fee: 0.001, slippage: 0.0005 },
        strategy: { type: "buy_and_hold" },
      },
    });
  });
  it("domyślny początek nie wychodzi przed 01.01.2023", () => {
    expect(domyslne(AKTYWO, new Date("2024-06-01T00:00:00Z")).od).toBe("2023-01-01");
  });
  it("okres: przed danymi, w przyszłości, odwrócony, dłuższy niż 3 lata", () => {
    const p = domyslne(AKTYWO, teraz);
    const bledy = (z: Partial<typeof p>) => {
      const s = sprawdz({ ...p, ...z }, teraz, BLEDY);
      return s.ok ? {} : s.bledy;
    };
    expect(bledy({ od: "2022-12-31" }).od).toContain("01.01.2023");
    expect(bledy({ do: "2026-12-06" }).do).toContain("przyszłości");
    expect(bledy({ od: "2026-12-05" }).do).toContain("późniejszy");
    expect(bledy({ od: "2023-01-01" }).do).toContain("3 lata");
    expect(bledy({ od: "2023-12-05" })).toEqual({});
    expect(bledy({ od: "2023-02-30" }).od).toContain("RRRR-MM-DD");
    expect(bledy({ aktywo: "BTC" }).aktywo).toBeDefined();
  });
  it("EMA: zakresy, szybka < wolna, SL i TP opcjonalne w procentach", () => {
    const p = { ...domyslne(AKTYWO, teraz), strategia: "ema_cross" };
    const ok = sprawdz({ ...p, sl: "5", tp: "12,5" }, teraz, BLEDY);
    expect(ok.ok && ok.zadanie.strategy).toEqual({
      type: "ema_cross",
      fast: 20,
      slow: 50,
      stop_loss: 0.05,
      take_profit: 0.125,
      direction: "long",
    });
    const zle = sprawdz(
      { ...p, emaSzybka: "50", emaWolna: "20", sl: "100", tp: "-1" },
      teraz,
      BLEDY,
    );
    expect(zle.ok).toBe(false);
    expect(!zle.ok && Object.keys(zle.bledy).sort()).toEqual(["emaWolna", "sl", "tp"]);
    const ulamek = sprawdz({ ...p, emaSzybka: "2.5", emaWolna: "1e3" }, teraz, BLEDY);
    expect(!ulamek.ok && Object.keys(ulamek.bledy).sort()).toEqual(["emaSzybka", "emaWolna"]);
  });
  it("próg oceny: procenty na ułamki, koniec nie wyżej niż początek", () => {
    const p = { ...domyslne(AKTYWO, teraz), strategia: "assessment_threshold" };
    const ok = sprawdz(p, teraz, BLEDY);
    expect(ok.ok && ok.zadanie.strategy).toEqual({
      type: "assessment_threshold",
      enter_above: 0.55,
      exit_below: 0.5,
      direction: "long",
    });
    const zle = sprawdz({ ...p, progStart: "40", progKoniec: "60" }, teraz, BLEDY);
    expect(!zle.ok && zle.bledy.progKoniec).toBeDefined();
    expect(sprawdz({ ...p, progStart: "100" }, teraz, BLEDY).ok).toBe(false);
  });
  it("liczby z pola: przecinek i kropka, nic poza cyframi", () => {
    expect(liczbaZPola("0,05")).toBe(0.05);
    expect(liczbaZPola(" 12.5 ")).toBe(12.5);
    for (const zle of ["", "abc", "1e3", "-1", "1,2,3", "0x10", "Infinity"])
      expect(liczbaZPola(zle)).toBeNull();
    expect(
      sprawdz({ ...domyslne(AKTYWO, teraz), prowizja: "2", strategia: "inna" }, teraz, BLEDY).ok,
    ).toBe(false);
  });
});

describe("metody i wiarygodność", () => {
  const metryki = { trend: METRYKI_TREND, risk: METRYKI_RYZYKO };
  it("przewaga nad punktem odniesienia tylko dla agentów z Brierem i wystarczającą liczbą prognoz", () => {
    const w = wierszeMetod(AGENCI, metryki, "historia");
    const trend = w.find((x) => x.nazwa === "trend");
    const ryzyko = w.find((x) => x.nazwa === "risk");
    expect(trend?.przewaga).toBeCloseTo(
      (0.24995116049282118 - 0.2504136719467916) / 0.24995116049282118,
      12,
    );
    expect(ryzyko?.blok).not.toBeNull();
    expect(ryzyko?.przewaga).toBeNull();
    expect(w.find((x) => x.nazwa === "regime")).toMatchObject({ blok: null, n: 0, minimum: 30 });
    expect(podsumowanieMetod(w)).toEqual({ lepsi: 0, oceniani: 1 });
    expect(bezRozliczen(w)).toBe(false);
  });
  it("za mało rozliczonych prognoz: brak metryk, liczba i minimum zostają", () => {
    const malo = { ...METRYKI_TREND, live: { ...METRYKI_TREND.live, n: 12, enough: false } };
    const w = wierszeMetod(AGENCI, { trend: malo }, "zywo");
    expect(w.find((x) => x.nazwa === "trend")).toMatchObject({
      blok: null,
      n: 12,
      minimum: 30,
      przewaga: null,
    });
  });
  it("Ledger bez rozliczeń", () => {
    expect(bezRozliczen(wierszeMetod(AGENCI, {}, "zywo"))).toBe(true);
  });
});

describe("zwroty logarytmiczne na proste (D13)", () => {
  it("wartości referencyjne liczone ręcznie", () => {
    // exp(−0,1) − 1 = −0,0951626; exp(0,1) − 1 = 0,1051709; 1 − exp(−0,05) = 0,0487706
    expect(zwrotProsty(-0.1)).toBeCloseTo(-0.0951626, 7);
    expect(zwrotProsty(0.1)).toBeCloseTo(0.1051709, 7);
    expect(zwrotProsty(0)).toBe(0);
    expect(strataProsta(0.05)).toBeCloseTo(0.0487706, 7);
    // strata prosta = −(zwrot prosty) tej samej wielkości ze znakiem przeciwnym
    expect(strataProsta(0.2)).toBeCloseTo(-zwrotProsty(-0.2), 12);
  });
});

describe("historia pod stożek scenariuszy (audyt E12b, nr 2)", () => {
  const H = 3_600_000;
  const t0 = Date.parse("2026-12-05T00:00:00Z");
  const sw = (i: number, close = 100 + i) => ({
    ts: t0 + i * H,
    open: close,
    high: close,
    low: close,
    close,
  });
  const swiece = Array.from({ length: 100 }, (_, i) => sw(i));

  it("ostatnia świeca kończy się w as_of; późniejsze świece nie są bazą", () => {
    const asOf = new Date(t0 + 80 * H).toISOString(); // świeca 79 kończy się w as_of
    const h = historiaDoOceny(swiece, asOf);
    expect(h?.at(-1)?.close).toBe(179);
    expect(h).toHaveLength(72);
    expect(h?.[0]?.ts).toBe(t0 + 8 * H);
  });

  it("brak świecy kończącej się w as_of (luka) daje null, nie wcześniejszą cenę", () => {
    const zLuka = swiece.filter((s) => s.ts !== t0 + 79 * H);
    expect(historiaDoOceny(zLuka, new Date(t0 + 80 * H).toISOString())).toBeNull();
    expect(historiaDoOceny(swiece, "nie-data")).toBeNull();
    expect(historiaDoOceny([], new Date(t0).toISOString())).toBeNull();
  });
});

describe("aktualność oceny (audyt E12b, nr 14)", () => {
  const teraz = new Date("2026-12-05T12:00:00Z");
  it("2 h wstecz tak, więcej nie; z przyszłości nie (poza 5 min tolerancji zegara)", () => {
    expect(czyAktualna("2026-12-05T10:00:00Z", teraz)).toBe(true);
    expect(czyAktualna("2026-12-05T09:59:59Z", teraz)).toBe(false);
    expect(czyAktualna("2026-12-05T12:04:00Z", teraz)).toBe(true);
    expect(czyAktualna("2026-12-05T13:00:00Z", teraz)).toBe(false);
    expect(czyAktualna("zła data", teraz)).toBe(false);
  });
});

describe("koniec świecy (audyt E12b, nr 13)", () => {
  it("świeca 15:00 kończy się o 16:00 UTC", () => {
    expect(koniecSwiecy("2026-12-05T15:00:00Z")).toBe("2026-12-05T16:00:00.000Z");
    expect(koniecSwiecy("2026-12-05T20:00:00Z", 4)).toBe("2026-12-06T00:00:00.000Z");
  });
});

// Drugi audyt E12b, U6: granice z obu stron dla porównań, przy których mutacje przeżyły
// (numery M z tabeli mutacji w docs/recenzje/E12b-audyt-2.md).
describe("granice (drugi audyt E12b, U6)", () => {
  const AKTYWO = "2aa59170-4043-1bce-2e3f-7dec46717990";
  const teraz = new Date("2026-12-05T12:34:00Z");
  const bledy = (z: Partial<ReturnType<typeof domyslne>>) => {
    const s = sprawdz({ ...domyslne(AKTYWO, teraz), ...z }, teraz, BLEDY);
    return s.ok ? {} : s.bledy;
  };
  it("M11: ocena z przyszłości dokładnie 5 min jeszcze aktualna, sekundę dalej nie", () => {
    const t = new Date("2026-12-05T12:00:00Z");
    expect(czyAktualna("2026-12-05T12:05:00Z", t)).toBe(true);
    expect(czyAktualna("2026-12-05T12:05:01Z", t)).toBe(false);
  });
  it("M20: „p_up” i „bez p_up” w tekstach API po polsku", () => {
    expect(zEtykietamiAgentow("Strategia bez p_up w 3 godzinach.")).toBe(
      "Strategia bez szansy wzrostu w 3 godzinach.",
    );
    expect(zEtykietamiAgentow("Próg dotyczy p_up oceny.")).toBe(
      "Próg dotyczy szansa wzrostu oceny.",
    );
  });
  it("M26: „Dane do” z najnowszej świecy przeglądu, nie z pierwszej ani najstarszej", () => {
    const w = wiersze(
      [
        pozycja("BTC", { ts: "2026-12-05T10:00:00Z" }),
        pozycja("ETH", { ts: "2026-12-05T12:00:00Z" }),
        pozycja("SOL", { ts: "2026-12-05T11:00:00Z" }),
      ],
      TERAZ,
    );
    expect(podsumowanie(w).ostatniaSwieca).toBe("2026-12-05T12:00:00Z");
  });
  it("M28: przewaga dokładnie 0 nie jest „lepsza”", () => {
    const remis = {
      ...METRYKI_TREND,
      walk_forward: {
        ...(METRYKI_TREND.walk_forward as NonNullable<typeof METRYKI_TREND.walk_forward>),
        brier: 0.25,
        brier_baseline_freq: 0.25,
      },
    };
    const w = wierszeMetod(AGENCI, { trend: remis }, "historia");
    expect(w.find((x) => x.nazwa === "trend")?.przewaga).toBe(0);
    expect(podsumowanieMetod(w)).toEqual({ lepsi: 0, oceniani: 1 });
  });
  it("M32: kwantyle zwrotu modelu ML jako zwrot prosty (D13): ln 0,9 → −10,00%", () => {
    const { glowne } = opisaneFakty({ q10_ret_24h: Math.log(0.9), q90_ret_24h: Math.log(1.1) });
    expect(glowne.map((f) => f.wartosc)).toEqual(["−10,00%", "10,00%"]);
  });
  it("M39: okres dokładnie 1096 dni dozwolony, 1097 nie", () => {
    expect(bledy({ od: "2023-12-04", do: "2026-12-04" })).toEqual({});
    expect(bledy({ od: "2023-12-03", do: "2026-12-04" }).do).toContain("3 lata");
  });
  it("M41: prowizja i poślizg dokładnie 1% dozwolone, powyżej nie", () => {
    const s = sprawdz({ ...domyslne(AKTYWO, teraz), prowizja: "1", poslizg: "1" }, teraz, BLEDY);
    expect(s.ok && s.zadanie.costs).toEqual({ taker_fee: 0.01, slippage: 0.01 });
    expect(bledy({ prowizja: "1,01" }).prowizja).toBeDefined();
  });
  it("M42, M45: EMA szybka do 500 włącznie; SL i TP równe 0 odrzucone", () => {
    const ema = { strategia: "ema_cross", emaWolna: "1000" };
    expect(bledy({ ...ema, emaSzybka: "500" })).toEqual({});
    expect(bledy({ ...ema, emaSzybka: "501" }).emaSzybka).toBeDefined();
    expect(bledy({ ...ema, emaWolna: "1001" }).emaWolna).toBeDefined();
    expect(bledy({ ...ema, emaSzybka: "2", emaWolna: "3" })).toEqual({});
    expect(bledy({ ...ema, sl: "0" }).sl).toBeDefined();
    expect(bledy({ ...ema, tp: "0" }).tp).toBeDefined();
    expect(bledy({ ...ema, sl: "99,9", tp: "999" })).toEqual({});
  });
  it("M43: próg końca równy progowi początku dozwolony, wyższy nie", () => {
    const prog = { strategia: "assessment_threshold" };
    expect(bledy({ ...prog, progStart: "55", progKoniec: "55" })).toEqual({});
    expect(bledy({ ...prog, progStart: "55", progKoniec: "55,1" }).progKoniec).toBeDefined();
  });
});
