/** Etykiety interfejsu dla nazw technicznych z API (przekazane z E9: mapowanie nazw agentów). */
import type { DqStatus, RiskLevel } from "@/lib/typy";

export type OpisAgenta = { etykieta: string; krotko: string; odniesienie: boolean };

export const AGENCI: Record<string, OpisAgenta> = {
  trend: { etykieta: "Trend", krotko: "średnie EMA i siła trendu ADX", odniesienie: false },
  risk: {
    etykieta: "Ryzyko i zmienność",
    krotko: "zmienność (GARCH), VaR i scenariusze",
    odniesienie: false,
  },
  regime: { etykieta: "Reżim", krotko: "stan rynku z modelu ukrytych stanów", odniesienie: false },
  historical: {
    etykieta: "Historyczny (analogie)",
    krotko: "podobne sytuacje z historii",
    odniesienie: false,
  },
  ml_forecaster: {
    etykieta: "Model ML",
    krotko: "prognoza przedziału zwrotu (LightGBM)",
    odniesienie: false,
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
  crisis: "kryzys",
  unknown: "nieokreślony",
};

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
  end_of_test: "koniec testu",
};

export function powodWyjscia(kod: string): string {
  return POWODY_WYJSCIA[kod] ?? kod;
}

export const METODA_OCENY: Record<string, string> = {
  fusion: "połączenie agentów",
  best_agent: "najlepszy pojedynczy agent",
};
