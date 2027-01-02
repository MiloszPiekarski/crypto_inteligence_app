/** Surowe liczby oceny i dowodów agentów dla trybu zaawansowanego (E12-2, persona quant):
 * te same dane z API co na stronie aktywa, bez zamiany na słowa, w tabelach i w plikach CSV
 * i JSON. Reguły prezentacji wyników zostają: szansa wzrostu bez przewagi (poniżej 60% w każdą
 * stronę, ADR-0011 pkt 2) i liczby bez sprawdzonej trafności są ukryte tak samo jak w trybie
 * zwykłym (`szansaDoPokazania`, `szansaAgentaDoPokazania`, reguły `lib/fakty.ts`), także
 * w plikach do pobrania; ukrycie jest jawne (pole `note` / `hidden`), nie znika po cichu. */

import { udzialWzrostow } from "@/lib/scenariusze";
import { AGENCI_Z_PRZEWAGA, szansaAgentaDoPokazania, szansaDoPokazania } from "@/lib/sygnaly";
import type { Assessment, Evidence, Quantiles } from "@/lib/typy";

export type Wartosc = number | string | boolean;
/** Powód ukrycia liczby: `no_edge` = szansa bez przewagi albo agent bez potwierdzonej
 * przewagi; `unverified` = liczba bez sprawdzonej trafności (szanse stanu rynku);
 * `unreviewed` = klucz faktu spoza listy dozwolonych (`FAKTY_DOZWOLONE`), jeszcze bez
 * przeglądu reguł prezentacji: domyślnie ukryty, nie pokazany. */
export type Ukrycie = "no_edge" | "unverified" | "unreviewed";
export type Pole = { wartosc: Wartosc | null; ukryte: Ukrycie | null };

export const KWANTYLE = [
  "q05",
  "q25",
  "q50",
  "q75",
  "q95",
] as const satisfies readonly (keyof Quantiles)[];

/** Pola oceny z API (typy z OpenAPI, `lib/typy.ts`) i szansa jako `Pole` z powodem ukrycia. */
export type SurowaOcena = Pick<
  Assessment,
  | "assessment_id"
  | "as_of"
  | "horizon"
  | "method"
  | "source_agent"
  | "direction"
  | "regime"
  | "quantiles"
  | "disagreement"
  | "missing_agents"
  | "evidence_ids"
  | "fusion_version"
  | "rules_version"
  | "templates_version"
> & {
  risk_level: Assessment["risk"]["level"];
  risk_codes: Assessment["risk"]["reasons"][number]["code"][];
  p_up: Pole;
};

export type SurowyFakt = { klucz: Extract<keyof Evidence["facts"], string>; pole: Pole };

/** Pola dowodu z API i szansa jako `Pole`; fakty według klucza. */
export type SurowyDowod = Pick<
  Evidence,
  | "evidence_id"
  | "model_version"
  | "status"
  | "horizon"
  | "as_of"
  | "data_cutoff"
  | "regime_view"
  | "quantiles"
  | "invalidation"
> & {
  agent: Evidence["agent"]["name"];
  agent_version: Evidence["agent"]["version"];
  p_up: Pole;
  facts: SurowyFakt[];
};

export type Surowe = { ocena: SurowaOcena | null; dowody: SurowyDowod[] };

const jawne = (wartosc: Wartosc | null): Pole => ({ wartosc, ukryte: null });

/** Szansa wzrostu: liczba tylko przy przewadze ≥ 60% w którąś stronę (dla agenta także
 * z potwierdzoną przewagą); brak liczby w API zostaje brakiem, nie ukryciem. */
function szansa(p: number | null, pokazac: boolean): Pole {
  if (p === null) return jawne(null);
  return pokazac ? jawne(p) : { wartosc: null, ukryte: "no_edge" };
}

/** Liczniki częstości (licznik, próba): udział (licznik + 1) / (próba + 2) to wprost szansa
 * agenta (`p_up` albo jej dopełnienie), więc obie liczby pary są pokazywane tylko tam, gdzie
 * byłaby pokazana ta szansa: agent z potwierdzoną przewagą i udział ≥ 60% w którąś stronę
 * (jak `n_up`, recenzja S26, W3; recenzja E12-2, B1). Próba też jest ukryta, bo razem z nią
 * ukrycie licznika nic nie daje, gdy licznik wynika z innych liczb. Klucz: agent z rejestru
 * (`agents.yaml`), źródło: `agents/_impl/agents.py`. */
