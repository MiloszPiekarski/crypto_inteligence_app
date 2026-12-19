/** Fakty z dowodu agenta (`Evidence.facts`) opisane słowami. Klucze bez opisu trafiają do
 * „szczegółów technicznych” z nazwą z API, żeby nic nie znikało po cichu. */
import { rezim } from "@/lib/etykiety";
import { czas, liczba, procent } from "@/lib/format";
import { strataProsta, zwrotProsty } from "@/lib/ocena";
import { udzialWzrostow } from "@/lib/scenariusze";
import { BEZ_PRZEWAGI, szansaDoPokazania } from "@/lib/sygnaly";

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
  // audyt 14.12.2026, W3: liczba wzrostów wśród analogii (`n_up` z `k`) albo okien 24 h
  // (`n_up` z `n_windows`) to częstość; bliżej 50% bez licznika, jak `_plain_facts` w LLM
  const proba = facts.k ?? facts.n_windows;
  // w razie wątpliwości (brak liczebności próby) bez licznika, jak w LLM (recenzja S24, D2)
  const wzrostyUkryte = !(
    typeof facts.n_up === "number" &&
    typeof proba === "number" &&
    proba > 0 &&
    szansaDoPokazania(udzialWzrostow(facts.n_up, proba))
  );
  for (const [klucz, [opis, rodzaj]] of Object.entries(OPISY)) {
    const w = facts[klucz];
    if (w === undefined) continue;
    // decyzja S21: szansa stanu rynku (`prob_*`) tylko od 60% w którąś stronę, jak w danych
    // dla modelu językowego (`llm/_impl/narrator.py`, `_plain_facts`)
    const ukryta =
      (klucz.startsWith("prob_") && typeof w === "number" && !szansaDoPokazania(w)) ||
      (klucz === "n_up" && wzrostyUkryte);
    glowne.push({ klucz, opis, wartosc: ukryta ? BEZ_PRZEWAGI : sformatuj(w, rodzaj, strefa) });
  }
  for (const [klucz, w] of Object.entries(facts).sort(([a], [b]) => a.localeCompare(b))) {
    if (klucz in OPISY) continue;
    // decyzja S21: szansa wzrostu w stanie rynku tylko od 60% w którąś stronę
    const wartosc =
      typeof w === "number" && klucz.startsWith(P_UP_REZIMU)
        ? szansaDoPokazania(w)
          ? procent(w, 1)
          : BEZ_PRZEWAGI
        : typeof w === "number"
          ? liczba(w, Number.isInteger(w) ? 0 : 4)
          : sformatuj(w, "tekst");
    techniczne.push({ klucz, opis: opisTechniczny(klucz), wartosc });
  }
  return { glowne, techniczne };
}
