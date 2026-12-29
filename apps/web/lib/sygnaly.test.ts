import { describe, expect, it } from "vitest";
import przyszlosc7 from "@/e2e/fixtures/future-BTC-7d.json";
import przyszlosc from "@/e2e/fixtures/future-BTC-24h.json";
import przyszloscEth from "@/e2e/fixtures/future-ETH-24h.json";
import dziennikKw from "@/e2e/fixtures/quarterly-ledger.json";
import dziennikKwBrak from "@/e2e/fixtures/quarterly-ledger-brak.json";
import sygnal from "@/e2e/fixtures/signal-BTC.json";
import sygnalyTeraz from "@/e2e/fixtures/signals.json";
import sygnalyBrak from "@/e2e/fixtures/signals-brak.json";
import { procent } from "@/lib/format";
import { stanNiepotwierdzony } from "@/lib/stanTestu";
import {
  BADANIA,
  BEZ_POTWIERDZENIA,
  carryLataSlowami,
  carryNaZywo,
  carryTreningSlowami,
  carryTypSlowami,
  cienSlowami,
  czynnosc,
  DNI_POTWIERDZENIA,
  dataDnia,
  dziennikKwartalnySlowami,
  kapitalZCiasteczka,
  kontraktyOdmiana,
  krokiCarry,
  krokiKwartalne,
  krokiPlanu,
  kwartalneRyzyko,
  kwartalnyBrak,
  kwartalnySlowami,
  najgorszeWejscie,
  naZywo,
  naZywoTypu,
  ocenialny,
  POWODY,
  pewneNaMiesiac,
  pewnePrognozy,
  potwierdzonaNaZywo,
  powodyTypu,
  prognozaFundingu,
  prognozOdmiana,
  publikacjaMakro,
  STAN_CIENIA,
  sprawdzenieSlowami,
  stawkaFundingu,
  szansaDotkniecia,
  szansaSlowami,
  trafnoscTypu,
  wielkoscPozycji,
  wynikProcent,
  zastrzezenieStopu,
  zmianaDo,
} from "@/lib/sygnaly";
import type {
  FutureChart,
  QuarterlyLedger,
  ShadowHypothesis,
  SignalsNow,
  SignalTypeInfo,
  TouchChance,
  TradeSignal,
} from "@/lib/typy";

const s = sygnal.signal as TradeSignal;
const SIATKA: TouchChance[] = [
  { move: 0.01, down: 0.6, up: 0.62 },
  { move: 0.02, down: 0.3, up: 0.33 },
  { move: 0.05, down: 0.05, up: 0.06 },
];

describe("sygnały w panelu", () => {
  it("wielkość pozycji jak position_size w silniku (ręczne przeliczenie)", () => {
    // 10 000 · 1% / (100 − 95 + 100 · 0,003) = 100 / 5,3; strata na stopie z kosztami = 100
    expect(wielkoscPozycji(10_000, 0.01, 100, 95)).toBeCloseTo(100 / 5.3, 12);
    // stop bardzo blisko: ryzyko dałoby 1000 sztuk, ale bez dźwigni najwyżej 100
    expect(wielkoscPozycji(10_000, 0.01, 100, 99.9)).toBeCloseTo(100, 12);
    expect(wielkoscPozycji(10_000, 0.01, 100, 100)).toBeNull();
    expect(wielkoscPozycji(0, 0.01, 100, 95)).toBeNull();
    expect(wielkoscPozycji(10_000, 2, 100, 95)).toBeNull();
  });

  it("kroki planu z liczbami z API, ilość z kapitału", () => {
    const kroki = krokiPlanu(s, "UTC", { kapital: 10_000, ryzyko: 0.01 });
    expect(kroki[0]).toContain("BTC/USDT");
    expect(kroki[1]).toContain("kupna z limitem");
    expect(kroki.join(" ")).toContain("Zamknij pozycję najpóźniej");
    const q = wielkoscPozycji(10_000, 0.01, najgorszeWejscie(s), s.stop) as number;
    expect(kroki.at(-1)).toContain(String(Number(q.toPrecision(6))).replace(".", ","));
    expect(krokiPlanu(s, "UTC", null)).toHaveLength(5);
    expect(krokiPlanu({ ...s, side: "short" }, "UTC", null)[1]).toContain("Jeśli masz BTC");
    expect(czynnosc("long")).toBe("Kup");
    expect(czynnosc("short")).toBe("Sprzedaj");
    // short: najgorsze wejście to dolna granica strefy (cena decyzji), najbliżej stopu
    const krotki = { ...s, side: "short" as const, stop: s.price * 1.04 };
    expect(najgorszeWejscie(krotki)).toBe(s.entry_low);
  });

  it("pewność sygnału z atrapy nie jest w okolicy 50% (warunek właściciela)", () => {
    expect(s.confidence).toBeGreaterThanOrEqual(0.6);
    expect(s.expected_net).toBeGreaterThan(0);
  });

  it("szansa dotknięcia: interpolacja w siatce i granice poza nią", () => {
    expect(szansaDotkniecia(SIATKA, 0.015, "down")).toEqual({ rodzaj: "wartosc", p: 0.45 });
    expect(szansaDotkniecia(SIATKA, 0.02, "up")).toEqual({ rodzaj: "wartosc", p: 0.33 });
    expect(szansaDotkniecia(SIATKA, 0.005, "down")).toEqual({ rodzaj: "ponad", p: 0.6 });
    expect(szansaDotkniecia(SIATKA, 0.2, "down")).toEqual({ rodzaj: "ponizej", p: 0.05 });
    expect(szansaDotkniecia(SIATKA, 0, "down")).toBeNull();
    expect(szansaSlowami({ rodzaj: "wartosc", p: 0.346 })).toBe("około 35%");
    expect(szansaSlowami({ rodzaj: "ponad", p: 0.6 })).toBe("co najmniej 60%");
    expect(szansaSlowami({ rodzaj: "ponizej", p: 0.05 })).toBe("najwyżej 5%");
  });

  it("siatka z API maleje z odległością (atrapa z prawdziwej symulacji)", () => {
    const t = przyszlosc.touch as TouchChance[];
    for (let i = 1; i < t.length; i++) {
      expect((t[i] as TouchChance).down).toBeLessThanOrEqual((t[i - 1] as TouchChance).down);
    }
  });

  it("procenty i ciasteczko kapitału", () => {
    expect(zmianaDo(100, 105)).toBeCloseTo(0.05, 12);
    expect(wynikProcent(Math.log(1.1))).toBeCloseTo(0.1, 12);
    expect(kapitalZCiasteczka("5000:0.02")).toEqual({ kapital: 5000, ryzyko: 0.02 });
    expect(kapitalZCiasteczka("5000:0.5")).toBeNull();
    expect(kapitalZCiasteczka("-1:0.01")).toBeNull();
    expect(kapitalZCiasteczka("abc")).toBeNull();
    expect(kapitalZCiasteczka(undefined)).toBeNull();
  });
});