export const PARY_CZESTOSCI: Readonly<
  Record<string, readonly { licznik: string; proba: string }[]>
> = {
  // p_up = (n_up + 1) / (k + 2)
  historical: [{ licznik: "n_up", proba: "k" }],
  // p_up = (n_up + 1) / (n_windows + 2)
  baseline_freq: [{ licznik: "n_up", proba: "n_windows" }],
  // p_same_direction = (n_same_direction + 1) / (n_windows + 2); p_up = p_same albo 1 − p_same
  baseline_persistence: [{ licznik: "n_same_direction", proba: "n_windows" }],
  // p_up = (bucket_up + 1) / (bucket_n + 2)
  derivatives: [{ licznik: "bucket_up", proba: "bucket_n" }],
  // tryb `support`: p_up = (bounces + 1) / (touches + 2); `resistance`: 1 − (rejections + 1) / (touches + 2)
  levels: [
    { licznik: "support_bounces", proba: "support_touches" },
    { licznik: "resistance_rejections", proba: "resistance_touches" },
  ],
};

/** Fakty, które same są szansą (wartość w [0, 1] albo logit), z regułą pokazania. */
const SZANSE_W_FAKTACH: Readonly<Record<string, "szansa" | "logit">> = {
  // baseline_persistence: szansa powtórzenia kierunku; z widocznym `last_24h_log_return`
  // daje wprost ukryte `p_up` (recenzja E12-2, B1)
  p_same_direction: "szansa",
  // Trend: p_up = 1 / (1 + e^−logit) (pkt 19 stanu 07)
  logit: "logit",
  // ML: wartość bazowa SHAP kierunku (logit średniej szansy z danych uczących, przed
  // kalibracją). Ukryta, bo sama jest szansą (logit ok. 0, czyli ok. 50%). Uwaga z ponownej
  // recenzji E12-2 (N1): ukrycie nie chroni przed rachunkiem, bo suma udziałów SHAP daje
  // szansę przed kalibracją prawie bez bazy; to ta sama klasa co decyzja D1 (pkt 19 (h))
  shap_dir_base: "logit",
};

/** LISTA DOZWOLONYCH kluczy liczbowych faktów (recenzja E12-2, B1): jedyne liczby faktów
 * pokazywane bez warunku. Każdy klucz przejrzany w kodzie agentów
 * (`services/platform/src/goatcash/agents/_impl/agents.py`, `ml/_impl/forecaster.py`,
 * `ml/_impl/explain.py`) i żaden nie jest szansą, licznikiem wyników ani wartością, z której
 * szansa kierunku wynika wprost. Każda inna liczba jest ukryta z powodem `unreviewed`
 * (domyślnie bezpiecznie: nowy klucz agenta wymaga decyzji tutaj, test w lib/quant.test.ts).
 * Parametry i rozkłady, z których szansę da się policzyć dopiero rachunkiem (współczynniki
 * Trend, `expected_log_return_24h` / `sd_log_24h`, kwantyle), zostają: decyzja pkt 19 (e)
 * w `docs/produkt/stan/07.md`. */
