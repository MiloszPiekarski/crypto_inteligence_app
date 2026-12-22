/**
 * Sygnały transakcyjne w panelu (E19b, ADR-0011): zdania planu dla początkującego, wielkość
 * pozycji z kapitału i ryzyka, szansa dotknięcia poziomu (kalkulator stopu) i podpisy
 * statusów. Liczby pochodzą z API (`/v1/assets/{id}/signal`, `/v1/assets/{id}/future`);
 * tu tylko przeliczenia jednostek i interpolacja, z testami w `sygnaly.test.ts`.
 */
import { rezim } from "@/lib/etykiety";
import { cenaZLiczby, czas, liczba, procent } from "@/lib/format";
import type {
  CarrySignal,
  CarryTypeInfo,
  ConfidenceBand,
  FutureChart,
  QuarterlyLedger,
  QuarterlyLedgerEntry,
  QuarterlyPlan,
  ShadowHypothesis,
  ShadowWeek,
  SignalTypeInfo,
  TouchChance,
  TradeSignal,
} from "@/lib/typy";

export type Kapital = { kapital: number; ryzyko: number };

/** Domyślne ryzyko na transakcję (1% kapitału), gdy użytkownik nie ustawił własnego. */
export const RYZYKO_DOMYSLNE = 0.01;
export const RYZYKO_MAX = 0.05;
/** Koszty obu stron transakcji (prowizja 0,1% i poślizg 0,05% na stronę), jak `ROUND_TRIP_COST`
 * w silniku sygnałów. */
export const KOSZTY = 2 * (0.001 + 0.0005);

export const STATUSY: Record<TradeSignal["status"], string> = {
  active: "czeka na wejście",
  open: "otwarty",
  closed_tp: "zamknięty na celu",
  closed_sl: "zamknięty na stopie",
  closed_time: "zamknięty po czasie",
  invalidated: "unieważniony (cena nie weszła w strefę)",
};

export const STATUS_TYPU: Record<SignalTypeInfo["status"], string> = {
  testowy: "testowy (przewaga z historii, na żywo za mało sygnałów)",
  potwierdzony: "potwierdzony na żywo",
  wyłączony: "wyłączony (brak przewagi)",
};

/** „Kup” albo „Sprzedaj” (tryb rozkazujący dozwolony od ADR-0011, pkt 5). */
export function czynnosc(side: TradeSignal["side"]): string {
  return side === "long" ? "Kup" : "Sprzedaj";
}

/** Zmiana od `od` do `do` jako ułamek (0,05 = 5%). */
export function zmianaDo(od: number, doCeny: number): number {
  return doCeny / od - 1;
}

/** Wynik po kosztach jako zwykły procent z zwrotu logarytmicznego. */
export function wynikProcent(net: number): number {
  return Math.exp(net) - 1;
}

/**
 * Ilość waluty, przy której strata na stopie razem z kosztami wynosi ryzyko · kapitał:
 * kapitał · ryzyko / (|wejście − stop| + wejście · koszty), nie więcej niż kapitał / wejście
 * (bez dźwigni), jak `position_size` w silniku sygnałów.
 */
export function wielkoscPozycji(
  kapital: number,
  ryzyko: number,
  wejscie: number,
  stop: number,
): number | null {
  if (!(kapital > 0 && ryzyko > 0 && ryzyko <= 1 && wejscie > 0 && stop > 0) || wejscie === stop)
    return null;
  return Math.min(
    (kapital * ryzyko) / (Math.abs(wejscie - stop) + wejscie * KOSZTY),
    kapital / wejscie,
  );
}

/** Najgorsze wejście w strefie (największa strata na stopie): long górna, short dolna granica,
 * jak `worst_entry` w silniku (audyt 13.12.2026, ustalenie 4). */
export function najgorszeWejscie(s: TradeSignal): number {
  return s.side === "long" ? s.entry_high : s.entry_low;
}

/** Liczba waluty czytelnie: do 6 cyfr znaczących, przecinek dziesiętny. */
export function ilosc(x: number): string {
  if (!Number.isFinite(x)) return "brak danych";
  const cyfry = x >= 1 ? 4 : 6;
  return Number(x.toPrecision(cyfry)).toString().replace(".", ",");
}

/** Kroki na giełdzie dla początkującego (spot; short jako „sprzedaj, jeśli masz”, S11). */
export function krokiPlanu(s: TradeSignal, strefa: string, k: Kapital | null): string[] {
  const para = `${s.asset}/${s.quote}`;
  const strefaWejscia = `od ${cenaZLiczby(s.entry_low)} do ${cenaZLiczby(s.entry_high)} ${s.quote}`;
  const doStopu = procent(Math.abs(zmianaDo(s.price, s.stop)));
  const doCelu = procent(Math.abs(zmianaDo(s.price, s.target1)));
  const kroki = [`Otwórz giełdę (na przykład OKX albo Bybit) i wybierz parę ${para}.`];
  if (s.side === "long") {
    kroki.push(
      `Złóż zlecenie kupna z limitem w strefie ${strefaWejscia}. Zlecenie jest ważne do ${czas(s.entry_valid_until, strefa)}; gdy cena nie wejdzie w strefę, sygnał przepada.`,
      `Ustaw zlecenie stop na ${cenaZLiczby(s.stop)} ${s.quote} (${doStopu} poniżej ceny z chwili sygnału).`,
      `Ustaw zlecenie sprzedaży z limitem na cel ${cenaZLiczby(s.target1)} ${s.quote} (${doCelu} powyżej); dalszy cel to ${cenaZLiczby(s.target2)} ${s.quote}.`,
    );
  } else {
    kroki.push(
      `Jeśli masz ${s.asset}, sprzedaj zleceniem z limitem w strefie ${strefaWejscia}. Zlecenie jest ważne do ${czas(s.entry_valid_until, strefa)}. Na kontraktach to pozycja krótka.`,
      `Stop (odkup) na ${cenaZLiczby(s.stop)} ${s.quote} (${doStopu} powyżej ceny z chwili sygnału).`,
      `Cel (odkup z limitem) na ${cenaZLiczby(s.target1)} ${s.quote} (${doCelu} poniżej); dalszy cel to ${cenaZLiczby(s.target2)} ${s.quote}.`,
    );
  }
  kroki.push(
    `Zamknij pozycję najpóźniej ${czas(s.close_by, strefa)}, jeśli wcześniej nie zadziała ani stop, ani cel.`,
  );
  if (k) {
    const wejscie = najgorszeWejscie(s);
    const q = wielkoscPozycji(k.kapital, k.ryzyko, wejscie, s.stop);
    if (q !== null) {
      kroki.push(
        `Ilość przy kapitale ${cenaZLiczby(k.kapital)} ${s.quote} i ryzyku ${procent(k.ryzyko)} na transakcję (strata na stopie z kosztami): ${ilosc(q)} ${s.asset} (wartość ok. ${cenaZLiczby(q * wejscie)} ${s.quote}).`,
      );
    }
  }
  return kroki;
}

/**
 * Szansa dotknięcia poziomu odległego o `ruch` (ułamek) w dół albo w górę z siatki API,
 * interpolacja liniowa między punktami siatki. Poza siatką: granica („mniej niż” / „więcej
 * niż”), bez zgadywania kształtu ogona.
 */
export type SzansaDotkniecia =
  | { rodzaj: "wartosc"; p: number }
  | { rodzaj: "ponad"; p: number }
  | { rodzaj: "ponizej"; p: number };

export function szansaDotkniecia(
  siatka: readonly TouchChance[],
  ruch: number,
  kierunek: "down" | "up",
): SzansaDotkniecia | null {
  if (!(ruch > 0) || siatka.length === 0) return null;
  const pkt = [...siatka].sort((a, b) => a.move - b.move);
  const pierwszy = pkt[0] as TouchChance;
  const ostatni = pkt.at(-1) as TouchChance;
  if (ruch < pierwszy.move) return { rodzaj: "ponad", p: pierwszy[kierunek] };
  if (ruch > ostatni.move) return { rodzaj: "ponizej", p: ostatni[kierunek] };
  for (let i = 1; i < pkt.length; i++) {
    const a = pkt[i - 1] as TouchChance;
    const b = pkt[i] as TouchChance;
    if (ruch <= b.move) {
      const t = (ruch - a.move) / (b.move - a.move);
      return { rodzaj: "wartosc", p: a[kierunek] + t * (b[kierunek] - a[kierunek]) };
    }
  }
  return { rodzaj: "wartosc", p: ostatni[kierunek] };
}