describe("tabela typów: tylko liczby z dość dużej próby (audyt 14.12.2026, B1, W1)", () => {
  const teraz = sygnalyBrak as unknown as SignalsNow;
  const pierwszy = teraz.types[0] as SignalTypeInfo;
  const typ = (o: Partial<SignalTypeInfo>): SignalTypeInfo => ({ ...pierwszy, ...o });

  it("przy mniej niż 30 sygnałach zamiast trafności pisze „za mało sygnałów”", () => {
    const t = typ({ walk_forward_n: 13, walk_forward_hit_rate: 0.846, walk_forward_mean_p: 0.95 });
    expect(trafnoscTypu(t, 30)).toBe("za mało sygnałów (13 z 30)");
    expect(trafnoscTypu(t, 30)).not.toContain("%");
    expect(ocenialny(13, 30)).toBe(false);
  });

  it("od 30 sygnałów: trafność i to, co obiecywał model", () => {
    const t = typ({ walk_forward_n: 48, walk_forward_hit_rate: 0.3125, walk_forward_mean_p: 0.83 });
    expect(trafnoscTypu(t, 30)).toBe("31% (model obiecywał 83%)");
  });

  it("powody wyłączenia z API słowami, bez wymyślania", () => {
    const t = typ({
      walk_forward_n: 40,
      disabled_reasons: ["pewnosc_zawyzona", "wynik_niedodatni"],
    });
    expect(powodyTypu(t, 30)).toBe("trafia rzadziej, niż obiecuje model; brak zysku po kosztach");
    expect(powodyTypu(typ({ walk_forward_n: 40, disabled_reasons: [] }), 30)).toBe(
      "spełnia warunki testu",
    );
    // przy n < 30 tylko „za mało sygnałów”: inne warunki z 6 sygnałów nic nie mówią (D1)
    const malo = typ({
      walk_forward_n: 6,
      disabled_reasons: ["za_malo_sygnalow", "trafnosc_ponizej_progu"],
    });
    expect(powodyTypu(malo, 30)).toBe("za mało sygnałów do oceny (6 z 30)");
    for (const t2 of teraz.types) {
      expect(t2.status === "wyłączony").toBe(t2.disabled_reasons.length > 0);
    }
  });

  it("na żywo: bez trafności poniżej progu", () => {
    expect(naZywoTypu(typ({ live_settled: 0 }), 30)).toBe("brak");
    expect(naZywoTypu(typ({ live_settled: 2, live_hit_rate: 0.5 }), 30)).toBe(
      "rozliczone: 2 (za mało do oceny, potrzeba 30)",
    );
    expect(naZywoTypu(typ({ live_settled: 31, live_hit_rate: 0.61 }), 30)).toBe("31, trafność 61%");
  });

  it("okres testu z API po polsku", () => {
    expect(dataDnia(teraz.walk_forward_from)).toBe("01.01.2024");
    expect(dataDnia("2026-12-04")).toBe("04.12.2026");
  });
});

describe("wykres przyszłości: wynik sprawdzenia na danych z API (audyt W2)", () => {
  it("podaje zmierzone pokrycie i błąd szans, nie ogólne „9 na 10”", () => {
    const f = przyszlosc as unknown as FutureChart;
    const t = sprawdzenieSlowami(f.checked, 24);
    expect(t).toContain("01.01.2024–17.12.2026");
    expect(t).toContain(`w ${procent(f.checked.coverage_90, 0)} przypadków (cel 90%)`);
    expect(t).toContain(`w wąskim w ${procent(f.checked.coverage_50, 0)}`);
    expect(t).toContain("po 24 godzinach");
    expect(t).toContain(`${f.checked.pairs} par`);
    expect(t).toContain("niedoszacowany");
    expect(t).not.toContain(".."); // skrót „pkt proc.” kończy zdanie, bez drugiej kropki
    // S27c: po kalibracji błąd z testu zamiast „dolnej granicy”; bez kalibracji dolna granica
    expect(zastrzezenieStopu(f.checked, true)).toContain("Szanse są skalibrowane");
    expect(zastrzezenieStopu(f.checked, true)).not.toContain("dolną granicę");
    expect(zastrzezenieStopu(f.checked, false)).toContain("dolną granicę");
  });
});