export const FAKTY_DOZWOLONE: Readonly<Record<string, string>> = {
  // --- Trend: cechy wejściowe modelu (odległości, nachylenia, siła trendu, zmienność)
  ema_20_dist: "odległość ceny od EMA 20 (cecha)",
  ema_50_slope_24h: "nachylenie EMA 50 w 24 h (cecha)",
  adx_14: "siła trendu ADX 0–100, bez kierunku (cecha; także Mean Reversion)",
  vol_realized_24h: "zmienność zrealizowana 24 h (cecha; także Levels)",
  donchian_pos_168h: "położenie ceny w kanale Donchiana 7 dni, 0–1 (cecha, nie szansa)",
  ret_log_168h: "zwrot logarytmiczny 7 dni (przeszłość)",
  kalman_fair_value: "uczciwa wartość z filtru Kalmana (cena)",
  kalman_gain: "wzmocnienie filtru Kalmana (parametr filtru)",
  kalman_deviation_sigma: "odchylenie ceny od uczciwej wartości w σ (cecha)",
  fit_samples: "liczba próbek dopasowania modelu (bez wyników kierunku)",
  // współczynniki regresji logistycznej: parametry modelu (decyzja pkt 19 (e))
  coef_ema_20_dist: "współczynnik modelu Trend (parametr)",
  coef_ema_50_slope: "współczynnik modelu Trend (parametr)",
  coef_adx_directional: "współczynnik modelu Trend (parametr)",
  coef_kalman_dev: "współczynnik modelu Trend (parametr)",
  coef_donchian: "współczynnik modelu Trend (parametr)",
  coef_momentum_168h: "współczynnik modelu Trend (parametr)",
  // --- Ryzyko: zmienność i straty w ogonie (bez kierunku)
  sigma_24h: "odchylenie zwrotu 24 h",
  sigma_24h_ewma: "odchylenie zwrotu 24 h (EWMA)",
  sigma_24h_garch: "odchylenie zwrotu 24 h (GARCH)",
  var_95: "VaR 95% (strata w ogonie)",
  cvar_95: "CVaR 95% (strata w ogonie)",
  var_95_simple: "VaR 95% jako zwrot prosty",
  n_returns: "liczba zwrotów w oknie (bez kierunku)",
  multipliers_samples: "liczba próbek kalibracji mnożników kwantyli",
  garch_alpha: "parametr GARCH α",
  garch_beta: "parametr GARCH β",
  garch_persistence: "trwałość zmienności GARCH α + β",
  // --- Stan rynku: tylko liczba obserwacji (szanse stanów: `prob_*`, `p_up_state_*` ukryte)
  steps_observed: "liczba obserwacji filtru HMM",
  // --- Historyczny: rozmiar biblioteki i odległość analogii (bez ich wyników)
  library_size: "rozmiar biblioteki analogii",
  mean_distance: "średnia odległość analogii w przestrzeni cech",
  // --- baseline_vol: próba kwantyli z historii (bez licznika wzrostów; w baseline_freq
  // i baseline_persistence ten sam klucz jest w parze częstości, która ma pierwszeństwo)
  n_windows: "liczba okien 24 h próby kwantyli (baseline_vol)",
  sigma_24h_historical: "odchylenie historycznych zwrotów 24 h",
  // --- baseline_persistence: zwrot z przeszłości (kierunek nie daje szansy bez ukrytego
  // `p_same_direction`)
  last_24h_log_return: "zwrot logarytmiczny ostatnich 24 h (przeszłość)",
  // --- Mean Reversion: parametry procesu OU i wskaźniki (decyzja pkt 19 (e) dla prognozy)
  ar1_b: "współczynnik AR(1) (parametr)",
  t_stat: "statystyka t dla κ (istotność powrotu, bez kierunku)",
  n_pairs: "liczba par godzin dopasowania AR(1)",
  zscore_close_168h: "z-score ceny w 7 dniach (cecha)",
  rsi_14: "RSI 14, 0–100 (wskaźnik, nie szansa)",
  bb_pctb_20: "%B wstęg Bollingera (położenie ceny, nie szansa)",
  kappa_per_hour: "szybkość powrotu κ na godzinę (parametr)",
  half_life_hours: "półokres powrotu w godzinach",
  fair_value: "średnia procesu OU (cena)",
  expected_log_return_24h: "oczekiwany zwrot 24 h (rozkład jak kwantyle; pkt 19 (e))",
  sd_log_24h: "odchylenie zwrotu 24 h z procesu OU (rozkład; pkt 19 (e))",
  // --- Levels: ceny i odległości poziomów; siła = liczba zgrupowanych pivotów (nie wynik
  // dotknięć; dotknięcia i odbicia są w parach częstości)
  n_levels: "liczba znalezionych poziomów",
  poc: "cena największego wolumenu (POC)",
  support: "cena wsparcia",
  support_strength: "liczba pivotów w poziomie wsparcia (nie wyniki odbić)",
  support_distance_sigma: "odległość do wsparcia w σ",
  resistance: "cena oporu",
  resistance_strength: "liczba pivotów w poziomie oporu (nie wyniki odrzuceń)",
  resistance_distance_sigma: "odległość do oporu w σ",
  // --- Derivatives: funding, OI i zmiana ceny (dane rynku, bez wyników koszyka)
  funding_rate: "stopa fundingu",
  funding_z: "z-score fundingu",
  open_interest: "otwarte pozycje (OI)",
  oi_change_24h: "zmiana logarytmiczna OI w 24 h",
  price_change_24h: "zmiana logarytmiczna ceny w 24 h (przeszłość)",
  // --- ML: kwantyle zwrotu i pochodzenie modelu
  q10_ret_24h: "kwantyl 10% zwrotu (rozkład jak kwantyle kontraktu)",
  q90_ret_24h: "kwantyl 90% zwrotu (rozkład jak kwantyle kontraktu)",
  features_with_value: "liczba cech z wartością",
  features_total: "liczba cech modelu",
  train_until_ms: "koniec danych uczących (czas)",
  seed: "ziarno losowania uczenia",
  // SHAP mediany zwrotu: w przestrzeni zwrotu (rozkład, nie szansa)
  shap_q50_base: "wartość bazowa SHAP mediany zwrotu (zwrot)",
  shap_q50_rest: "suma pozostałych udziałów SHAP mediany (zwrot)",
  // SHAP kierunku bez wartości bazowej: udziały cech w logicie przed kalibracją; szansę
  // przed kalibracją da się z nich policzyć rachunkiem (decyzja D1, pkt 19 (h); N1)
  shap_dir_rest: "suma pozostałych udziałów SHAP kierunku (bez wartości bazowej)",
};