/** Szansa słowami: „około 34%”, „więcej niż 80%”, „mniej niż 1%”. */
export function szansaSlowami(s: SzansaDotkniecia): string {
  const p = procent(s.p, 0);
  if (s.rodzaj === "ponad") return `co najmniej ${p}`;
  if (s.rodzaj === "ponizej") return `najwyżej ${p}`;
  return `około ${p}`;
}

/** Odczyt ustawień kapitału z ciasteczka `gc_kapital` („kapitał:ryzyko”), z kontrolą zakresów. */
export function kapitalZCiasteczka(wartosc: string | undefined): Kapital | null {
  if (!wartosc) return null;
  const [a, b] = wartosc.split(":");
  const kapital = Number(a);
  const ryzyko = Number(b);
  if (!(Number.isFinite(kapital) && kapital > 0 && kapital <= 1e12)) return null;
  if (!(Number.isFinite(ryzyko) && ryzyko > 0 && ryzyko <= RYZYKO_MAX)) return null;
  return { kapital, ryzyko };
}

/** Etykieta typu bez potwierdzenia na żywo (ADR-0011 pkt 4; audyt 19.12.2026, ustalenie 8,
 * decyzja S46): w nagłówku karty i na listach sygnałów, nie tylko w szczegółach. */
export const OPIS_TESTOWEGO = "przewaga z testu na historii, na żywo jeszcze bez potwierdzenia";

/** Próg właściciela (ADR-0011, pkt 2): liczba pewności pokazywana tylko od 60% w stronę
 * kierunku (szansa wzrostu ≥ 60% albo ≤ 40%); bliżej 50% panel pokazuje sam werdykt. */
export const PROG_WLASCICIELA = 0.6;

/** Tekst zamiast liczby szansy poniżej progu właściciela (decyzja S21, 14.12.2026). */
export const BEZ_PRZEWAGI = "brak przewagi (szansa poniżej 60% w każdą stronę)";

export function szansaDoPokazania(p: number | null | undefined): boolean {
  return typeof p === "number" && Number.isFinite(p) && Math.max(p, 1 - p) >= PROG_WLASCICIELA;
}

/** Decyzja S47 (właściciel 19.12.2026: „poprawność wyników ma być na poziomie 75% co
 * najmniej”; definicja po niezależnym audycie, `docs/praca/plan-75.md`): twierdzenie kategoryczne
 * („wahania będą większe”, „znak stawki dodatni”) pokazujemy tylko przy trafności poza próbą co
 * najmniej 78% (dolna granica ≥ 75%) i co najmniej 72% w każdym roku. */
export const TRAFNOSC_TWIERDZENIA = 0.78;
export const TRAFNOSC_ROKU = 0.72;

/** Agenci z przewagą kierunku potwierdzoną na żywo: ten sam zbiór co `DIRECTION_PROVEN`
 * w `services/platform/src/goatcash/fusion/_impl/assessment.py` (pilnuje test). Dziś żaden
 * (audyt 19.12.2026, C3; recenzja S26, B1; decyzja S46). */
export const AGENCI_Z_PRZEWAGA: ReadonlySet<string> = new Set<string>();

/** Tekst zamiast szansy agenta bez potwierdzonej przewagi. */
export const BEZ_POTWIERDZONEJ_PRZEWAGI =
  "bez potwierdzonej przewagi (na żywo nie zgaduje lepiej niż zwykła częstość wzrostów)";

/** Tekst zamiast prawdopodobieństwa, którego trafności nikt nie sprawdził (stany HMM). */
export const BEZ_SPRAWDZONEJ_TRAFNOSCI = "bez liczby: trafności nie sprawdzaliśmy";

/** Szansa wzrostu agenta: tylko agent z potwierdzoną przewagą i tylko od 60% w którąś stronę. */
export function szansaAgentaDoPokazania(agent: string, p: number | null | undefined): boolean {
  return AGENCI_Z_PRZEWAGA.has(agent) && szansaDoPokazania(p);
}

/**
 * Powody wyłączenia typu ze strażnika przewagi (pole `disabled_reasons` z API, te same progi
 * co `governor.reasons`; audyt 14.12.2026, W1): strona pokazuje prawdziwy powód zamiast
 * samego „wyłączony”.
 */
export const POWODY: Record<SignalTypeInfo["disabled_reasons"][number], string> = {
  za_malo_sygnalow: "za mało sygnałów do oceny",
  za_malo_miesiecy: "sygnały w mniej niż 6 miesiącach",
  za_malo_miesiecy_z_zyskiem: "zysk w mniej niż 60% miesięcy",
  trafnosc_ponizej_progu: "trafność poniżej 60%",
  pewnosc_zawyzona: "trafia rzadziej, niż obiecuje model",
  wynik_niedodatni: "brak zysku po kosztach",
  brak_przewagi_w_ostatnim_roku: "brak przewagi w ostatnich 12 miesiącach testu",
  brak_przewagi_przy_wejsciu_po_1h: "brak przewagi przy wejściu godzinę po sygnale",
  model_nieaktualny: "model bez udanego treningu od ponad 14 dni",
};

/** Powody statusu słowami; przy mniej niż `minimum` sygnałach tylko „za mało sygnałów”, bo
 * pozostałe warunki liczone na kilku sygnałach nic nie mówią (recenzja S24, D1). */
export function powodyTypu(t: SignalTypeInfo, minimum: number): string {
  if (t.walk_forward_n < minimum) {
    return `${POWODY.za_malo_sygnalow} (${t.walk_forward_n} z ${minimum})`;
  }
  return t.disabled_reasons.length === 0
    ? "spełnia warunki testu"
    : t.disabled_reasons.map((r) => POWODY[r]).join("; ");
}

/** Czy wynik testu typu ma dość sygnałów, żeby pokazywać trafność i wynik (próg S8). */
export function ocenialny(n: number, minimum: number): boolean {
  return n >= minimum;
}

/**
 * Trafność typu w teście: przy mniej niż `minimum` sygnałów bez procentu („za mało sygnałów
 * (13 z 30)”), bo taka liczba nic nie mówi; inaczej trafność i to, co obiecywał model.
 */
export function trafnoscTypu(t: SignalTypeInfo, minimum: number): string {
  if (!ocenialny(t.walk_forward_n, minimum)) {
    return `za mało sygnałów (${t.walk_forward_n} z ${minimum})`;
  }
  return `${procent(t.walk_forward_hit_rate, 0)} (model obiecywał ${procent(t.walk_forward_mean_p, 0)})`;
}

/** Rozliczone na żywo: bez trafności, dopóki jest ich mniej niż `minimum`. */
export function naZywoTypu(t: SignalTypeInfo, minimum: number): string {
  if (t.live_settled === 0) return "brak";
  if (!ocenialny(t.live_settled, minimum)) {
    return `rozliczone: ${t.live_settled} (za mało do oceny, potrzeba ${minimum})`;
  }
  return `${t.live_settled}, trafność ${procent(t.live_hit_rate ?? 0, 0)}`;
}

/** Data dnia z API (`2024-01-01`) po polsku (`01.01.2024`). */
export function dataDnia(iso: string): string {
  const [r, m, d] = iso.split("-");
  return `${d}.${m}.${r}`;
}

/**
 * Wynik sprawdzenia wykresu przyszłości na prawdziwych świecach (pole `checked` z API, skrypt
 * `ml/sygnaly/kalibracja_przyszlosci.py`; audyt 14.12.2026, W2): zamiast ogólnego „9 na 10”
 * podajemy, jak często pasma i szanse dotknięcia zgadzały się z tym, co potem się stało.
 */
export function sprawdzenieSlowami(c: FutureChart["checked"], godziny: number): string {
  const okres = `${dataDnia(c.period_from)}–${dataDnia(c.period_to)}`;
  const h = godziny === 24 ? "24 godzinach" : "7 dniach";
  const pkt = (x: number) => `${liczba(100 * x, 1)} pkt proc.`;
  return (
    `Sprawdzone na prawdziwych cenach ${c.pairs} par (${okres}, ` +
    `${liczba(c.cases, 0, true)} przypadków): cena po ${h} była w szerokim paśmie ` +
    `w ${procent(c.coverage_90, 0)} przypadków (cel 90%), a w wąskim w ` +
    `${procent(c.coverage_50, 0)} (cel 50%). Szanse dotknięcia poziomów do 5% różniły się od ` +
    `rzeczywistych średnio o ${pkt(c.touch_mean_abs_error)}; ruch w dół bywał niedoszacowany ` +
    `nawet o ${pkt(c.down_underestimate_max)}, w górę o ${pkt(c.up_underestimate_max)} ` +
    `Rzadkie ruchy (szansa poniżej 10%) zdarzały się w ${procent(c.rare_realized, 1)} ` +
    `przypadków, a symulacja podawała średnio ${procent(c.rare_predicted, 1)}.`
  );
}

