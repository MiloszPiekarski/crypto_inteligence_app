/** Etykiety interfejsu dla nazw technicznych z API (przekazane z E9: mapowanie nazw agentów). */
import type { Direction, DqStatus, RiskLevel } from "@/lib/typy";

export type OpisAgenta = {
  etykieta: string;
  krotko: string;
  odniesienie: boolean;
  /** Co robi agent, po ludzku (poprawki interfejsu 10.12.2026, punkt 7). */
  poLudzku?: string;
};

export const AGENCI: Record<string, OpisAgenta> = {
  trend: {
    etykieta: "Trend",
    krotko: "średnie EMA, ADX, filtr Kalmana, kanał Donchiana i momentum",
    odniesienie: false,
    poLudzku: "Sprawdza, czy cena ostatnio rośnie, czy spada, i jak wyraźny jest ten ruch.",
  },
  risk: {
    etykieta: "Ryzyko i zmienność",
    krotko: "zmienność (GARCH), VaR i scenariusze",
    odniesienie: false,
    poLudzku: "Szacuje, jak mocno cena może się wahać i ile można stracić w złym dniu.",
  },
  regime: {
    etykieta: "Stan rynku",
    krotko: "stan rynku z modelu ukrytych stanów (HMM)",
    odniesienie: false,
    poLudzku:
      "Rozpoznaje stan rynku: trend w górę albo w dół, ruch boczny, duże albo skrajne wahania.",
  },
  historical: {
    etykieta: "Historyczny (analogie)",
    krotko: "k najbliższych sąsiadów w bibliotece sytuacji z historii",
    odniesienie: false,
    poLudzku: "Szuka najbardziej podobnych sytuacji w historii i sprawdza, co działo się po nich.",
  },
  ml_forecaster: {
    etykieta: "Model ML",
    krotko: "prognoza przedziału zwrotu (LightGBM)",
    odniesienie: false,
    poLudzku: "Model uczenia maszynowego: z 19 cech ceny i obrotów ocenia możliwy zakres zmian.",
  },
  mean_reversion: {
    etykieta: "Powrót do średniej",
    krotko: "proces Ornsteina-Uhlenbecka: uczciwa wartość i półokres powrotu",
    odniesienie: false,
    poLudzku: "Sprawdza, czy cena wyraźnie wraca do swojej średniej; jeśli nie, nie zgaduje (50%).",
  },
  levels: {
    etykieta: "Poziomy",
    krotko: "wsparcia i opory z punktów zwrotnych i profilu wolumenu",
    odniesienie: false,
    poLudzku:
      "Szuka cen, przy których rynek wcześniej zawracał, i sprawdza, jak reagował przy nich.",
  },
  derivatives: {
    etykieta: "Derywaty",
    krotko: "funding, zmiana open interest i przegrzanie rynku",
    odniesienie: false,
    poLudzku:
      "Sprawdza, ile płacą gracze z dźwignią i czy rynek nie jest przegrzany; ocenia, co działo się po podobnym fundingu.",
  },
  baseline_50: {
    etykieta: "Punkt odniesienia: stałe 50%",
    krotko: "zawsze 50%",
    odniesienie: true,
  },
  baseline_freq: {
    etykieta: "Punkt odniesienia: częstość z historii",
    krotko: "częstość wzrostów w historii",
    odniesienie: true,
  },
  baseline_persistence: {
    etykieta: "Punkt odniesienia: kierunek jak ostatnio",
    krotko: "kierunek z ostatnich 24 h",
    odniesienie: true,
  },
  baseline_vol: {
    etykieta: "Punkt odniesienia: zmienność z historii",
    krotko: "przedział zmian z historii pary",
    odniesienie: true,
  },
};

export const KOLEJNOSC_AGENTOW = ["trend", "risk", "regime", "historical", "ml_forecaster"];

/** Etykieta agenta; nieznana nazwa zostaje pokazana jawnie jako nazwa techniczna. */
export function agent(nazwa: string): string {
  return AGENCI[nazwa]?.etykieta ?? `agent „${nazwa}”`;
}

export function czyOdniesienie(nazwa: string): boolean {
  return AGENCI[nazwa]?.odniesienie ?? false;
}