/** Klucze z numerem miejsca (SHAP top 5 modelu ML): udział cechy i wartość cechy. */
const FAKTY_DOZWOLONE_WZORY: readonly { wzor: RegExp; powod: string }[] = [
  { wzor: /^shap_(dir|q50)_[1-5]_contrib$/, powod: "udział cechy w SHAP (pkt 19 (e))" },
  { wzor: /^shap_(dir|q50)_[1-5]_value$/, powod: "wartość cechy w chwili prognozy" },
];

export function faktDozwolony(klucz: string): boolean {
  return (
    Object.hasOwn(FAKTY_DOZWOLONE, klucz) || FAKTY_DOZWOLONE_WZORY.some((w) => w.wzor.test(klucz))
  );
}

/** Liczba dziesiętna („0.53”, „0,53”) albo procent („53%”, „53 %”) w tekście faktu (N2). */
const LICZBA_W_TEKSCIE = /\d[.,]\d|\d\s*%/;

/** Czy fakt agenta trzeba ukryć i dlaczego (lista dozwolonych, recenzja E12-2, B1). Kolejność:
 * (1) pary częstości agenta i (2) szanse w faktach: pokazane tylko na warunkach szansy agenta
 * (`no_edge`); (3) szanse stanu rynku `prob_*` i każdy klucz z `p_up` (`unverified`);
 * (4) liczba z listy dozwolonych: widoczna; (5) każda inna liczba: `unreviewed`. Teksty
 * i wartości logiczne nie są liczbami szansy i zostają widoczne. */
export function faktUkryty(
  klucz: string,
  facts: Record<string, Wartosc>,
  agent: string,
): Ukrycie | null {
  const w = facts[klucz];
  // Object.hasOwn: nazwa agenta z API nie może trafić w klucze prototypu (N3)
  const pary = Object.hasOwn(PARY_CZESTOSCI, agent) ? PARY_CZESTOSCI[agent] : undefined;
  const para = (pary ?? []).find((p) => p.licznik === klucz || p.proba === klucz);
  if (para) {
    const licznik = facts[para.licznik];
    const proba = facts[para.proba];
    const widoczna =
      AGENCI_Z_PRZEWAGA.has(agent) &&
      typeof licznik === "number" &&
      typeof proba === "number" &&
      proba > 0 &&
      szansaDoPokazania(udzialWzrostow(licznik, proba));
    return widoczna ? null : "no_edge";
  }
  // tekst z liczbą dziesiętną albo procentem może nieść szansę zapisaną słowami (N2): ukryty
  // jak nieprzejrzana liczba; dziś teksty faktów to identyfikatory, daty i stałe zdania
  if (typeof w === "string") return LICZBA_W_TEKSCIE.test(w) ? "unreviewed" : null;
  if (typeof w !== "number") return null;
  const szansa = Object.hasOwn(SZANSE_W_FAKTACH, klucz) ? SZANSE_W_FAKTACH[klucz] : undefined;
  if (szansa) {
    const p = szansa === "logit" ? 1 / (1 + Math.exp(-w)) : w;
    return szansaAgentaDoPokazania(agent, p) ? null : "no_edge";
  }
  if (klucz.startsWith("prob_") || klucz.includes("p_up")) return "unverified";
  return faktDozwolony(klucz) ? null : "unreviewed";
}