/** Zastrzeżenie przy kalkulatorze stopu. Po kalibracji w koszyku wahań (S27c, decyzja S47)
 * szanse zgadzały się z rzeczywistością w ±3 pkt, więc podajemy błąd z testu; bez kalibracji
 * (koszyk nieznany) szansa bywała zaniżona (recenzja S24, W2), więc to dolna granica. */
/**
 * S27e (decyzja S47): stan rynku, w którym test nie potwierdził pasma 90% albo szans dotknięcia
 * (etykiety stanu z walk-forward i z produkcji). `null`: liczby potwierdzone albo brak oceny
 * (API bez czytnika analiz). `pasmo`: tekst zamiast „90%” (null: zostaje pasmo ogólne, gdy stan
 * nieznany albo wykres bez kalibracji); `polowa`: czy pokazać pasmo 50% (recenzja W5).
 */
export function stanNiepotwierdzony(
  f: FutureChart,
): { pasmo: string | null; szanse: string; polowa: boolean } | null {
  const r = f.regime_check;
  if (!r || r.reliable) return null;
  if (r.regime == null || r.coverage_90 == null || r.touch_max_abs_error == null) {
    // recenzja W4: brak świeżej oceny stanu rynku, a w części stanów szanse myliły się o > 3 pkt
    return {
      pasmo: null,
      szanse:
        "Nie znamy teraz stanu rynku (brak świeżej oceny), a w części stanów szanse dotknięcia " +
        "myliły się w teście o ponad 3 pkt proc., więc ich nie podajemy.",
      polowa: true,
    };
  }
  const nazwa = rezim(r.regime);
  return {
    // recenzja D4: pokrycie zmierzone dla pasma skalibrowanego, więc tylko przy kalibracji
    pasmo: f.recalibrated
      ? `w paśmie, które w obecnym stanie rynku (${nazwa}) obejmowało w teście ` +
        `${procent(r.coverage_90, 0)} przypadków (nie 90%)`
      : null,
    szanse:
      `W obecnym stanie rynku (${nazwa}) szanse dotknięcia myliły się w teście nawet o ` +
      `${liczba(100 * r.touch_max_abs_error, 1)} pkt proc.${r.days ? ` (${r.days} dni)` : ""}, ` +
      "więc ich nie podajemy.",
    polowa: false,
  };
}

export function zastrzezenieStopu(c: FutureChart["checked"], skalibrowane = true): string {
  if (!skalibrowane) {
    return (
      "Dla tej pary nie ma kalibracji (nieznany poziom wahań), a bez niej szansa dotknięcia " +
      "poziomu pod ceną bywała w teście zaniżona, więc traktuj ją jako dolną granicę."
    );
  }
  return (
    `Szanse są skalibrowane na prawdziwych cenach: w teście różniły się od rzeczywistych średnio ` +
    `o ${liczba(100 * c.touch_mean_abs_error, 1)} pkt proc., pod ceną najwyżej o ` +
    `${liczba(100 * c.down_underestimate_max, 1)} pkt proc.`
  );
}

/** Prognoza z najwyższą obiecaną pewnością spośród pokazanych (API daje tylko sprawdzone). */
function najwyzszy(bs: ConfidenceBand[]): ConfidenceBand | undefined {
  return [...bs].sort((a, b) => b.level - a.level)[0];
}

/** Wynik testu prognozy: pokrycie przy wahaniach jak teraz i najgorszy rok (recenzja S10a);
 * z dziennikiem (krok S14, decyzja S32) także wynik na żywo z ostatnich 90 dni. */
function trafialo(b: ConfidenceBand): string {
  const test =
    `w teście przy podobnych wahaniach trafiało w ${procent(b.measured, 1)} przypadków, ` +
    `w najgorszym roku w ${procent(b.worst_year, 1)}`;
  return test + naZywo(b);
}

/** Wynik na żywo z dziennika prognoz (krok S14): „; na żywo w ostatnich 90 dniach …”. Bez
 * rozliczeń nic: wtedy pewność opiera się tylko na teście. */
export function naZywo(b: ConfidenceBand): string {
  const n = b.live_cases ?? 0;
  if (n === 0 || b.live_hits === null || b.live_hits === undefined) return "";
  const dni = b.live_days ?? 0;
  return (
    `; na żywo w ostatnich 90 dniach trafiło ${b.live_hits} z ${n} rozliczonych ` +
    `(${procent(b.live_hits / n, 1)}; wszystkie pary i wahania, ${dni} ` +
    `${dni === 1 ? "dzień" : "dni"} decyzji, brak danych liczony jak pudło)`
  );
}

/** Pominięte, bo na żywo przestały trzymać obiecaną pewność (krok S14, decyzja S32). */
function pominieteNaZywo(n: number, okres: string): string[] {
  if (n <= 0) return [];
  return [
    `${n} ${prognozOdmiana(n)} na ${okres} pomijamy, bo na żywo trafiały rzadziej, niż ` +
      "obiecują: przeszły test, ale rozliczenia z dziennika prognoz (test sekwencyjny na " +
      "prognozach zapisanych przed faktem) pokazały mniejszą pewność. Wrócą same, gdy znów ją " +
      "utrzymają.",
  ];
}

/** Audyt 19.12.2026 (B4, C6; decyzja S46): „z X% pewnością” dopiero po tylu dniach decyzji na
 * żywo (dziennik prognoz, krok S14). Wcześniej zdanie mówi, ile prognoza trafiała w teście,
 * bo pierwsze dni na żywo (np. 63 z 80 przy obietnicy 95%) jeszcze niczego nie dowodzą, a strażnik
 * reaguje po kilku–kilkunastu takich dniach. */
export const DNI_POTWIERDZENIA = 30;

/** Najwyżej o tyle trafność na żywo może być niższa od obietnicy, żeby mówić „z X% pewnością”
 * (recenzja S26, W1: przy obietnicy 95% i 85% na żywo strażnik po 30 dniach jeszcze nie
 * reaguje, więc sam licznik dni przywróciłby „pewność”). */
export const TOLERANCJA_POTWIERDZENIA = 0.02;

/** Pewność potwierdzona na żywo: co najmniej `DNI_POTWIERDZENIA` dni decyzji w dzienniku
 * i trafność na żywo nie niższa od obietnicy o więcej niż `TOLERANCJA_POTWIERDZENIA`. */
export function potwierdzonaNaZywo(b: ConfidenceBand): boolean {
  const n = b.live_cases ?? 0;
  const traf = b.live_hits ?? 0;
  return (
    (b.live_days ?? 0) >= DNI_POTWIERDZENIA &&
    n > 0 &&
    traf / n >= b.level - TOLERANCJA_POTWIERDZENIA
  );
}

/** Dopisek przy prognozie bez potwierdzenia na żywo. */
export const BEZ_POTWIERDZENIA =
  `pewność nazwiemy potwierdzoną po ${DNI_POTWIERDZENIA} dniach decyzji na żywo, jeśli na żywo ` +
  "trafi tak często, jak obiecuje";