describe("wachlarz w stanie rynku bez potwierdzenia (S27e)", () => {
  const f = przyszlosc7 as unknown as FutureChart;
  it("bez stanu albo w stanie potwierdzonym: nic nie zmienia", () => {
    expect(stanNiepotwierdzony({ ...f, regime_check: null })).toBeNull();
    const ok = {
      regime: "range",
      days: 1014,
      coverage_90: 0.9028,
      touch_max_abs_error: 0.0261,
      reliable: true,
    } as const;
    expect(stanNiepotwierdzony({ ...f, regime_check: ok })).toBeNull();
  });
  it("w trendzie wzrostowym: pokrycie zmierzone w stanie zamiast „90%”, bez szans dotknięcia", () => {
    const zly = {
      regime: "trend_up",
      days: 910,
      coverage_90: 0.8368,
      touch_max_abs_error: 0.0727,
      reliable: false,
    } as const;
    const t = stanNiepotwierdzony({ ...f, regime_check: zly });
    expect(t?.pasmo).toContain("obejmowało w teście 84% przypadków (nie 90%)");
    expect(t?.pasmo).not.toContain("w paśmie 90%");
    expect(t?.szanse).toContain("myliły się w teście nawet o 7,3 pkt proc. (910 dni)");
    expect(t?.szanse).toContain("więc ich nie podajemy");
    expect(t?.polowa).toBe(false); // recenzja W5: bez pasma 50%
    // recenzja D4: bez kalibracji nie podajemy pokrycia pasma skalibrowanego
    expect(stanNiepotwierdzony({ ...f, recalibrated: false, regime_check: zly })?.pasmo).toBeNull();
  });
  it("bez świeżej oceny stanu (recenzja W4): bez szans dotknięcia, pasmo ogólne", () => {
    const brak = {
      regime: null,
      days: null,
      coverage_90: null,
      touch_max_abs_error: null,
      reliable: false,
    } as const;
    const t = stanNiepotwierdzony({ ...f, regime_check: brak });
    expect(t?.pasmo).toBeNull();
    expect(t?.polowa).toBe(true);
    expect(t?.szanse).toContain("Nie znamy teraz stanu rynku");
  });
});