/** Surowe dane strony aktywa: tylko aktualna ocena (jak karta oceny; starsza = brak) i dowody
 * agentów w kolejności z API, fakty według klucza. */
export function surowe(ocena: Assessment | null, dowody: Evidence[]): Surowe {
  return {
    ocena: ocena
      ? {
          assessment_id: ocena.assessment_id,
          as_of: ocena.as_of,
          horizon: ocena.horizon,
          method: ocena.method,
          source_agent: ocena.source_agent,
          direction: ocena.direction,
          regime: ocena.regime,
          risk_level: ocena.risk.level,
          risk_codes: ocena.risk.reasons.map((r) => r.code),
          p_up: szansa(ocena.p_up, szansaDoPokazania(ocena.p_up)),
          quantiles: ocena.quantiles,
          disagreement: ocena.disagreement,
          missing_agents: ocena.missing_agents,
          evidence_ids: ocena.evidence_ids,
          fusion_version: ocena.fusion_version,
          rules_version: ocena.rules_version,
          templates_version: ocena.templates_version,
        }
      : null,
    dowody: dowody.map((d) => ({
      evidence_id: d.evidence_id,
      agent: d.agent.name,
      agent_version: d.agent.version,
      model_version: d.model_version,
      status: d.status,
      horizon: d.horizon,
      as_of: d.as_of,
      data_cutoff: d.data_cutoff,
      regime_view: d.regime_view,
      p_up: szansa(d.p_up, szansaAgentaDoPokazania(d.agent.name, d.p_up)),
      quantiles: d.quantiles,
      invalidation: d.invalidation,
      facts: Object.keys(d.facts)
        .sort((a, b) => a.localeCompare(b))
        .map((klucz) => {
          const ukryte = faktUkryty(klucz, d.facts, d.agent.name);
          return {
            klucz,
            pole: ukryte ? { wartosc: null, ukryte } : jawne(d.facts[klucz] as Wartosc),
          };
        }),
    })),
  };
}

export const KOLUMNY_CSV = [
  "source",
  "agent_version",
  "id",
  "as_of",
  "data_cutoff",
  "field",
  "value",
  "note",
] as const;

type Wiersz = Record<(typeof KOLUMNY_CSV)[number], Wartosc | null>;

function polaOceny(o: SurowaOcena): [string, Pole][] {
  return [
    ["horizon", jawne(o.horizon)],
    ["method", jawne(o.method)],
    ["source_agent", jawne(o.source_agent)],
    ["direction", jawne(o.direction)],
    ["regime", jawne(o.regime)],
    ["risk_level", jawne(o.risk_level)],
    ["risk_codes", jawne(o.risk_codes.join(";"))],
    ["p_up", o.p_up],
    ...KWANTYLE.map((k): [string, Pole] => [k, jawne(o.quantiles?.[k] ?? null)]),
    ["disagreement_js", jawne(o.disagreement?.js ?? null)],
    ["disagreement_n", jawne(o.disagreement?.n ?? null)],
    ["disagreement_spread", jawne(o.disagreement?.spread ?? null)],
    ["missing_agents", jawne(o.missing_agents.join(";"))],
    ["fusion_version", jawne(o.fusion_version)],
    ["rules_version", jawne(o.rules_version)],
    ["templates_version", jawne(o.templates_version)],
  ];
}

function polaDowodu(d: SurowyDowod): [string, Pole][] {
  return [
    ["status", jawne(d.status)],
    ["horizon", jawne(d.horizon)],
    ["model_version", jawne(d.model_version)],
    ["regime_view", jawne(d.regime_view)],
    ["p_up", d.p_up],
    ...KWANTYLE.map((k): [string, Pole] => [k, jawne(d.quantiles?.[k] ?? null)]),
    ["invalidation", jawne(d.invalidation)],
    ...d.facts.map((f): [string, Pole] => [`fact:${f.klucz}`, f.pole]),
  ];
}

/** Dane w układzie „długim” (jeden wiersz = jedna wartość): wygodny do pandas, R i arkusza
 * bez znajomości schematu API. Pierwszy wiersz niesie zastrzeżenie z API. */