/** Zdania prognoz jednego horyzontu; `kiedy` = „za 24 godziny”, `okres` = „24 godzin”. */
function zdaniaHoryzontu(
  c: {
    bands: ConfidenceBand[];
    floors: ConfidenceBand[];
    ceilings: ConfidenceBand[];
    touch_floors: ConfidenceBand[];
    touch_ceilings: ConfidenceBand[];
  },
  asset: string,
  kiedy: string,
  okres: string,
  quote: string,
): string[] {
  const out: string[] = [];
  // przed potwierdzeniem: nazwa prognozy z poziomem zamiast „z X% pewnością” i dopisek
  const zdanie = (x: ConfidenceBand, potwierdzone: string, nazwa: string, tresc: string): string =>
    potwierdzonaNaZywo(x)
      ? `${potwierdzone} (${trafialo(x)}).`
      : `${nazwa} ${procent(x.level, 0)}: ${tresc} (${trafialo(x)}; ${BEZ_POTWIERDZENIA}).`;
  const b = c.bands.find((x) => x.level === 0.9) ?? najwyzszy(c.bands);
  if (b?.low != null && b.high != null) {
    const zakres = `${cenaZLiczby(b.low)} a ${cenaZLiczby(b.high)} ${quote}`;
    out.push(
      zdanie(
        b,
        `Z ${procent(b.level, 0)} pewnością cena ${asset} ${kiedy} będzie między ${zakres}`,
        "Pasmo",
        `cena ${asset} ${kiedy} między ${zakres}`,
      ),
    );
  }
  const f = najwyzszy(c.floors);
  if (f?.low != null) {
    const poziom = `${cenaZLiczby(f.low)} ${quote}`;
    out.push(
      zdanie(
        f,
        `Z ${procent(f.level, 0)} pewnością ${kiedy} nie będzie niżej niż ${poziom}`,
        "Dolna granica",
        `${kiedy} nie niżej niż ${poziom}`,
      ),
    );
  }
  const g = najwyzszy(c.ceilings);
  if (g?.high != null) {
    const poziom = `${cenaZLiczby(g.high)} ${quote}`;
    out.push(
      zdanie(
        g,
        `Z ${procent(g.level, 0)} pewnością ${kiedy} nie będzie wyżej niż ${poziom}`,
        "Górna granica",
        `${kiedy} nie wyżej niż ${poziom}`,
      ),
    );
  }
  const tf = najwyzszy(c.touch_floors);
  if (tf?.low != null) {
    const poziom = `${cenaZLiczby(tf.low)} ${quote}`;
    out.push(
      zdanie(
        tf,
        `W ciągu ${okres} z ${procent(tf.level, 0)} pewnością cena ani razu nie spadnie poniżej ${poziom}`,
        "Granica dotknięcia",
        `w ciągu ${okres} cena ani razu poniżej ${poziom}`,
      ),
    );
  }
  const tc = najwyzszy(c.touch_ceilings);
  if (tc?.high != null) {
    const poziom = `${cenaZLiczby(tc.high)} ${quote}`;
    out.push(
      zdanie(
        tc,
        `W ciągu ${okres} z ${procent(tc.level, 0)} pewnością cena ani razu nie wzrośnie powyżej ${poziom}`,
        "Granica dotknięcia",
        `w ciągu ${okres} cena ani razu powyżej ${poziom}`,
      ),
    );
  }
  return out;
}

/** Koszyk wahań słowami (pole `volatility_regime` z API, r = σ teraz / mediana σ z 30 dni). */
export const WAHANIA: Record<NonNullable<FutureChart["confident"]["volatility_regime"]>, string> = {
  // S27: okres wprost (30 dni), bo panel „Co może się stać” porównuje z ostatnimi 200 dniami
  bardzo_niskie: "dużo niższe niż w ostatnich 30 dniach (poniżej 0,75 ich mediany)",
  niskie: "niższe niż w ostatnich 30 dniach (0,75–0,9 ich mediany)",
  zwykle: "takie jak w ostatnich 30 dniach (0,9–1,15 ich mediany)",
  wysokie: "wyższe niż w ostatnich 30 dniach (1,15–1,5 ich mediany)",
  bardzo_wysokie: "dużo wyższe niż w ostatnich 30 dniach (powyżej 1,5 ich mediany)",
};

/** Powód pominięcia prognozy: dokładnie warunki reguły S27 (recenzja S10a, W2). */
const WARUNEK = "pokrycie w całym teście, w każdym roku i w dolnej granicy przedziału niepewności";

/**
 * Prognozy z wysoką i prawdziwą pewnością (krok S8, decyzja S25; S10, decyzja S27): pasma
 * conformal i granice dotknięcia z API (`confident`) słowami. API daje tylko prognozy, które
 * w teście poza próbą trzymały pewność przy wahaniach takich jak teraz; najpierw te wahania,
 * potem każda prognoza z pokryciem i najgorszym rokiem, na końcu liczba pominiętych i powód
 * (recenzja S10a: B2, W1, W2, D2).
 */
export function pewnePrognozy(
  c: FutureChart["confident"],
  asset: string,
  godziny: number,
  quote = "USDT",
  strefa?: string,
): string[] {
  if (c.volatility_regime === null) {
    return [
      "Bez prognoz z pewnością: brak pełnych 30 dni danych o wahaniach tej waluty albo pomiaru " +
        "w teście dla takich wahań.",
    ];
  }
  if (c.live_unavailable) {
    return [
      "Prognozy z pewnością chwilowo ukryte: nie udało się odczytać ich wyniku na żywo, więc " +
        "nie wiemy, które z nich strażnik wyłączył. Wrócą, gdy odczyt się powiedzie.",
    ];
  }
  const kiedy = godziny === 24 ? "za 24 godziny" : "za 7 dni";
  const okres = godziny === 24 ? "24 godzin" : "7 dni";
  const makro = c.macro_event !== null || c.macro_unknown;
  const out = [
    `Wahania teraz: ${WAHANIA[c.volatility_regime]}; poniższe liczby zmierzono w teście przy ` +
      (makro
        ? "takich wahaniach, gdy w horyzoncie była decyzja Fed albo dane o inflacji w USA."
        : "takich wahaniach."),
    ...publikacjaMakro(c, okres, strefa),
    ...zdaniaHoryzontu(c, asset, kiedy, okres, quote),
  ];
  // S47: prognoza wahań (64–66% w teście) poniżej progu twierdzeń kategorycznych, więc bez niej
  if (
    c.volatility_higher !== null &&
    c.volatility_accuracy !== null &&
    c.volatility_accuracy >= TRAFNOSC_TWIERDZENIA
  ) {
    out.push(
      `W najbliższej dobie wahania będą ${c.volatility_higher ? "większe" : "mniejsze"} niż ` +
        `mediana z ostatnich 30 dni (ta prognoza trafiała w ${procent(c.volatility_accuracy, 0)} ` +
        "przypadków).",
    );
  }
  out.push(...pominieteNaZywo(c.live_omitted, okres));
  const reszta = c.omitted - c.macro_omitted - c.live_omitted;
  if (reszta > 0) {
    out.push(
      `Pozostałe prognozy na ten horyzont (${reszta}) pomijamy: przy takich wahaniach ` +
        `w teście nie spełniły warunku pewności (${WARUNEK}).`,
    );
  }
  return out;
}

/** „1 prognozę”, „2–4 prognozy”, „5 prognoz” (biernik, jak w „pomijamy …”). */
export function prognozOdmiana(n: number): string {
  if (n === 1) return "prognozę";
  const d = n % 10;
  const s = n % 100;
  return d >= 2 && d <= 4 && (s < 12 || s > 14) ? "prognozy" : "prognoz";
}

/** Publikacje makro z kalendarza API (krok S13, decyzja S31). */
export const PUBLIKACJA: Record<"FOMC" | "CPI", string> = {
  FOMC: "decyzja Fed w sprawie stóp procentowych (FOMC)",
  CPI: "dane o inflacji w USA (CPI)",
};

/**
 * Publikacja makro w horyzoncie prognozy (krok S13, decyzja S31): kiedy, i ile prognoz API
 * pominęło, bo w dni z publikacją w teście nie trzymały pewności. Bez publikacji: nic.
 */
export function publikacjaMakro(
  c: FutureChart["confident"],
  okres: string,
  strefa?: string,
): string[] {
  const out: string[] = [];
  if (c.macro_event) {
    out.push(
      `W ciągu ${okres}: ${PUBLIKACJA[c.macro_event.kind]}, ${czas(c.macro_event.at, strefa)}.`,
    );
  } else if (c.macro_unknown) {
    out.push(
      `Kalendarz decyzji Fed i danych o inflacji nie sięga końca tych ${okres}, więc ` +
        "traktujemy je jak okres z publikacją.",
    );
  }
  if (c.macro_omitted > 0) {
    out.push(
      `${c.macro_omitted} ${prognozOdmiana(c.macro_omitted)} pomijamy z powodu ` +
        `${c.macro_event ? "publikacji" : "nieznanego kalendarza"}: w teście, gdy w ciągu ` +
        `${okres} była decyzja Fed albo dane o inflacji, przy takich wahaniach nie spełniły ` +
        `warunku pewności (${WARUNEK}).`,
    );
  }
  return out;
}

/**
 * Prognozy na 30 dni (krok S10, decyzja S27): tylko te, które w teście trzymały pewność przy
 * wahaniach takich jak teraz; gdy żadna nie przeszła, mówimy to wprost z liczbą miesięcy testu
 * z API (recenzja S10a, W2).
 */
export function pewneNaMiesiac(
  m: FutureChart["confident"]["month"],
  asset: string,
  quote = "USDT",
): string[] {
  if (!m) return [];
  const out = zdaniaHoryzontu(m, asset, "za 30 dni", "30 dni", quote);
  if (out.length === 0 && m.live_omitted === 0) {
    return [
      `Na 30 dni nie pokazujemy żadnej prognozy z pewnością: w teście (${m.months} miesięcy ` +
        `przy takich wahaniach) żadna nie spełniła warunku pewności (${WARUNEK}).`,
    ];
  }
  out.push(...pominieteNaZywo(m.live_omitted, "30 dni"));
  const reszta = m.omitted - m.live_omitted;
  if (reszta > 0) {
    out.push(
      `Pozostałe prognozy na 30 dni (${reszta}) pomijamy: w teście nie spełniły warunku ` +
        `pewności (${WARUNEK}).`,
    );
  }
  return out;
}