describe("prognozy z wysoką i prawdziwą pewnością (S8, S10, conformal)", () => {
  const f24 = przyszlosc as unknown as FutureChart;
  const f7 = przyszlosc7 as unknown as FutureChart;

  it("pasmo, granice i wahania z pokryciem i najgorszym rokiem z API", () => {
    const t = pewnePrognozy(f24.confident, "BTC", 24);
    const b90 = f24.confident.bands.find((b) => b.level === 0.9);
    expect(b90).toBeDefined();
    expect(t[0]).toContain(
      "Wahania teraz: dużo niższe niż w ostatnich 30 dniach (poniżej 0,75 ich mediany",
    );
    expect(t[1]).toContain("Pasmo 90%: cena BTC za 24 godziny między");
    expect(t[1]).toContain(`trafiało w ${procent(b90?.measured ?? 0, 1)} przypadków`);
    expect(t[1]).toContain(`w najgorszym roku w ${procent(b90?.worst_year ?? 0, 1)}`);
    // S47: prognoza wahań z fikstury trafiała w teście poniżej 78%, więc jej nie ma
    expect(f24.confident.volatility_accuracy ?? 0).toBeLessThan(0.78);
    expect(t.some((x) => x.startsWith("W najbliższej dobie wahania"))).toBe(false);
    const mocna = { ...f24.confident, volatility_accuracy: 0.8 };
    expect(
      pewnePrognozy(mocna, "BTC", 24).some((x) => x.startsWith("W najbliższej dobie wahania")),
    ).toBe(true);
    // każda pokazana prognoza trzymała pewność (reguła S27 liczona w API)
    const c = f24.confident;
    for (const b of [
      ...c.bands,
      ...c.floors,
      ...c.ceilings,
      ...c.touch_floors,
      ...c.touch_ceilings,
    ]) {
      expect(b.measured).toBeGreaterThanOrEqual(b.level - 0.01 - 1e-9);
      expect(b.worst_year).toBeGreaterThanOrEqual(b.level - 0.05 - 1e-9);
    }
  });

  it("recenzja S10a, W1: dno i sufit mówią o cenie za H, dotknięcie o całej drodze", () => {
    const t = pewnePrognozy(f7.confident, "BTC", 168);
    expect(t.some((x) => /^Dolna granica 95%: za 7 dni nie niżej niż/.test(x))).toBe(true);
    expect(
      t.some((x) => x.startsWith("Granica dotknięcia 95%: w ciągu 7 dni cena ani razu poniżej")),
    ).toBe(true);
    expect(t.some((x) => x.includes("Z 95% pewnością nie spadnie poniżej"))).toBe(false);
  });

  it("recenzja S10a, D2: liczba pominiętych z API, koszyk wahań słowami", () => {
    const c = f24.confident;
    const t = pewnePrognozy(c, "BTC", 24);
    expect(c.omitted).toBeGreaterThan(0);
    expect(t.at(-1)).toContain(`Pozostałe prognozy na ten horyzont (${c.omitted}) pomijamy`);
    expect(t.at(-1)).toContain("dolnej granicy przedziału niepewności");
    expect(pewnePrognozy({ ...c, omitted: 0 }, "BTC", 24).some((x) => x.includes("pomijamy"))).toBe(
      false,
    );
    expect(pewnePrognozy({ ...c, volatility_regime: null }, "BTC", 24)).toEqual([
      "Bez prognoz z pewnością: brak pełnych 30 dni danych o wahaniach tej waluty albo pomiaru " +
        "w teście dla takich wahań.",
    ]);
  });

  it("S13: publikacja makro w horyzoncie, pominięte z jej powodu osobno od reszty", () => {
    const c = f24.confident;
    expect(c.macro_event).toBeNull();
    expect(pewnePrognozy(c, "BTC", 24).some((x) => x.includes("Fed"))).toBe(false);
    const z = {
      ...c,
      macro_event: { kind: "FOMC" as const, at: "2025-10-29T18:00:00Z" },
      macro_omitted: 2,
      omitted: c.omitted + 2,
    };
    const t = pewnePrognozy(z, "BTC", 24, "USDT", "UTC");
    expect(t).toContain(
      "W ciągu 24 godzin: decyzja Fed w sprawie stóp procentowych (FOMC), 29.10.2025, 18:00 UTC.",
    );
    expect(t[0]).toContain("gdy w horyzoncie była decyzja Fed albo dane o inflacji w USA.");
    expect(t[1]).toBe(
      "W ciągu 24 godzin: decyzja Fed w sprawie stóp procentowych (FOMC), 29.10.2025, 18:00 UTC.",
    );
    expect(t[2]).toContain("2 prognozy pomijamy z powodu publikacji: w teście, gdy w ciągu 24");
    expect(
      publikacjaMakro({ ...c, macro_unknown: true, macro_omitted: 1 }, "7 dni").at(-1),
    ).toContain("1 prognozę pomijamy z powodu nieznanego kalendarza: w teście, gdy w ciągu 7 dni");
    expect(t.at(-1)).toContain(`Pozostałe prognozy na ten horyzont (${c.omitted}) pomijamy`);
    const cpi = publikacjaMakro(
      { ...c, macro_event: { kind: "CPI", at: "2026-01-13T13:30:00Z" } },
      "24 godzin",
      "UTC",
    );
    expect(cpi).toEqual(["W ciągu 24 godzin: dane o inflacji w USA (CPI), 13.01.2026, 13:30 UTC."]);
    expect(publikacjaMakro({ ...c, macro_unknown: true }, "7 dni")[0]).toContain(
      "nie sięga końca tych 7 dni",
    );
    expect([1, 2, 4, 5, 11, 12, 22].map(prognozOdmiana)).toEqual([
      "prognozę",
      "prognozy",
      "prognozy",
      "prognoz",
      "prognoz",
      "prognoz",
      "prognozy",
    ]);
  });

  it("audyt 19.12.2026 (C6): „z X% pewnością” dopiero po 30 dniach decyzji na żywo", () => {
    const c = f24.confident;
    const b = c.bands.find((x) => x.level === 0.9);
    expect(b).toBeDefined();
    if (!b) return;
    expect(DNI_POTWIERDZENIA).toBe(30);
    const z = (dni: number) => ({
      ...c,
      bands: [{ ...b, live_cases: 20 * dni, live_hits: 18 * dni, live_days: dni }],
      floors: [],
      ceilings: [],
      touch_floors: [],
      touch_ceilings: [],
    });
    const naZywo = (dni: number | null, trafione: number, razem: number) =>
      potwierdzonaNaZywo({ ...b, live_days: dni, live_hits: trafione, live_cases: razem });
    expect(naZywo(29, 900, 1000)).toBe(false);
    expect(naZywo(30, 900, 1000)).toBe(true);
    expect(naZywo(null, 900, 1000)).toBe(false);
    // recenzja S26, W1: 30 dni nie wystarczy, gdy na żywo trafia rzadziej, niż obiecuje
    expect(naZywo(60, 880, 1000)).toBe(true); // 88% przy obietnicy 90%: w tolerancji 2 pkt
    expect(naZywo(60, 879, 1000)).toBe(false);
    expect(naZywo(60, 0, 0)).toBe(false);
    const przed = pewnePrognozy(z(29), "BTC", 24).join(" ");
    expect(przed).toContain("Pasmo 90%: cena BTC za 24 godziny między");
    expect(przed).toContain(BEZ_POTWIERDZENIA);
    expect(przed).not.toContain("pewnością");
    const po = pewnePrognozy(z(30), "BTC", 24).join(" ");
    expect(po).toContain("Z 90% pewnością cena BTC za 24 godziny będzie między");
    expect(po).toContain("30 dni decyzji");
    expect(po).not.toContain(BEZ_POTWIERDZENIA);
  });

  it("S14: wynik na żywo przy prognozie i prognozy ukryte przez strażnika osobno", () => {
    const c = f24.confident;
    const shown = [...c.bands, ...c.floors, ...c.ceilings, ...c.touch_floors, ...c.touch_ceilings];
    expect(shown.length).toBeGreaterThan(0);
    // bez dziennika: tylko test
    expect(pewnePrognozy(c, "BTC", 24).some((x) => x.includes("na żywo w ostatnich"))).toBe(false);
    const b0 = shown[0];
    if (!b0) return;
    expect(naZywo({ ...b0, live_cases: 0, live_hits: 0, live_days: 0 })).toBe("");
    expect(naZywo({ ...b0, live_cases: 200, live_hits: 185, live_days: 70 })).toBe(
      "; na żywo w ostatnich 90 dniach trafiło 185 z 200 rozliczonych (92,5%; wszystkie pary " +
        "i wahania, 70 dni decyzji, brak danych liczony jak pudło)",
    );
    expect(naZywo({ ...b0, live_cases: 3, live_hits: 2, live_days: 1 })).toContain("1 dzień");
    const z = { ...c, live_omitted: 2, omitted: c.omitted + 2 };
    const t = pewnePrognozy(z, "BTC", 24);
    expect(t).toContain(
      "2 prognozy na 24 godzin pomijamy, bo na żywo trafiały rzadziej, niż obiecują: przeszły " +
        "test, ale rozliczenia z dziennika prognoz (test sekwencyjny na prognozach zapisanych " +
        "przed faktem) pokazały mniejszą pewność. Wrócą same, gdy znów ją utrzymają.",
    );
    // „pozostałe” liczone bez ukrytych przez strażnika
    const reszta = t.filter((x) => x.startsWith("Pozostałe prognozy"));
    expect(reszta.join()).toContain(c.omitted > 0 ? `(${c.omitted})` : "");
    if (c.omitted === 0) expect(reszta).toEqual([]);
    expect(pewnePrognozy({ ...c, live_unavailable: true }, "BTC", 24)).toEqual([
      expect.stringContaining("Prognozy z pewnością chwilowo ukryte"),
    ]);
    // 30 dni: wszystkie ukryte na żywo to nie „żadna nie spełniła warunku”
    const m = c.month;
    if (!m) return;
    const hidden = pewneNaMiesiac({ ...m, omitted: 11, live_omitted: 1 }, "BTC");
    expect(hidden.some((x) => x.includes("Na 30 dni nie pokazujemy"))).toBe(false);
    expect(hidden[0]).toContain("1 prognozę na 30 dni pomijamy, bo na żywo");
    expect(hidden[1]).toContain("Pozostałe prognozy na 30 dni (10) pomijamy");
  });

  it("30 dni: gdy nic nie trzymało pewności, mówimy to wprost; inaczej tylko sprawdzone", () => {
    const m = f24.confident.month;
    expect(m).not.toBeNull();
    if (!m) return;
    expect(m.omitted).toBe(11);
    expect(pewneNaMiesiac(m, "BTC")).toEqual([
      expect.stringContaining("Na 30 dni nie pokazujemy żadnej prognozy z pewnością"),
    ]);
    expect(pewneNaMiesiac(m, "BTC")[0]).toContain(`w teście (${m.months} miesięcy`);
    const b = {
      level: 0.95,
      low: null,
      high: 120_000,
      measured: 0.96,
      cases: 9000,
      worst_year: 0.93,
      months: 35,
    };
    const z = pewneNaMiesiac({ ...m, ceilings: [b], omitted: 10 }, "BTC");
    expect(z[0]).toContain("Górna granica 95%: za 30 dni nie wyżej niż");
    expect(z[1]).toContain("Pozostałe prognozy na 30 dni (10) pomijamy");
    expect(pewneNaMiesiac(null, "BTC")).toEqual([]);
  });
});

