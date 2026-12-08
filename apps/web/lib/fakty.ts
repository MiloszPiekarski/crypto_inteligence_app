/** Fakty z dowodu agenta (`Evidence.facts`) opisane słowami. Klucze bez opisu trafiają do
 * „szczegółów technicznych” z nazwą z API, żeby nic nie znikało po cichu. */
import { rezim } from "@/lib/etykiety";
import { czas, liczba, procent } from "@/lib/format";
import { strataProsta, zwrotProsty } from "@/lib/ocena";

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
  ema_20_dist: ["Cena względem średniej EMA 20", "procent2"],
  ema_50_slope_24h: ["Nachylenie EMA 50 z 24 h (w jednostkach zmienności)", "liczba2"],
  adx_14: ["Siła trendu ADX 14 (0–100)", "liczba1"],
  vol_realized_24h: ["Zmienność z ostatnich 24 h", "procent2"],
  sigma_24h: ["Prognozowana zmienność na 24 h", "procent2"],
  var_95: ["VaR 95% na 24 h (strata)", "strata"],
  cvar_95: ["CVaR 95% na 24 h (strata)", "strata"],
  garch_persistence: ["Trwałość zmienności (GARCH)", "liczba3"],
  model: ["Model zmienności", "tekst"],
  regime: ["Rozpoznany reżim", "rezim"],
  prob_trend_up: ["Prawdopodobieństwo: trend wzrostowy", "procent1"],
  prob_trend_down: ["Prawdopodobieństwo: trend spadkowy", "procent1"],
  prob_range: ["Prawdopodobieństwo: ruch boczny", "procent1"],
  prob_high_volatility: ["Prawdopodobieństwo: wysoka zmienność", "procent1"],
  prob_crisis: ["Prawdopodobieństwo: kryzys", "procent1"],
  k: ["Liczba podobnych sytuacji w historii", "calkowita"],
  n_up: ["W tym zakończonych wzrostem po 24 h", "calkowita"],
  first_analog: ["Najstarsza podobna sytuacja", "czas"],
  last_analog: ["Najnowsza podobna sytuacja", "czas"],
  q10_ret_24h: ["Dolna granica prognozy zwrotu (kwantyl 10%)", "zwrot"],
  q90_ret_24h: ["Górna granica prognozy zwrotu (kwantyl 90%)", "zwrot"],
  features_with_value: ["Cechy z wartością w tej godzinie", "calkowita"],
  features_total: ["Cechy używane przez model", "calkowita"],
  n_windows: ["Liczba okien 24 h w historii", "calkowita"],
};

function sformatuj(w: Wartosc, rodzaj: Rodzaj, strefa?: string): string {
  if (typeof w === "boolean") return w ? "tak" : "nie";
  if (typeof w === "string") {
    if (rodzaj === "rezim") return rezim(w);
    if (rodzaj === "czas") return czas(w, strefa);
    return w;
  }
  switch (rodzaj) {
    // agenci zapisują zwroty i straty logarytmicznie; ludziom pokazujemy zwrot prosty (D13)
    case "zwrot":
      return procent(zwrotProsty(w), 2);
    case "strata":
      return procent(strataProsta(w), 2);
    case "procent2":
      return procent(w, 2);
    case "procent1":
      return procent(w, 1);
    case "liczba1":
      return liczba(w, 1);
    case "liczba2":
      return liczba(w, 2);
    case "liczba3":
      return liczba(w, 3);
    default:
      return liczba(w, 0, true);
  }
}

const P_UP_REZIMU = "p_up_state_";

/** Klucz bez opisu zostaje nazwą z API; wyjątek: nazwa reżimu w kluczu dostaje etykietę. */
function opisTechniczny(klucz: string): string {
  if (klucz.startsWith(P_UP_REZIMU)) {
    return `Szansa wzrostu w stanie „${rezim(klucz.slice(P_UP_REZIMU.length))}”`;
  }
  return klucz;
}

export type Fakt = { klucz: string; opis: string; wartosc: string };

export function opisaneFakty(
  facts: Record<string, Wartosc>,
  strefa?: string,
): {
  glowne: Fakt[];
  techniczne: Fakt[];
} {
  const glowne: Fakt[] = [];
  const techniczne: Fakt[] = [];
  for (const [klucz, [opis, rodzaj]] of Object.entries(OPISY)) {
    const w = facts[klucz];
    if (w !== undefined) glowne.push({ klucz, opis, wartosc: sformatuj(w, rodzaj, strefa) });
  }
  for (const [klucz, w] of Object.entries(facts).sort(([a], [b]) => a.localeCompare(b))) {
    if (klucz in OPISY) continue;
    const wartosc =
      typeof w === "number" ? liczba(w, Number.isInteger(w) ? 0 : 4) : sformatuj(w, "tekst");
    techniczne.push({ klucz, opis: opisTechniczny(klucz), wartosc });
  }
  return { glowne, techniczne };
}