/** Stawka fundingu na jedno rozliczenie w procentach (0,0001 → „0,0100%”). */
export function stawkaFundingu(x: number): string {
  return `${liczba(100 * x, 4)}%`;
}

/**
 * Prognoza fundingu w kolejnym rozliczeniu (krok S10b, decyzja S27): tylko przedziały i znak,
 * które w teście trzymały pewność przy stawce w takim stanie jak teraz; bez prognozy mówimy to
 * wprost.
 */
/** Prognozy fundingu nie mają dziennika na żywo (audyt 19.12.2026, C6): tylko wynik testu. */
const BEZ_FUNDINGU =
  "na żywo jeszcze nie sprawdzane, więc to wynik testu, nie potwierdzona pewność";

export function prognozaFundingu(
  f: FutureChart["funding"],
  asset: string,
  strefa: string,
  quote = "USDT",
): string[] {
  if (!f) {
    return [
      "Prognozy fundingu teraz nie ma: brak świeżego rozliczenia z Bybit co 8 h, za krótka " +
        "historia w bazie (kalibracja potrzebuje 90 dni) albo brak pomiaru w teście dla stawki " +
        "w takim stanie.",
    ];
  }
  const traf = (m: number, w: number) =>
    `w teście przy podobnej stawce trafiało w ${procent(m, 1)} przypadków, w najgorszym roku w ${procent(w, 1)}`;
  const out = [
    `Kolejne rozliczenie fundingu ${asset}${quote} na Bybit: ${czas(f.next_at, strefa)} (co ` +
      `${f.interval_hours} h). Ostatnia stawka: ${stawkaFundingu(f.last_rate)} ` +
      `(${czas(f.last_at, strefa)}). Dodatnia stawka: płacą kupujący kontrakt, dostają sprzedający.`,
  ];
  for (const b of f.bands) {
    out.push(
      `Pasmo ${procent(b.level, 0)}: stawka w kolejnym rozliczeniu od ` +
        `${stawkaFundingu(b.low)} do ${stawkaFundingu(b.high)} (${traf(b.measured, b.worst_year)}; ` +
        `${BEZ_FUNDINGU}).`,
    );
  }
  // S47: znak stawki tylko przy trafności ≥ 78% i ≥ 72% w każdym roku; poniżej mówimy wprost
  if (f.sign && !(f.sign.measured >= TRAFNOSC_TWIERDZENIA && f.sign.worst_year >= TRAFNOSC_ROKU)) {
    out.push(
      `Znaku kolejnej stawki nie podajemy: w teście taka prognoza trafiała w ` +
        `${procent(f.sign.measured, 1)} przypadków (w najgorszym roku w ${procent(f.sign.worst_year, 1)}), ` +
        `poniżej progu ${procent(TRAFNOSC_TWIERDZENIA, 0)} dla twierdzeń.`,
    );
  } else if (f.sign) {
    out.push(
      `Znak kolejnej stawki (poziom ${procent(f.sign.level, 0)}): ` +
        `${f.sign.positive ? "dodatnia: płacą kupujący kontrakt" : "zerowa albo ujemna: kupujący kontrakt nie płacą"} ` +
        `(${traf(f.sign.measured, f.sign.worst_year)}; ${BEZ_FUNDINGU}).`,
    );
  } else if (f.sign_omitted === "ponizej_60") {
    out.push(
      "Znaku kolejnej stawki nie podajemy: przy stawce w takim stanie szansa jest poniżej 60%, " +
        "czyli blisko rzutu monetą.",
    );
  } else if (f.sign_omitted === "brak_pomiaru") {
    out.push(
      "Znaku kolejnej stawki nie podajemy: obietnica na tym poziomie nie została sprawdzona " +
        "w teście (za mało takich przypadków).",
    );
  } else if (f.sign_omitted === "nie_przeszedl_testu") {
    out.push(
      "Znaku kolejnej stawki nie podajemy: obietnica na tym poziomie nie spełniła w teście " +
        `warunku pewności (${WARUNEK}).`,
    );
  }
  const przedzialy = 2 - f.bands.length;
  if (przedzialy > 0) {
    out.push(
      `Pozostałe przedziały (${przedzialy}) pomijamy: przy stawce w takim stanie w teście nie ` +
        `spełniły warunku pewności (${WARUNEK}).`,
    );
  }
  return out;
}

/**
 * Kontrakt kwartalny (krok S12a, decyzja S28): kup spot, sprzedaj kontrakt z datą wygaśnięcia
 * na tę samą ilość i trzymaj do rozliczenia; zysk znany przy wejściu. Kontrakt rozlicza się po
 * średniej indeksu (kilka giełd) z ostatnich 30 minut; sprzedaż spotu Binance w tym oknie
 * różniła się od niej w teście najwyżej o `test_exit_gap`. Depozyt: krótka noga traciła
 * w trakcie nawet ponad 170% wartości wejścia, więc konto, w którym spot zabezpiecza kontrakt,
 * albo depozyt co najmniej 2,5× wartości kontraktu z regułą dopłaty (recenzja S12a, B3, W2, D9).
 */
export function krokiKwartalne(q: QuarterlyPlan, strefa: string): string[] {
  const okno = new Date(new Date(q.expiry).getTime() - 30 * 60_000).toISOString();
  if (q.contract_type === "inverse") return krokiOdwrotne(q, strefa, okno);
  return [
    `Na Binance kup ${q.asset} na rynku spot (zlecenie z limitem, około ${cenaZLiczby(q.spot)} USDT; ` +
      `ceny z ${czas(q.as_of, strefa)}).`,
    `Sprzedaj kontrakt kwartalny ${q.contract} (USDⓈ-M) na tę samą ilość ${q.asset}, zlecenie ` +
      `z limitem, około ${cenaZLiczby(q.future)} USDT.`,
    "Depozyt: konto, w którym spot zabezpiecza kontrakt (Portfolio Margin, jeśli twoje konto je " +
      "ma), albo depozyt na kontrakcie co najmniej 2,5× jego wartości i dopłata, gdy strata " +
      "krótkiej nogi przekroczy 100% wartości wejścia. W teście krótka noga w trakcie traciła " +
      `nawet ${procent(q.test_worst_short, 0)} wartości wejścia (zysk spotu to równoważy, ale bez ` +
      "zabezpieczenia giełda zlikwiduje kontrakt).",
    "Jeśli wypełni się tylko jedna noga, anuluj drugą i zamknij pierwszą: nie zostawiaj jednej nogi.",
    `Do ${czas(q.expiry, strefa)} nic nie rób: ruch ceny się znosi, a kontrakt rozliczy się sam ` +
      "po średniej indeksu (kilka giełd) z ostatnich 30 minut.",
    `W dniu wygaśnięcia sprzedaj spot w równych częściach między ${czas(okno, strefa)} a ` +
      `${czas(q.expiry, strefa)}: w teście tak sprzedany spot różnił się od ceny rozliczenia ` +
      `najwyżej o ${procent(q.test_exit_gap, 2)}, więc zysk zgadzał się z wyliczonym przy wejściu.`,
  ];
}

/** Nazwa giełdy kontraktu z datą wygaśnięcia (S12a: Binance, S25: Deribit). */
export const GIELDA_KWARTALNA: Record<QuarterlyPlan["exchange"], string> = {
  binance: "Binance",
  deribit: "Deribit",
};

/** Wartość jednego kontraktu Deribit w USD (BTC: 10 USD, ETH: 1 USD; API Deribit 19.12.2026). */
const KONTRAKT_DERIBIT_USD: Record<string, number> = { BTC: 10, ETH: 1 };

/**
 * Kontrakt z datą wygaśnięcia na Deribit (krok S25, decyzja S45; test S24, niezależna recenzja
 * S25): kontrakt ma wartość w USD i rozlicza się w BTC/ETH („odwrotny”). Waluta kupiona na
 * Deribit (bez przelewu: do jego końca pozycja nie byłaby zabezpieczona) zostaje na osobnym
 * subkoncie jako depozyt kontraktu; stan konta to wartość kontraktu / jego cena w BTC/ETH, przy
 * dźwigni 1×, więc do dnia wygaśnięcia bez dopłat. Wyjście (recenzja B1, B2): w oknie
 * rozliczenia sprzedajesz walutę za `exit_in_window` (95%) wartości kontraktu, reszta zostaje
 * jako depozyt (Deribit: depozyt początkowy kontraktów BTC i ETH 4%) i idzie do sprzedaży po
 * rozliczeniu; reszta jest dodatnia także po opłatach w BTC. Sprzedaż całości po rozliczeniu
 * w teście dawała straty do −2,7% (pozycja bez zabezpieczenia przez 30 minut), dlatego nie.
 */