describe("kontrakty kwartalne (S12a)", () => {
  const teraz = sygnalyTeraz as unknown as SignalsNow;
  const brak = sygnalyBrak as unknown as SignalsNow;

  it("plan: kup spot, sprzedaj kontrakt, rozliczenie, sprzedaż spotu w oknie 30 min", () => {
    const q = teraz.quarterly.find((x) => x.signal);
    expect(q).toBeDefined();
    if (!q) return;
    const k = krokiKwartalne(q, "UTC");
    expect(k[0]).toContain(`kup ${q.asset} na rynku spot`);
    expect(k[1]).toContain(`Sprzedaj kontrakt kwartalny ${q.contract}`);
    expect(k[0]).toContain("ceny z");
    expect(k[2]).toContain("co najmniej 2,5× jego wartości");
    expect(k[2]).toContain("strata krótkiej nogi przekroczy 100%");
    expect(k[5]).toContain(`najwyżej o ${procent(q.test_exit_gap, 2)}`);
    expect(k[2]).toContain(`traciła nawet ${procent(q.test_worst_short, 0)}`);
    expect(k.join(" ")).not.toContain("bez dźwigni");
    expect(k[3]).toContain("tylko jedna noga");
    expect(k[4]).toContain("średniej indeksu (kilka giełd)");
    expect(k[5]).toContain("sprzedaj spot w równych częściach między");
    const t = kwartalnySlowami(q, "UTC");
    expect(t).toContain(`Zysk znany przy wejściu: ${procent(q.locked, 2)} wartości jednej nogi`);
    // audyt 19.12.2026 (B3): zwrot na całym kapitale, arbitraż, zależne wejścia
    expect(t).toContain(
      `około ${procent(q.annual / 3.5, 1)} od całego zaangażowanego kapitału (spot plus depozyt`,
    );
    expect(t).toContain("To arbitraż: zysk wynika z cen przy wejściu");
    expect(t).toContain(`${q.test_entries} dni wejścia`);
    expect(t).toContain("niezależnych rozliczeń jest znacznie mniej niż wejść");
    const r = kwartalneRyzyko(q);
    expect(r).toContain("cały kapitał planu leży na Binance");
    expect(r).toContain("FTX");
    expect(r).toContain("PIT-38");
    expect(r).toContain(`Porównaj ${procent(q.annual / 3.5, 1)} rocznie na kapitale`);
    expect([1, 2, 4, 5, 12, 22, 34, 95].map(kontraktyOdmiana)).toEqual([
      "1 kontrakt",
      "2 kontrakty",
      "4 kontrakty",
      "5 kontraktów",
      "12 kontraktów",
      "22 kontrakty",
      "34 kontrakty",
      "95 kontraktów",
    ]);
    expect(t).toContain(`Zysk w ${procent(q.test_positive, 0)} wejść`);
    expect(q.annual).toBeGreaterThanOrEqual(q.threshold_annual);
  });

  it("brak sygnału: powód i aktualna premia", () => {
    for (const q of brak.quarterly) {
      expect(q.signal).toBe(false);
      expect(kwartalnyBrak(q)).toContain("brak sygnału");
      expect(kwartalnyBrak(q)).toContain("(próg 5%)");
    }
    const q = brak.quarterly[0];
    if (!q) throw new Error("brak atrapy");
    expect(kwartalnyBrak({ ...q, no_signal: "za_krotko", days: 9.6 })).toContain(
      `zostało 10 dni (najmniej ${q.min_days})`,
    );
    expect(kwartalnyBrak({ ...q, no_signal: "za_dlugo", days: 150 })).toContain("ponad 120 dni");
    expect(kwartalnyBrak(q)).toContain(`${q.contract} (Binance)`);
    expect(kwartalnyBrak({ ...q, exchange: "deribit", contract: "BTC-26MAR27" })).toContain(
      "BTC-26MAR27 (Deribit): brak sygnału",
    );
  });

  it("Deribit (S25): zakup i sprzedaż na Deribit, depozyt bez dopłat, wyjście 95% w oknie i reszta po", () => {
    const b = teraz.quarterly.find((x) => x.signal);
    if (!b) throw new Error("brak atrapy");
    const q: typeof b = {
      ...b,
      exchange: "deribit",
      contract_type: "inverse",
      contract: "BTC-26MAR27",
      asset: "BTC",
      exit_in_window: 0.95,
      test_exit_gap: 0.002138,
      expiry: "2027-03-26T08:00:00Z",
    };
    const k = krokiKwartalne(q, "UTC");
    expect(k).toHaveLength(7);
    expect(k[0]).toContain("Na Deribit kup BTC na rynku spot (para BTC_USDT)");
    expect(k[0]).toContain("USDT (ceny spot z Binance");
    expect(k[0]).toContain("nie na Binance");
    expect(k[1]).toContain("sprzedaj kontrakt BTC-26MAR27");
    expect(k[1]).toContain("kontrakt BTC ma wartość 10 USD");
    expect(k[1]).toContain("rozlicza się w BTC, nie w USDT");
    expect(k[2]).toContain("osobnego subkonta");
    expect(k[2]).toContain("konto nie wymaga dopłat");
    expect(k[2]).not.toContain("2,5×");
    expect(k[3]).toContain("tylko jedna noga");
    expect(k[4]).toContain("Do 26.03.2027, 07:30 UTC");
    expect(k[4]).toContain("średniej indeksu Deribit z ostatnich 30 minut");
    // recenzja B1/B2: nie całość w oknie (depozyt ≥ 4%), miejsce sprzedaży, reszta dodatnia po
    expect(k[5]).toContain("sprzedawaj na Deribit (BTC_USDT)");
    expect(k[5]).toContain("za łącznie 95% wartości kontraktu w USD");
    expect(k[5]).toContain("co najmniej 4%");
    expect(k[6]).toContain("Od 26.03.2027, 08:05 UTC do 26.03.2027, 08:35 UTC");
    expect(k[6]).toContain("całą resztę BTC");
    expect(k[6]).toContain("najwyżej o 0,21%");
    expect(k[6]).toContain("testnecie Deribit");
    expect(k.join(" ")).not.toContain("dokup");
    expect(kwartalnySlowami(q, "UTC")).toContain(
      `około ${procent(q.annual, 1)} od całego zaangażowanego kapitału (depozytem kontraktu`,
    );
    expect(kwartalnySlowami(b, "UTC")).toContain(
      `około ${procent(b.annual / 3.5, 1)} od całego zaangażowanego kapitału (spot plus`,
    );
    expect(kwartalneRyzyko(q)).toContain("cały kapitał planu leży na Deribit");
    // ETH: 1 USD na kontrakt; Binance bez zmian (USDⓈ-M, depozyt 2,5×)
    expect(krokiKwartalne({ ...q, asset: "ETH", contract: "ETH-26MAR27" }, "UTC")[1]).toContain(
      "kontrakt ETH ma wartość 1 USD",
    );
    expect(krokiKwartalne(b, "UTC")[1]).toContain("(USDⓈ-M)");
  });
});

