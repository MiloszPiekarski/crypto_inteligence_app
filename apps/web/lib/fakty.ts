/** Fakty z dowodu agenta (`Evidence.facts`) opisane słowami. Klucze bez opisu trafiają do
 * „szczegółów technicznych” z nazwą z API, żeby nic nie znikało po cichu. Które liczby wolno
 * pokazać, rozstrzyga ta sama reguła co w trybie zaawansowanym (`faktUkryty` z lib/quant.ts,
 * lista dozwolonych z recenzji E12-2, B1; W1): ukryta liczba ma zamiast wartości powód. */

import { czas, liczba, procent } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { type NapisyEtykiet, rezimN } from "@/lib/napisy";
import { strataProsta, zwrotProsty } from "@/lib/ocena";
import { faktUkryty, type Ukrycie } from "@/lib/quant";
import { AGENCI_Z_PRZEWAGA } from "@/lib/sygnaly";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";

type Wartosc = number | string | boolean;

/** Powód ukrycia słowami karty agenta (te same etykiety co wniosek karty): brak przewagi
 * u agenta z potwierdzoną przewagą, inaczej „bez potwierdzonej przewagi”; szanse bez
 * sprawdzonej trafności; klucz spoza listy dozwolonych (decyzja pkt 20 stanu 07). */
function powod(u: Ukrycie, agent: string, e: NapisyEtykiet): string {
  if (u === "no_edge")
    return AGENCI_Z_PRZEWAGA.has(agent) ? e.bezPrzewagi : e.bezPotwierdzonejPrzewagi;
  return u === "unverified" ? e.bezSprawdzonejTrafnosci : e.bezPrzegladu;
}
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
  /** nazwa agenta z rejestru: pary częstości i szanse w faktach według `faktUkryty` */
  agentDowodu = "",
  jezyk: Jezyk = "pl",
): {
  glowne: Fakt[];
  techniczne: Fakt[];
} {
  const e: NapisyEtykiet = jezyk === "en" ? en.etykiety : pl.etykiety;
  const glowne: Fakt[] = [];
  const techniczne: Fakt[] = [];
  // recenzja E12-2, W1: jedna reguła dla obu trybów; obejmuje dawne reguły tego pliku
  // (`prob_*` i `p_up_state_*`: bez sprawdzonej trafności; `n_up`: para częstości, recenzja
  // S26, W3) oraz liczniki, próby, logity i klucze bez przeglądu
  const ukryty = (klucz: string) => faktUkryty(klucz, facts, agentDowodu);
  for (const [klucz, [opis, rodzaj]] of Object.entries(OPISY)) {
    const w = facts[klucz];
    if (w === undefined) continue;
    const u = ukryty(klucz);
    const wartosc = u ? powod(u, agentDowodu, e) : sformatuj(w, rodzaj, strefa, e, jezyk);
    glowne.push({ klucz, opis: jezyk === "en" ? (OPISY_EN[klucz] ?? opis) : opis, wartosc });
  }
  for (const [klucz, w] of Object.entries(facts).sort(([a], [b]) => a.localeCompare(b))) {
    if (klucz in OPISY) continue;
    const u = ukryty(klucz);
    const wartosc = u
      ? powod(u, agentDowodu, e)
      : typeof w === "number"
        ? liczba(w, Number.isInteger(w) ? 0 : 4, false, jezyk)
        : sformatuj(w, "tekst", undefined, e, jezyk);
    techniczne.push({ klucz, opis: opisTechniczny(klucz, e, jezyk), wartosc });
  }
  return { glowne, techniczne };
}
