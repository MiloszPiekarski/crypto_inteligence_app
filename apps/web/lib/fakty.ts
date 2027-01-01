/** Fakty z dowodu agenta (`Evidence.facts`) opisane słowami. Klucze bez opisu trafiają do
 * „szczegółów technicznych” z nazwą z API, żeby nic nie znikało po cichu. */

import { czas, liczba, procent } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { type NapisyEtykiet, rezimN } from "@/lib/napisy";
import { strataProsta, zwrotProsty } from "@/lib/ocena";
import { udzialWzrostow } from "@/lib/scenariusze";
import { AGENCI_Z_PRZEWAGA, szansaDoPokazania } from "@/lib/sygnaly";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";

type Wartosc = number | string | boolean;
type Rodzaj =
  | "procent2"
  | "zwrot"
  | "strata"
  | "procent1"
  | "liczba1"
  | "liczba2"
  | "liczba3"
  | "calkowita"
  | "tekst"
  | "rezim"
  | "czas";

const OPISY: Record<string, [string, Rodzaj]> = {
  ema_20_dist: ["Cena względem średniej z 20 godzin (EMA 20)", "procent2"],
  ema_50_slope_24h: [
    "Kierunek średniej z 50 godzin w ostatniej dobie (EMA 50, w jednostkach zmienności)",
    "liczba2",
  ],
  adx_14: ["Siła trendu (ADX 14, skala 0–100)", "liczba1"],
  vol_realized_24h: ["Wahania ceny w ostatnich 24 h", "procent2"],
  sigma_24h: ["Przewidywane wahania ceny w 24 h", "procent2"],
  var_95: ["Strata w złym dniu, raz na 20 dni (VaR 95%)", "strata"],
  cvar_95: ["Średnia strata w 1 z 20 najgorszych dni (CVaR 95%)", "strata"],
  garch_persistence: ["Jak długo utrzymują się duże wahania (GARCH)", "liczba3"],
  model: ["Model wahań ceny", "tekst"],
  regime: ["Rozpoznany stan rynku", "rezim"],
  prob_trend_up: ["Szansa: trend wzrostowy", "procent1"],
  prob_trend_down: ["Szansa: trend spadkowy", "procent1"],
  prob_range: ["Szansa: ruch boczny", "procent1"],
  prob_high_volatility: ["Szansa: wysoka zmienność", "procent1"],
  prob_crisis: ["Szansa: skrajne wahania", "procent1"],
  k: ["Liczba podobnych sytuacji w historii", "calkowita"],
  n_up: ["W tym zakończonych wzrostem po 24 h", "calkowita"],
  first_analog: ["Najstarsza podobna sytuacja", "czas"],
  last_analog: ["Najnowsza podobna sytuacja", "czas"],
  q10_ret_24h: ["Dolna granica prognozy zmiany ceny (kwantyl 10%)", "zwrot"],
  q90_ret_24h: ["Górna granica prognozy zmiany ceny (kwantyl 90%)", "zwrot"],
  features_with_value: ["Cechy z wartością w tej godzinie", "calkowita"],
  features_total: ["Cechy używane przez model", "calkowita"],
  n_windows: ["Liczba okien 24 h w historii", "calkowita"],
};

/** Te same opisy po angielsku (E12, EN część 3); rodzaje wartości bez zmian. */
const OPISY_EN: Record<string, string> = {
  ema_20_dist: "Price vs the 20-hour average (EMA 20)",
  ema_50_slope_24h:
    "Direction of the 50-hour average over the last day (EMA 50, in volatility units)",
  adx_14: "Trend strength (ADX 14, scale 0–100)",
  vol_realized_24h: "Price swings in the last 24 h",
  sigma_24h: "Expected price swings in 24 h",
  var_95: "Loss on a bad day, once in 20 days (VaR 95%)",
  cvar_95: "Average loss on 1 of the 20 worst days (CVaR 95%)",
  garch_persistence: "How long large swings last (GARCH)",
  model: "Price swing model",
  regime: "Recognised market state",
  prob_trend_up: "Chance: uptrend",
  prob_trend_down: "Chance: downtrend",
  prob_range: "Chance: sideways",
  prob_high_volatility: "Chance: high volatility",
  prob_crisis: "Chance: extreme swings",
  k: "Number of similar situations in history",
  n_up: "Of which ended with a rise after 24 h",
  first_analog: "Oldest similar situation",
  last_analog: "Most recent similar situation",
  q10_ret_24h: "Lower bound of the price change forecast (10% quantile)",
  q90_ret_24h: "Upper bound of the price change forecast (90% quantile)",
  features_with_value: "Features with a value in this hour",
  features_total: "Features used by the model",
  n_windows: "Number of 24 h windows in history",
};