function krokiOdwrotne(q: QuarterlyPlan, strefa: string, okno: string): string[] {
  const usd = KONTRAKT_DERIBIT_USD[q.asset];
  const wielkosc = usd ? ` (kontrakt ${q.asset} ma wartość ${usd} USD)` : "";
  const w = q.exit_in_window ?? 0.95;
  const wyg = new Date(q.expiry).getTime();
  const po = new Date(wyg + 5 * 60_000).toISOString();
  const koniec = new Date(wyg + 35 * 60_000).toISOString();
  const para = `${q.asset}_USDT`;
  return [
    `Na Deribit kup ${q.asset} na rynku spot (para ${para}) zleceniem z limitem, około ` +
      `${cenaZLiczby(q.spot)} USDT (ceny spot z Binance z ${czas(q.as_of, strefa)}). Kupuj na ` +
      "Deribit, nie na Binance: do końca przelewu pozycja nie byłaby zabezpieczona.",
    `Na tym samym subkoncie sprzedaj kontrakt ${q.contract} o wartości w USD równej ilości ` +
      `${q.asset} × cena kontraktu${wielkosc}, zlecenie z limitem, około ` +
      `${cenaZLiczby(q.future)} USD. Kontrakt rozlicza się w ${q.asset}, nie w USDT.`,
    `Depozyt: użyj osobnego subkonta tylko na ten plan i zostaw na nim kupione ${q.asset}. Stan ` +
      `konta to wartość kontraktu / jego bieżąca cena w ${q.asset} (dźwignia 1×): gdy cena ` +
      "rośnie, strata kontraktu jest pokryta wzrostem wartości depozytu, więc do dnia " +
      "wygaśnięcia konto nie wymaga dopłat. Nie wypłacaj tego depozytu.",
    "Jeśli wypełni się tylko jedna noga, anuluj drugą i zamknij pierwszą: nie zostawiaj jednej nogi.",
    `Do ${czas(okno, strefa)} nic nie rób: ruch ceny się znosi. Kontrakt rozliczy się sam ` +
      `w ${q.asset} o ${czas(q.expiry, strefa)} po średniej indeksu Deribit z ostatnich 30 minut.`,
    `Między ${czas(okno, strefa)} a ${czas(q.expiry, strefa)} sprzedawaj na Deribit (${para}) ` +
      `${q.asset} w równych częściach za łącznie ${procent(w, 0)} wartości kontraktu w USD. ` +
      `Reszta zostaje jako depozyt kontraktu do rozliczenia (Deribit wymaga co najmniej 4% ` +
      "wartości pozycji); nie sprzedawaj więcej, bo konto zbliży się do likwidacji.",
    `Od ${czas(po, strefa)} do ${czas(koniec, strefa)} sprzedaj w równych częściach całą resztę ` +
      `${q.asset} z subkonta (po opłatach zostaje dodatnia; dostajesz USDT, którego kurs do USD ` +
      "zwykle różni się o mniej niż 0,1%). W teście tak wykonane wyjście " +
      `(ceny spot Binance) różniło się od ceny rozliczenia najwyżej o ${procent(q.test_exit_gap, 2)}; ` +
      "sprzedaży na Deribit test nie mierzył, a całej kolejności nikt jeszcze nie wykonał na żywo: " +
      "przejdź ją najpierw na testnecie Deribit.",
  ];
}

/** „1 kontrakt”, „34 kontrakty”, „95 kontraktów”. */
export function kontraktyOdmiana(n: number): string {
  if (n === 1) return "1 kontrakt";
  const d = n % 10;
  const s = n % 100;
  return `${n} ${d >= 2 && d <= 4 && (s < 12 || s > 14) ? "kontrakty" : "kontraktów"}`;
}

/** Depozyt kontraktu USDⓈ-M w planie Binance (krok 3 planu): co najmniej 2,5× wartości. */
export const DEPOZYT_BINANCE = 2.5;

/**
 * Roczny zwrot na całym zaangażowanym kapitale (audyt 19.12.2026, B3.3; decyzja S46). Binance:
 * noga spot plus depozyt kontraktu 2,5× jego wartości, czyli 3,5× nogi; Deribit: depozytem
 * kontraktu jest kupiona waluta, więc kapitał to jedna noga.
 */
export function zwrotNaKapitale(q: QuarterlyPlan): number {
  return q.contract_type === "inverse" ? q.annual : q.annual / (1 + DEPOZYT_BINANCE);
}

/** Zysk znany przy wejściu, zwrot na kapitale i wynik testu słowami (liczby z API i z raportów
 * S12a i S24). Audyt 19.12.2026 (B3.1, B3.2): to arbitraż, nie przewidywanie, a wejścia
 * w jednym kontrakcie (i kontrakty BTC i ETH z tą samą datą) rozliczają się razem. */
export function kwartalnySlowami(q: QuarterlyPlan, strefa: string): string {
  // Deribit (S25, recenzja D3): kontrakt nie wymaga depozytu poza kupioną walutą
  const kapital =
    q.contract_type === "inverse"
      ? "depozytem kontraktu jest kupiona waluta"
      : `spot plus depozyt kontraktu ${liczba(DEPOZYT_BINANCE, 1)}× jego wartości`;
  return (
    `Zysk znany przy wejściu: ${procent(q.locked, 2)} wartości jednej nogi do ` +
    `${czas(q.expiry, strefa)} (po kosztach ${procent(q.cost, 2)}). W skali roku ` +
    `${procent(q.annual, 1)} od wartości jednej nogi, czyli około ` +
    `${procent(zwrotNaKapitale(q), 1)} od całego zaangażowanego kapitału (${kapital}). To ` +
    "arbitraż: zysk wynika z cen przy wejściu, nie z przewidywania kierunku. W teście " +
    `(${dataDnia(q.test_from)}–${dataDnia(q.test_to)}) ${kontraktyOdmiana(q.test_contracts)} i ` +
    `${q.test_entries} dni wejścia; wejścia w jednym kontrakcie rozliczają się razem, a kontrakty ` +
    "BTC i ETH tego samego dnia, więc niezależnych rozliczeń jest znacznie mniej niż wejść. Zysk " +
    `w ${procent(q.test_positive, 0)} wejść, średnio ${procent(q.test_mean, 2)}, najgorszy ` +
    `${procent(q.test_min, 2)}.`
  );
}

/** Ryzyka, których test nie obejmuje (audyt 19.12.2026, B3.4, D; decyzja S46): giełda,
 * dostępność w kraju, podatek i porównanie z bezpieczną alternatywą. */
export function kwartalneRyzyko(q: QuarterlyPlan): string {
  const gielda = GIELDA_KWARTALNA[q.exchange];
  return (
    `Czego test nie obejmuje: przez ${liczba(q.days, 0)} dni cały kapitał planu leży na ` +
    `${gielda}; upadłość albo zamrożenie wypłat giełdy (jak FTX w listopadzie 2022 r.) zabiera ` +
    `go niezależnie od premii. Sprawdź, czy ${gielda} obsługuje klientów z twojego kraju. Zysk ` +
    "to dochód do opodatkowania (w Polsce zwykle 19%, zeznanie PIT-38). Porównaj " +
    `${procent(zwrotNaKapitale(q), 1)} rocznie na kapitale z bezpieczną lokatą albo ` +
    "obligacjami: wejście ma sens tylko przy wyraźnie wyższym zwrocie."
  );
}

/** Brak sygnału kontraktu kwartalnego z powodem i aktualną premią (progi z API). */
export function kwartalnyBrak(q: QuarterlyPlan): string {
  const premia = `premia po kosztach ${procent(q.annual, 1)} w skali roku`;
  const k = `${q.contract} (${GIELDA_KWARTALNA[q.exchange]})`;
  if (q.no_signal === "za_krotko") {
    return `${k}: brak sygnału, do wygaśnięcia zostało ${liczba(q.days, 0)} dni (najmniej ${q.min_days}).`;
  }
  if (q.no_signal === "za_dlugo") {
    return (
      `${k}: brak sygnału, do wygaśnięcia ponad ${q.max_days} dni ` +
      `(${liczba(q.days, 0)}); ${premia}.`
    );
  }
  return `${k}: brak sygnału, ${premia} (próg ${procent(q.threshold_annual, 0)}).`;
}