/** Zamienia techniczne nazwy agentów w tekście z API na etykiety (E9, D9). */
export function zEtykietamiAgentow(tekst: string): string {
  return tekst
    .replace(/\b[a-z][a-z0-9]*(?:_[a-z0-9]+)*\b/g, (slowo) =>
      slowo in AGENCI ? agent(slowo) : slowo,
    )
    .replace(/\bbez p_up\b/g, "bez szansy wzrostu")
    .replace(/\bp_up\b/g, "szansa wzrostu")
    .replace(/\(status: ([a-z_]+)\)/g, (calosc, kod: string) =>
      // statusy jakości danych z komunikatów API słowami (audyt E12b, nr 19)
      kod in DQ ? `(stan danych: ${DQ[kod as DqStatus]})` : calosc,
    );
}

const REZIMY: Record<string, string> = {
  trend_up: "trend wzrostowy",
  trend_down: "trend spadkowy",
  range: "ruch boczny",
  high_volatility: "wysoka zmienność",
  // „kryzys” czytano jako krach przy parach rosnących o 7–11%; to stan o największych wahaniach
  // (audyt 19.12.2026, C2; decyzja S46)
  crisis: "skrajne wahania",
  unknown: "nieokreślony",
};

/** Pierwsza wielka litera (nazwa stanu na początku zdania). */
export function zWielkiej(t: string): string {
  return t.charAt(0).toUpperCase() + t.slice(1);
}

export function rezim(kod: string | null | undefined): string {
  if (kod == null) return "brak oceny";
  return REZIMY[kod] ?? `nieznany („${kod}”)`;
}

const DQ: Record<DqStatus, string> = {
  ok: "aktualne",
  degraded: "niepełne",
  stale: "nieaktualne",
  down: "brak",
};

export function jakoscDanych(status: DqStatus | null | undefined): string {
  return status == null ? "brak informacji" : DQ[status];
}

export const POZIOMY_RYZYKA: RiskLevel[] = ["niskie", "podwyższone", "wysokie"];
export const TOKEN_RYZYKA: Record<RiskLevel, string> = {
  niskie: "ryzyko-niskie",
  podwyższone: "ryzyko-podwyzszone",
  wysokie: "ryzyko-wysokie",
};

const POWODY_WYJSCIA: Record<string, string> = {
  signal: "sygnał",
  stop_loss: "SL",
  take_profit: "TP",
  trailing_stop: "przesuwany SL",
  time_limit: "limit czasu",
  drawdown_stop: "wyłącznik strat",
  liquidation: "likwidacja",
  end_of_test: "koniec testu",
};

export function powodWyjscia(kod: string): string {
  return POWODY_WYJSCIA[kod] ?? kod;
}

/** Werdykt kierunku w 24 h z API (`direction`; decyzja właściciela 09.12.2026): strona tylko
 * przy przewadze zmierzonej na historii, inaczej „brak przewagi”. Znak jak przy zmianie ceny. */
export const WERDYKT: Record<Direction, { tekst: string; znak: string; klasa: string }> = {
  up: { tekst: "przewaga wzrostu", znak: "▲", klasa: "kierunek-wzrost" },
  down: { tekst: "przewaga spadku", znak: "▼", klasa: "kierunek-spadek" },
  no_edge: { tekst: "brak przewagi", znak: "■", klasa: "kierunek-neutralny" },
};

export function werdykt(k: Direction | null | undefined): string {
  return k ? `${WERDYKT[k].znak} ${WERDYKT[k].tekst}` : "brak oceny kierunku";
}

export const OPIS_WERDYKTU =
  "Strona (wzrost albo spadek) pojawia się tylko wtedy, gdy ocena ma przewagę sprawdzoną na historii i szansa wynosi co najmniej 60% w którąś stronę (wzrost albo spadek); bliżej 50% panel nie pokazuje liczby. Gdy żaden model nie przewiduje kierunku na 24 h lepiej niż częstość wzrostów z historii, ocena mówi „brak przewagi” zamiast zgadywać.";

export const METODA_OCENY: Record<string, string> = {
  fusion: "połączenie agentów",
  best_agent: "najlepszy pojedynczy agent",
};
