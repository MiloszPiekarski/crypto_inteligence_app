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
 * przewagi; `unverified` = liczba bez sprawdzonej trafności (szanse stanu rynku). */
export type Ukrycie = "no_edge" | "unverified";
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

/** Czy fakt agenta trzeba ukryć i dlaczego. Reguły co najmniej tak ostre jak w trybie zwykłym
 * (`opisaneFakty` w lib/fakty.ts, test w lib/quant.test.ts): szanse stanu rynku (`prob_*`)
 * i szanse wzrostu w stanie (`p_up_state_*`; tu każdy klucz z `p_up`) bez sprawdzonej
 * trafności; licznik wzrostów `n_up` tylko dla agenta z potwierdzoną przewagą i tylko przy
 * częstości ≥ 60% w którąś stronę (recenzja S26, W3; audyt 14.12.2026, W3). */
export function faktUkryty(
  klucz: string,
  facts: Record<string, Wartosc>,
  agent: string,
): Ukrycie | null {
  if (klucz === "n_up") {
    const w = facts.n_up;
    const proba = facts.k ?? facts.n_windows;
    const widoczny =
      AGENCI_Z_PRZEWAGA.has(agent) &&
      typeof w === "number" &&
      typeof proba === "number" &&
      proba > 0 &&
      szansaDoPokazania(udzialWzrostow(w, proba));
    return widoczny ? null : "no_edge";
  }
  const w = facts[klucz];
  if (typeof w !== "number") return null;
  if (klucz.startsWith("prob_") || klucz.includes("p_up")) return "unverified";
  // logit agenta Trend to ta sama szansa wzrostu co `p_up` (p = 1 / (1 + e^−logit)), więc
  // pokazujemy go na tych samych warunkach co szansę agenta (ostrzej niż tryb zwykły, pkt 19)
  if (klucz === "logit" || klucz.endsWith("_logit")) {
    return szansaAgentaDoPokazania(agent, 1 / (1 + Math.exp(-w))) ? null : "no_edge";
  }
  return null;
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
 * `=`, `+`, `-`, `@`, tabulatora albo CR dostaje apostrof; liczby zostają liczbami). */
export function komorkaCsv(w: Wartosc | null): string {
  if (w === null) return "";
  if (typeof w === "number") return Number.isFinite(w) ? String(w) : "";
  if (typeof w === "boolean") return w ? "true" : "false";
  const tekst = /^[=+\-@\t\r]/.test(w) ? `'${w}` : w;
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