/**
 * Carry (krok S9, decyzja S25): plan dwóch nóg słowami. Kup walutę na spot i sprzedaj
 * kontrakt wieczysty na tę samą ilość (ruch ceny się znosi), zleceniami z limitem, tylko do
 * `enter_until` (pewność dotyczy wejścia przy decyzji; recenzja S9, W1); jeśli wypełni się
 * jedna noga, nie zostawiać jej samej (W5); zamknąć obie nogi po rozliczeniu fundingu (W2).
 */
export function krokiCarry(c: CarrySignal, strefa: string, teraz: string | Date): string[] {
  const gielda = c.exchange === "okx" ? "OKX" : "Bybit";
  const zamknij =
    `Zamknij obie nogi po ${czas(c.close_by, strefa)} (po ${c.hours / 24} dniach), po ` +
    "rozliczeniu fundingu, najlepiej w ciągu godziny, też zleceniami z limitem.";
  if (new Date(teraz).getTime() > new Date(c.enter_until).getTime()) {
    return [
      `Okno wejścia minęło ${czas(c.enter_until, strefa)}: nie otwieraj teraz tej transakcji ` +
        "(pewność dotyczy wejścia w chwili decyzji, później funding i premia są inne).",
      `Jeśli otworzyłeś obie nogi na czas: ${zamknij.charAt(0).toLowerCase()}${zamknij.slice(1)}`,
    ];
  }
  return [
    `Na ${gielda} kup ${c.asset} na rynku spot (zlecenie z limitem, około ${cenaZLiczby(c.price)} ${c.quote}), najpóźniej do ${czas(c.enter_until, strefa)}.`,
    `Sprzedaj kontrakt wieczysty ${c.asset}${c.quote} na tę samą ilość ${c.asset} (zlecenie z limitem, bez dźwigni).`,
    "Jeśli w tym czasie wypełni się tylko jedna noga, anuluj drugą i zamknij pierwszą: nie zostawiaj jednej nogi.",
    "Ruch ceny się znosi: zysk na jednej nodze to strata na drugiej. Zarabiasz funding, gdy jest dodatni (zwykle; płacą go kupujący kontrakt), przy ujemnym płacisz ty.",
    zamknij,
  ];
}

/**
 * Wynik testu typu carry słowami, z regułą małej próby (n < minimum: bez procentów). `net`
 * carry to zwykły zwrot (funding + spadek premii − koszty), bez przeliczania z logarytmu
 * (recenzja S9, D1); wynik na nominał jednej nogi to mniej więcej połowa na cały kapitał (D2).
 */
export function carryTypSlowami(t: CarryTypeInfo, minimum: number): string {
  const okres = `${dataDnia(t.walk_forward_from)}–${dataDnia(t.walk_forward_to)}`;
  if (t.walk_forward_n < minimum) {
    return `Test poza próbą (${okres}): za mało sygnałów (${t.walk_forward_n} z ${minimum}).`;
  }
  return (
    `Test poza próbą (${okres}, jak na żywo, po kosztach zleceń z limitem ` +
    `${procent(t.cost, 2)}): ${t.walk_forward_n} sygnałów, trafność ${procent(t.walk_forward_hit_rate, 0)} ` +
    `(model obiecywał ${procent(t.walk_forward_mean_p, 0)}), średnio ` +
    `${procent(t.walk_forward_mean_net, 2)} na transakcję na nominał jednej nogi (około połowa ` +
    `tego na cały zaangażowany kapitał), zysk w ${t.walk_forward_months_positive} z ` +
    `${t.walk_forward_months} miesięcy.`
  );
}

/** Wynik testu carry w kolejnych latach i w ostatnich 12 miesiącach (recenzja S9, B1):
 * przewaga carry zależy od poziomu fundingu, więc liczy się też to, czy trwa teraz. */
export function carryLataSlowami(t: CarryTypeInfo, minimum: number): string {
  const lata = t.by_year
    .map((y) =>
      ocenialny(y.n, minimum)
        ? `${y.year}: ${y.n} sygnałów, trafność ${procent(y.hit_rate, 0)}, średnio ${procent(y.mean_net, 2)}`
        : `${y.year}: ${y.n} sygnałów (za mało do procentów)`,
    )
    .join("; ");
  const ostatni =
    t.recent_n === 0
      ? "w ostatnich 12 miesiącach testu żadnego sygnału (funding spadł prawie do zera)"
      : `w ostatnich 12 miesiącach testu ${t.recent_n} sygnałów` +
        (ocenialny(t.recent_n, minimum)
          ? `, trafność ${procent(t.recent_hit_rate, 0)}, średnio ${procent(t.recent_mean_net, 2)}`
          : "");
  return `${lata ? `Według lat: ${lata}; ` : ""}${ostatni}.`;
}

/**
 * Cotygodniowy trening carry (S11, decyzja S30): kiedy model trenował się ostatnio i kiedy typ
 * sam się włącza. Wynik przy wejściu godzinę po sygnale (recenzja S9, W3) z tą samą regułą
 * małej próby co reszta.
 */
export function carryTreningSlowami(t: CarryTypeInfo, minimum: number): string {
  const n = t.entry_1h_recent_n;
  const po1h =
    n === 0
      ? "żadnego sygnału"
      : ocenialny(n, minimum)
        ? `${n} sygnałów, trafność ${procent(t.entry_1h_recent_hit_rate, 0)}, średnio ${procent(t.entry_1h_recent_mean_net, 2)}`
        : `${n} sygnałów (za mało do procentów)`;
  return (
    `Model trenuje się sam co ${t.retrain_days} dni na nowych danych (ostatni trening ` +
    `${dataDnia(t.trained_at.slice(0, 10))}). Typ włącza się bez ręcznej zmiany, gdy cały test ` +
    `spełnia warunki przewagi, a w ostatnich 12 miesiącach testu ma co najmniej ${t.recent_min_n} ` +
    "sygnałów z trafnością co najmniej 60% i zyskiem po kosztach, także gdy te same sygnały " +
    `otworzyć godzinę później (teraz przy takim wejściu: ${po1h}). Wyłącza się, gdy przewaga ` +
    `znika albo od ostatniego udanego treningu minie ponad ${t.max_model_age_days} dni.`
  );
}

/** Rozliczone na żywo carry, z tą samą regułą małej próby co typy kierunku (W4). */
export function carryNaZywo(t: CarryTypeInfo, minimum: number): string {
  if (t.live_settled === 0) return "Na żywo: jeszcze nic nie rozliczono.";
  if (!ocenialny(t.live_settled, minimum)) {
    return `Na żywo: rozliczone ${t.live_settled} (za mało do oceny, potrzeba ${minimum}).`;
  }
  return (
    `Na żywo: rozliczone ${t.live_settled}, trafność ${procent(t.live_hit_rate ?? 0, 0)}, ` +
    `średnio ${procent(t.live_mean_net ?? 0, 2)} na transakcję.`
  );
}

/** Stan rozliczonej decyzji trybu cienia (S16). */
export const STAN_CIENIA: Record<ShadowWeek["status"], string> = {
  hit: "trafienie",
  miss: "pudło",
  void: "brak danych (jak pudło)",
};

function tygodni(n: number): string {
  if (n === 1) return "1 decyzji";
  return `${n} decyzji`;
}

/**
 * Wynik obserwacji hipotezy w trybie cienia (S16, decyzja S34) słowami: same liczby z API,
 * bez procentów (to nie jest pewność sygnału, a przy kilku tygodniach procent nic nie mówi).
 */