describe("prognoza fundingu (S10b)", () => {
  const btc = przyszlosc as unknown as FutureChart;
  const eth = przyszloscEth as unknown as FutureChart;

  it("stawka w procentach z 4 miejscami", () => {
    expect(stawkaFundingu(0.0001)).toBe("0,0100%");
    expect(stawkaFundingu(-0.00002)).toBe("−0,0020%"); // minus typograficzny (format.ts)
  });

  it("BTC: przedziały z API, znak pominięty z powodem z testu", () => {
    const f = btc.funding;
    expect(f).not.toBeNull();
    if (!f) return;
    const t = prognozaFundingu(f, "BTC", "UTC");
    expect(t[0]).toContain("Kolejne rozliczenie fundingu BTCUSDT na Bybit");
    expect(t[0]).toContain("co 8 h");
    const b95 = f.bands.find((b) => b.level === 0.95);
    expect(b95).toBeDefined();
    expect(t.some((x) => x.startsWith("Pasmo 95%: stawka w kolejnym rozliczeniu od"))).toBe(true);
    expect(t.join(" ")).toContain(`trafiało w ${procent(b95?.measured ?? 0, 1)} przypadków`);
    expect(f.sign).toBeNull();
    expect(f.sign_omitted).toBe("nie_przeszedl_testu");
    expect(t.some((x) => x.includes("nie spełniła w teście warunku pewności"))).toBe(true);
    expect(t.some((x) => x.includes("poniżej 60%"))).toBe(false);
    for (const b of f.bands) {
      expect(b.measured).toBeGreaterThanOrEqual(b.level - 0.01 - 1e-9);
      expect(b.low).toBeLessThanOrEqual(b.high);
    }
  });

  it("ETH: znak z obietnicą ≥ 60% i jej pomiarem; powód „poniżej 60%”; brak prognozy", () => {
    const f = eth.funding;
    expect(f).not.toBeNull();
    if (!f) return;
    expect(f.sign?.level).toBeGreaterThanOrEqual(0.6);
    expect(f.sign?.level).toBeLessThanOrEqual(0.95);
    const t = prognozaFundingu(f, "ETH", "UTC");
    // S47: znak trafiał w teście poniżej 78%, więc bez prognozy znaku, z jego wynikiem
    expect(f.sign?.measured).toBeLessThan(0.78);
    expect(t.some((x) => /^Znak kolejnej stawki \(poziom/.test(x))).toBe(false);
    expect(t).toContainEqual(
      expect.stringMatching(
        /^Znaku kolejnej stawki nie podajemy: w teście taka prognoza trafiała w/,
      ),
    );
    // znak z wynikiem ≥ 78% i ≥ 72% w każdym roku: pokazany
    const mocny = { ...f, sign: f.sign ? { ...f.sign, measured: 0.8, worst_year: 0.75 } : null };
    expect(
      prognozaFundingu(mocny, "ETH", "UTC").some((x) => /^Znak kolejnej stawki \(poziom/.test(x)),
    ).toBe(true);
    const slabyRok = { ...f, sign: f.sign ? { ...f.sign, measured: 0.8, worst_year: 0.7 } : null };
    expect(
      prognozaFundingu(slabyRok, "ETH", "UTC").some((x) =>
        /^Znak kolejnej stawki \(poziom/.test(x),
      ),
    ).toBe(false);
    const niska = prognozaFundingu({ ...f, sign: null, sign_omitted: "ponizej_60" }, "ETH", "UTC");
    expect(niska.some((x) => x.includes("szansa jest poniżej 60%"))).toBe(true);
    const bez = prognozaFundingu({ ...f, sign: null, sign_omitted: "brak_pomiaru" }, "ETH", "UTC");
    expect(bez.some((x) => x.includes("nie została sprawdzona w teście"))).toBe(true);
    expect(bez.some((x) => x.includes("nie spełniła"))).toBe(false);
    expect(prognozaFundingu(null, "ETH", "UTC")).toEqual([
      expect.stringContaining("Prognozy fundingu teraz nie ma"),
    ]);
  });
});

describe("carry (S9): plan dwóch nóg i wynik testu typu z API", () => {
  const teraz = sygnalyTeraz as unknown as SignalsNow;

  it("trening co tydzień (S11): data ostatniego treningu, warunek wejścia po godzinie, mała próba", () => {
    const t = teraz.carry_type;
    if (!t) throw new Error("brak carry_type w atrapie");
    const z = carryTreningSlowami(t, 30);
    expect(z).toContain(`co ${t.retrain_days} dni`);
    expect(z).toContain("ostatni trening 05.12.2026");
    expect(z).toContain("godzinę później");
    expect(z).toContain(`${t.entry_1h_recent_n} sygnałów (za mało do procentów)`);
    expect(carryTreningSlowami({ ...t, entry_1h_recent_n: 40 }, 30)).toContain(
      `40 sygnałów, trafność ${procent(t.entry_1h_recent_hit_rate, 0)}`,
    );
    expect(carryTreningSlowami({ ...t, entry_1h_recent_n: 0 }, 30)).toContain("żadnego sygnału");
    const brak = (sygnalyBrak as unknown as SignalsNow).carry_type;
    if (!brak) throw new Error("brak carry_type w atrapie");
    expect(brak.disabled_reasons.map((r) => POWODY[r]).join("; ")).not.toContain("undefined");
    expect(POWODY.model_nieaktualny).toContain("14 dni");
    expect(z).toContain(`co najmniej ${t.recent_min_n} sygnałów`);
    expect(z).toContain(`ponad ${t.max_model_age_days} dni`);
    expect(z).toContain("te same sygnały otworzyć godzinę później");
    expect(POWODY.brak_przewagi_przy_wejsciu_po_1h).toContain("godzinę po sygnale");
  });

  it("kroki w oknie wejścia: kup spot, sprzedaj kontrakt na tę samą ilość, jedna noga, zamknij po rozliczeniu", () => {
    const c = teraz.carry[0];
    expect(c).toBeDefined();
    if (!c) return;
    const k = krokiCarry(c, "UTC", c.as_of);
    expect(k[0]).toContain(`kup ${c.asset} na rynku spot`);
    expect(k[0]).toContain("najpóźniej do");
    expect(k[1]).toContain(
      `sprzedaj kontrakt wieczysty ${c.asset}${c.quote}`.replace("sprzedaj", "Sprzedaj"),
    );
    expect(k[1]).toContain(`na tę samą ilość ${c.asset}`);
    expect(k[1]).toContain("bez dźwigni");
    expect(k[2]).toContain("tylko jedna noga");
    expect(k[3]).toContain("przy ujemnym płacisz ty");
    expect(k[4]).toContain("Zamknij obie nogi po");
    expect(k[4]).toContain("po rozliczeniu fundingu");
    expect(k[4]).toContain("po 7 dniach");
    expect(c.confidence).toBeGreaterThanOrEqual(0.6);
    expect(new Date(c.enter_until).getTime() - new Date(c.as_of).getTime()).toBe(3_600_000);
  });

  it("po oknie wejścia: nie otwieraj, tylko zamknięcie (recenzja S9, W1)", () => {
    const c = teraz.carry[0];
    if (!c) throw new Error("brak carry w atrapie");
    const k = krokiCarry(c, "UTC", new Date(new Date(c.enter_until).getTime() + 1));
    expect(k[0]).toContain("nie otwieraj teraz");
    expect(k.join(" ")).not.toContain("kup ");
    expect(k[1]).toContain("po rozliczeniu fundingu");
  });

  it("typ wyłączony: powód i wynik według lat z API (recenzja S9, B1)", () => {
    const t = (sygnalyBrak as unknown as SignalsNow).carry_type;
    if (!t) throw new Error("brak carry_type w atrapie");
    expect(t.status).toBe("wyłączony");
    expect(t.disabled_reasons).toContain("brak_przewagi_w_ostatnim_roku");
    const lata = carryLataSlowami(t, 30);
    expect(lata).toContain(`2024: 36 sygnałów, trafność ${procent(0.916667, 0)}`);
    expect(lata).toContain("2025: 18 sygnałów (za mało do procentów)");
    expect(lata).toContain("w ostatnich 12 miesiącach testu żadnego sygnału");
    expect(
      carryLataSlowami(
        { ...t, by_year: [{ year: 2024, n: 40, hit_rate: 0.9, mean_net: 0.002 }] },
        30,
      ),
    ).toContain(`2024: 40 sygnałów, trafność ${procent(0.9, 0)}`);
    expect(carryNaZywo(t, 30)).toContain("jeszcze nic");
    expect(carryNaZywo({ ...t, live_settled: 5, live_hit_rate: 0.8 }, 30)).not.toContain("%");
  });

  it("wynik testu: liczby z API, przy małej próbie bez procentów", () => {
    const t = teraz.carry_type;
    expect(t).not.toBeNull();
    if (!t) return;
    const tekst = carryTypSlowami(t, teraz.min_signals);
    expect(tekst).toContain(`${t.walk_forward_n} sygnałów`);
    expect(tekst).toContain(`trafność ${procent(t.walk_forward_hit_rate, 0)}`);
    expect(tekst).toContain(`model obiecywał ${procent(t.walk_forward_mean_p, 0)}`);
    expect(carryTypSlowami({ ...t, walk_forward_n: 12 }, 30)).toContain(
      "za mało sygnałów (12 z 30)",
    );
    expect(carryTypSlowami({ ...t, walk_forward_n: 12 }, 30)).not.toContain("trafność");
  });
});

describe("tryb cienia (S16)", () => {
  const h: ShadowHypothesis = {
    hypothesis: "momentum_ranking_7d",
    version: "cien-2026-12-16b",
    title: "Ranking",
    active: true,
    requires: null,
    status: "obserwacja",
    since: "2026-12-21T00:00:00Z",
    settled: 5,
    hits: 3,
    void: 1,
    open: 1,
    llr: -0.08,
    upper: 3.638,
    lower: -2.97,
    decided_at: null,
    recent: [],
  };

  it("liczby z API bez procentów, brak danych jak pudło", () => {
    const t = cienSlowami(h, "UTC");
    expect(t).toContain("trafione 3 z 5 decyzji");
    expect(t).toContain("1 bez pełnych danych (liczone jak pudło)");
    expect(t).toContain("Test sekwencyjny trwa");
    expect(t).not.toContain("%");
  });

  it("stany: przed pierwszą decyzją, bez rozliczeń, potwierdzona, odrzucona, nieuruchomiona", () => {
    expect(cienSlowami({ ...h, since: null, settled: 0 }, "UTC")).toContain(
      "najbliższy poniedziałek",
    );
    // H2 (S18): decyzja dzienna, tylko gdy model jest pewny (bez obietnicy poniedziałku)
    const h2 = cienSlowami({ ...h, hypothesis: "short_24h_s15", since: null, settled: 0 }, "UTC");
    expect(h2).toContain("codziennie o 06:00 UTC");
    expect(h2).toContain("co najmniej 0,55");
    expect(h2).not.toContain("szans"); // ocena modelu to nie pewność (recenzja S18, W4)
    expect(h2).not.toContain("poniedziałek");
    // H3 (S20): decyzja dzienna po wzroście podaży stablecoinów, bez obietnicy poniedziałku
    const h3 = cienSlowami(
      { ...h, hypothesis: "stablecoin_7d_s19", since: null, settled: 0 },
      "UTC",
    );
    expect(h3).toContain("codziennie o 00:00 UTC");
    expect(h3).toContain("stablecoinów");
    expect(h3).not.toContain("poniedziałek");
    expect(h3).not.toContain("szans");
    expect(cienSlowami({ ...h, settled: 0, hits: 0, void: 0 }, "UTC")).toContain(
      "jeszcze nic nie rozliczono",
    );
    const ok = cienSlowami({ ...h, status: "potwierdzona" }, "UTC");
    expect(ok).toContain("To nie włącza sygnałów");
    const nie = cienSlowami(
      { ...h, status: "odrzucona", decided_at: "2027-03-01T00:00:00Z" },
      "UTC",
    );
    expect(nie).toContain("koniec obserwacji");
    expect(
      cienSlowami({ ...h, status: "nieuruchomiona", since: null, requires: "S17: ingest" }, "UTC"),
    ).toContain("jeszcze nie działa: S17: ingest");
    expect(STAN_CIENIA.void).toContain("jak pudło");
  });
});

describe("BADANIA (sekcja „Co sprawdziliśmy”)", () => {
  it("ma S15, S19, S21, S22 i S23 z raportem, wynikiem i bez obietnicy sygnału", () => {
    expect(BADANIA.map((b) => b.krok)).toEqual(["S15", "S19", "S21", "S22", "S23"]);
    for (const b of BADANIA) {
      expect(b.raport).toMatch(/^docs\/praca\/raport-sygnaly-s\d+\.md$/);
      expect(b.raport).toContain(b.krok.toLowerCase());
      expect(b.wynik.length).toBeGreaterThan(40);
      // wynik negatywny podany wprost: żadne badanie nie dało sygnału
      expect(b.wynik).toMatch(/Żaden wariant|0 z \d+|^Brak sygnału\./);
    }
  });
});

describe("dziennik kontraktów z datą wygaśnięcia (S26b)", () => {
  it("podsumowanie z liczbami z API, bez wpisów: informacja zamiast zer", () => {
    expect(dziennikKwartalnySlowami(dziennikKw as unknown as QuarterlyLedger)).toBe(
      "zapisane sygnały: 2; czeka na wygaśnięcie: 1; rozliczone: 1, z zyskiem: 1.",
    );
    expect(dziennikKwartalnySlowami(dziennikKwBrak as unknown as QuarterlyLedger)).toContain(
      "Dziennik nie ma jeszcze wpisów.",
    );
  });
});