function sformatuj(
  w: Wartosc,
  rodzaj: Rodzaj,
  strefa: string | undefined,
  e: NapisyEtykiet,
  jezyk: Jezyk,
): string {
  if (typeof w === "boolean") return jezyk === "en" ? (w ? "yes" : "no") : w ? "tak" : "nie";
  if (typeof w === "string") {
    if (rodzaj === "rezim") return rezimN(e, w);
    if (rodzaj === "czas") return czas(w, strefa, jezyk);
    return w;
  }
  switch (rodzaj) {
    // agenci zapisują zwroty i straty logarytmicznie; ludziom pokazujemy zwrot prosty (D13)
    case "zwrot":
      return procent(zwrotProsty(w), 2, jezyk);
    case "strata":
      return procent(strataProsta(w), 2, jezyk);
    case "procent2":
      return procent(w, 2, jezyk);
    case "procent1":
      return procent(w, 1, jezyk);
    case "liczba1":
      return liczba(w, 1, false, jezyk);
    case "liczba2":
      return liczba(w, 2, false, jezyk);
    case "liczba3":
      return liczba(w, 3, false, jezyk);
    default:
      return liczba(w, 0, true, jezyk);
  }
}

const P_UP_REZIMU = "p_up_state_";

/** Klucz bez opisu zostaje nazwą z API; wyjątek: nazwa reżimu w kluczu dostaje etykietę. */
function opisTechniczny(klucz: string, e: NapisyEtykiet, jezyk: Jezyk): string {
  if (klucz.startsWith(P_UP_REZIMU)) {
    const stan = rezimN(e, klucz.slice(P_UP_REZIMU.length));
    return jezyk === "en"
      ? `Chance of a rise in the “${stan}” state`
      : `Szansa wzrostu w stanie „${stan}”`;
  }
  return klucz;
}

export type Fakt = { klucz: string; opis: string; wartosc: string };

export function opisaneFakty(
  facts: Record<string, Wartosc>,
  strefa?: string,
  /** nazwa agenta: licznik wzrostów (`n_up`) tylko dla agenta z potwierdzoną przewagą */
  agentDowodu = "",
  jezyk: Jezyk = "pl",
): {
  glowne: Fakt[];
  techniczne: Fakt[];
} {
  const e: NapisyEtykiet = jezyk === "en" ? en.etykiety : pl.etykiety;
  const glowne: Fakt[] = [];
  const techniczne: Fakt[] = [];
  // audyt 14.12.2026, W3: liczba wzrostów wśród analogii (`n_up` z `k`) albo okien 24 h
  // (`n_up` z `n_windows`) to częstość; bliżej 50% bez licznika, jak `_plain_facts` w LLM
  const proba = facts.k ?? facts.n_windows;
  // w razie wątpliwości (brak liczebności próby) bez licznika, jak w LLM (recenzja S24, D2)
  // recenzja S26, W3: `n_up` z `k` to ta sama informacja co szansa agenta, więc tylko dla
  // agenta z potwierdzoną przewagą (`AGENCI_Z_PRZEWAGA`, dziś żaden), jak w danych dla LLM
  const wzrostyUkryte = !(
    AGENCI_Z_PRZEWAGA.has(agentDowodu) &&
    typeof facts.n_up === "number" &&
    typeof proba === "number" &&
    proba > 0 &&
    szansaDoPokazania(udzialWzrostow(facts.n_up, proba))
  );
  for (const [klucz, [opis, rodzaj]] of Object.entries(OPISY)) {
    const w = facts[klucz];
    if (w === undefined) continue;
    // audyt 19.12.2026 (C2; recenzja S26, B1): szansa stanu rynku (`prob_*`, filtr HMM) nie ma
    // sprawdzonej trafności, więc bez liczby, jak w danych dla modelu językowego (`_plain_facts`)
    const wartosc = klucz.startsWith("prob_")
      ? e.bezSprawdzonejTrafnosci
      : klucz === "n_up" && wzrostyUkryte
        ? e.bezPotwierdzonejPrzewagi
        : sformatuj(w, rodzaj, strefa, e, jezyk);
    glowne.push({ klucz, opis: jezyk === "en" ? (OPISY_EN[klucz] ?? opis) : opis, wartosc });
  }
  for (const [klucz, w] of Object.entries(facts).sort(([a], [b]) => a.localeCompare(b))) {
    if (klucz in OPISY) continue;
    // audyt 19.12.2026 (C2; recenzja S26, B1): szansa wzrostu w stanie rynku bez liczby
    const wartosc =
      typeof w === "number" && klucz.startsWith(P_UP_REZIMU)
        ? e.bezSprawdzonejTrafnosci
        : typeof w === "number"
          ? liczba(w, Number.isInteger(w) ? 0 : 4, false, jezyk)
          : sformatuj(w, "tekst", undefined, e, jezyk);
    techniczne.push({ klucz, opis: opisTechniczny(klucz, e, jezyk), wartosc });
  }
  return { glowne, techniczne };
}