export function wierszeCsv(s: Surowe, zastrzezenie: string): Wiersz[] {
  const pusty = { agent_version: null, id: null, as_of: null, data_cutoff: null, note: null };
  const wiersze: Wiersz[] = [
    { ...pusty, source: "meta", field: "disclaimer", value: zastrzezenie },
  ];
  if (s.ocena) {
    const o = s.ocena;
    for (const [field, pole] of polaOceny(o)) {
      wiersze.push({
        ...pusty,
        source: "assessment",
        id: o.assessment_id,
        as_of: o.as_of,
        field,
        value: pole.wartosc,
        note: pole.ukryte ? `hidden:${pole.ukryte}` : null,
      });
    }
  }
  for (const d of s.dowody) {
    for (const [field, pole] of polaDowodu(d)) {
      wiersze.push({
        source: d.agent,
        agent_version: d.agent_version,
        id: d.evidence_id,
        as_of: d.as_of,
        data_cutoff: d.data_cutoff,
        field,
        value: pole.wartosc,
        note: pole.ukryte ? `hidden:${pole.ukryte}` : null,
      });
    }
  }
  return wiersze;
}

/** Komórka CSV według RFC 4180, z ochroną przed formułami w arkuszu (tekst zaczynający się od
 * `=`, `+`, `-`, `@`, tabulatora albo CR, także po wiodących białych znakach, dostaje
 * apostrof; liczby zostają liczbami; recenzja E12-2, D2). */
export function komorkaCsv(w: Wartosc | null): string {
  if (w === null) return "";
  if (typeof w === "number") return Number.isFinite(w) ? String(w) : "";
  if (typeof w === "boolean") return w ? "true" : "false";
  const tekst = /^\s*[=+\-@\t\r]/.test(w) ? `'${w}` : w;
  return /[",\r\n]|^\s|\s$/.test(tekst) ? `"${tekst.replace(/"/g, '""')}"` : tekst;
}

export function doCsv(s: Surowe, zastrzezenie: string): string {
  const linie = [KOLUMNY_CSV.join(",")];
  for (const w of wierszeCsv(s, zastrzezenie)) {
    linie.push(KOLUMNY_CSV.map((k) => komorkaCsv(w[k])).join(","));
  }
  return `${linie.join("\r\n")}\r\n`;
}

function bezUkrytych<T extends Record<string, unknown>>(
  obiekt: T,
  pola: [string, Pole][],
): T & { hidden: Record<string, Ukrycie> } {
  const hidden: Record<string, Ukrycie> = {};
  for (const [nazwa, pole] of pola) if (pole.ukryte) hidden[nazwa] = pole.ukryte;
  return { ...obiekt, hidden };
}

/** JSON w kształcie pól API (te same nazwy), z ukrytymi liczbami jako `null` i ich listą
 * w `hidden`; liczby bez zaokrągleń. */
export function doJson(s: Surowe, symbol: string, zastrzezenie: string): string {
  const ocena = s.ocena
    ? bezUkrytych({ ...s.ocena, p_up: s.ocena.p_up.wartosc }, [["p_up", s.ocena.p_up]])
    : null;
  const dowody = s.dowody.map((d) =>
    bezUkrytych(
      {
        ...d,
        p_up: d.p_up.wartosc,
        facts: Object.fromEntries(d.facts.map((f) => [f.klucz, f.pole.wartosc])),
      },
      [["p_up", d.p_up], ...d.facts.map((f): [string, Pole] => [`facts.${f.klucz}`, f.pole])],
    ),
  );
  return JSON.stringify({ disclaimer: zastrzezenie, symbol, assessment: ocena, evidence: dowody });
}

/** Adres `data:` do pobrania pliku zwykłym odnośnikiem (`<a download>`): bez JavaScriptu
 * w przeglądarce i bez nowego punktu API. Base64 (UTF-8), bo kodowanie procentowe potraja
 * cudzysłowy i przecinki JSON i CSV, a adres jest w HTML i w danych RSC strony. */
export function adresDanych(typ: "text/csv" | "application/json", tresc: string): string {
  return `data:${typ};charset=utf-8;base64,${Buffer.from(tresc, "utf8").toString("base64")}`;
}

/** Nazwa pliku: symbol (tylko litery i cyfry) i chwila oceny (cyfry z ISO, do minut). */
export function nazwaPliku(symbol: string, asOf: string | null, rozszerzenie: string): string {
  const s = symbol.replace(/[^A-Za-z0-9]/g, "") || "aktywo";
  const chwila = (asOf ?? "").replace(/[^0-9]/g, "").slice(0, 12);
  return `goatcash-${s}${chwila ? `-${chwila}` : ""}.${rozszerzenie}`;
}