export function cienSlowami(h: ShadowHypothesis, strefa: string): string {
  if (h.status === "nieuruchomiona") {
    return `Zapisana przed testem, jeszcze nie działa: ${h.requires ?? "czeka na dane"}.`;
  }
  if (h.since === null || h.since === undefined) {
    if (h.hypothesis === "short_24h_s15") {
      // H2 (S18): decyzja dzienna tylko w dni z parą ocenioną na ≥ 0,55 (ocena, nie pewność)
      return "Decyzja codziennie o 06:00 UTC (short po otwarciu świecy 07:00), tylko gdy model oceni którąś parę na co najmniej 0,55; pierwsza po uzupełnieniu historii nowych źródeł, wynik dobę później. W przebiegu kontrolnym takich dni było ok. 17 w roku.";
    }
    if (h.hypothesis === "stablecoin_7d_s19") {
      // H3 (S20): decyzja tylko po nagłym wzroście podaży stablecoinów, bez nakładania
      return "Decyzja codziennie o 00:00 UTC, tylko gdy wzrost podaży stablecoinów z 30 dni jest w górnych 20% z ostatniego roku (kup BTC i ETH po otwarciu świecy 01:00, zamknij po 7 dniach); po każdej decyzji następna najwcześniej po 7 dniach, więc w teście 2024–2026 r. było ich ok. 13 w roku.";
    }
    return "Pierwsza decyzja w najbliższy poniedziałek o 00:00 UTC; wynik pojawi się tydzień później.";
  }
  const od = `W trybie cienia od ${czas(h.since, strefa)}`;
  if (h.settled === 0) {
    return `${od}; jeszcze nic nie rozliczono (decyzji w toku: ${h.open}).`;
  }
  const brak = h.void > 0 ? `, w tym ${h.void} bez pełnych danych (liczone jak pudło)` : "";
  const wynik = `${od}: trafione ${h.hits} z ${tygodni(h.settled)}${brak}.`;
  const suma = liczba(h.llr, 2);
  const granice = `potwierdzenie od ${liczba(h.upper, 2)}, odrzucenie od ${liczba(h.lower, 2)}`;
  if (h.status === "potwierdzona") {
    return `${wynik} Test sekwencyjny potwierdził hipotezę (${granice}). To nie włącza sygnałów: potrzebna jest decyzja właściciela i niezależna recenzja.`;
  }
  if (h.status === "odrzucona") {
    const kiedy = h.decided_at ? ` przy decyzji z ${czas(h.decided_at, strefa)}` : "";
    return `${wynik} Test sekwencyjny odrzucił hipotezę${kiedy}: koniec obserwacji, bez sygnałów.`;
  }
  return `${wynik} Test sekwencyjny trwa: suma ${suma} (${granice}).`;
}

/** Jedno badanie kierunku albo premii, zapisane przed liczeniem i zakończone raportem. */
export type Badanie = {
  krok: string;
  tytul: string;
  co: string;
  wynik: string;
  raport: string;
};

// Co sprawdziliśmy (S15, S19, S21, S22, S23): liczby przepisane z raportów w `docs/praca/`; każde
// badanie ma preregistrację albo zapisany przed testem warunek zaliczenia. Wynik negatywny
// pokazujemy tak samo jak pozytywny (ADR-0011, pkt 2: „liczby raportujemy uczciwie”).
export const BADANIA: readonly Badanie[] = [
  {
    krok: "S15",
    tytul: "Modele AI na kierunek ceny: LightGBM i Chronos-2",
    co: "LightGBM na BTC i ETH oraz na 20 parach od 2019 r., z cechami z cen, przepływów, danych on-chain, podaży stablecoinów, strachu i chciwości oraz premii Coinbase (72 warianty) i Chronos-2, model bazowy szeregów czasowych bez dotrenowania (6 wariantów); test poza próbą po kosztach.",
    wynik:
      "Żaden wariant nie spełnia warunku. Chronos-2 w teście od 21.10.2025 r.: long 24 h trafiał w 35,7% przy wyniku −0,80%, choć w okresie wyboru miał 49–68% (przeuczenie na hossie). Najbliżej był short 24 h z LightGBM: 65,2% na 313 sygnałach, ale tylko w 53 dniach, więc dolna granica pewności po dniach to 35%; obserwujemy go w trybie cienia.",
    raport: "docs/praca/raport-sygnaly-s15.md",
  },
  {
    krok: "S19",
    tytul: "Fabryka kandydatów: 226 konfiguracji z przyczyną ekonomiczną",
    co: "13 rodzin pomysłów (m.in. ranking i trend zwrotu, wybicie z zakresu, przewaga kupujących, strach i chciwość, premia Coinbase, napływ na giełdy, podaż stablecoinów) i 226 konfiguracji zapisanych przed liczeniem; wybór na latach 2019–2023, test 2024–2026 z korektą Holma na liczbę sprawdzonych pomysłów i wymogiem zysku w każdym roku.",
    wynik:
      "0 z 13 kandydatów przechodzi. Najbliżej: kup BTC i ETH na 7 dni po nagłym wzroście podaży stablecoinów, w teście 38 razy, trafione 57,9%, średnio +1,82% po kosztach i zysk w każdym roku, ale po korekcie Holma p = 0,68; obserwujemy go w trybie cienia.",
    raport: "docs/praca/raport-sygnaly-s19.md",
  },
  {
    krok: "S21",
    tytul: "Premia za zmienność: sprzedaż tygodniowych opcji put na Deribit",
    co: "6 hipotez zapisanych przed pobraniem danych: sprzedaż put BTC i ETH na tydzień przy trzech odległościach od ceny, po prawdziwych cenach transakcji Deribit od 22.11.2024 r. (95–107 tygodni), rozliczenie ceną dostawy, opłaty po stronie ostrożnej.",
    wynik:
      "0 z 6 hipotez przechodzi. Trafność jest wysoka, 74–94% tygodni, ale średni wynik jest ujemny w 5 z 6 hipotez (od −0,21% do +0,22% na tydzień), bo rzadkie duże straty zjadają drobne zyski; najgorszy tydzień to −26,9%. Wysoka trafność bez zysku nie jest przewagą, więc nie ma sygnału.",
    raport: "docs/praca/raport-sygnaly-s21.md",
  },
  {
    krok: "S22",
    tytul: "Strach w opcjach a kierunek ceny: indeks zmienności Deribit (DVOL)",
    co: "4 hipotezy zapisane przed pobraniem danych: kup BTC albo ETH na 7 dni, gdy opcje wyceniają dużo więcej zmienności, niż rynek naprawdę ma (premia za ryzyko), albo gdy zmienność z opcji nagle skacze (panika); dane DVOL od 2021 r., których wcześniej nie używaliśmy, test 2022–2026 po kosztach.",
    wynik:
      "0 z 4 hipotez przechodzi. Trafność 46–51% (67–94 transakcji), czyli tyle co bez żadnej informacji; wynik szedł za trendem rynku (zysk w latach wzrostów 2023–2024, strata w spadkach 2022 i 2026), a nie za sygnałem z opcji. Po korekcie Holma najniższe p = 0,86.",
    raport: "docs/praca/raport-sygnaly-s22.md",
  },
  {
    krok: "S23",
    tytul: "Zlecenia z limitem na granicach dotknięcia: kup daleko pod ceną, sprzedaj po powrocie",
    co: "4 hipotezy zapisane przed kodem: codziennie kup z limitem na dolnej granicy „w ciągu 24 h ani razu poniżej” (pewność 90% albo 95%) albo sprzedaj na górnej, zamknij po powrocie do ceny z chwili decyzji albo po 24 h; 20 par, 2021–2026, koszt 0,20%; potem niezależne przeliczenie i 18 monet, które upadły (LUNA, FTT, XMR i inne).",
    wynik:
      "Brak sygnału. Według miary z preregistracji kupno przechodzi (trafność dni 69–72%), ale niezależna kontrola wykazała, że tej miary nie da się zrealizować w portfelu. W portfelu, który da się prowadzić, zysk był w latach 2021–2025 (ok. +0,9% na transakcję przy granicy 95%), a w 2026 r. zniknął; przy ostrożnym wypełnieniu zleceń pewność przewagi spada poniżej progu. Test potwierdzający na danych od 17.12.2026 jest zapisany z góry (wynik po 01.08.2027).",
    raport: "docs/praca/raport-sygnaly-s23.md",
  },
];

/** Dziennik kontraktów z datą wygaśnięcia (S26b), jednym zdaniem: ile zapisanych i jak wyszły. */
export function dziennikKwartalnySlowami(d: QuarterlyLedger): string {
  if (d.entries.length === 0) {
    return (
      "Dziennik nie ma jeszcze wpisów. Pierwszy sygnał (premia po kosztach powyżej progu) " +
      "zapiszemy tu przed faktem i rozliczymy po wygaśnięciu."
    );
  }
  const otwarte = d.entries.filter((e) => e.status === "open").length;
  const czesci = [`zapisane sygnały: ${d.entries.length}`, `czeka na wygaśnięcie: ${otwarte}`];
  if (d.settled > 0) czesci.push(`rozliczone: ${d.settled}, z zyskiem: ${d.positive}`);
  if (d.void > 0) czesci.push(`bez cen po wygaśnięciu: ${d.void}`);
  return `${czesci.join("; ")}.`;
}

export const STAN_KWARTALNY: Record<QuarterlyLedgerEntry["status"], string> = {
  open: "czeka na wygaśnięcie",
  settled: "rozliczony",
  void: "brak cen po wygaśnięciu",
};
