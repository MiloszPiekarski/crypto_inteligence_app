import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { opisaneFakty } from "@/lib/fakty";
import {
  adresDanych,
  doCsv,
  doJson,
  faktDozwolony,
  faktUkryty,
  KOLUMNY_CSV,
  komorkaCsv,
  nazwaPliku,
  PARY_CZESTOSCI,
  surowe,
  wierszeCsv,
} from "@/lib/quant";
import { AGENCI_Z_PRZEWAGA } from "@/lib/sygnaly";
import { trybZCiasteczka } from "@/lib/tryb";
import pl from "@/messages/pl.json";
import { DOWODY, DOWODY_WSZYSTKICH, dowod, OCENA } from "@/test/dane";

const ZASTRZEZENIE = pl.porada.tekst;

/** Prosty parser CSV (RFC 4180) napisany od zera w teście: niezależne sprawdzenie zapisu. */
function parsujCsv(tekst: string): string[][] {
  const wiersze: string[][] = [];
  let wiersz: string[] = [];
  let pole = "";
  let wCudzyslowie = false;
  for (let i = 0; i < tekst.length; i++) {
    const z = tekst[i];
    if (wCudzyslowie) {
      if (z === '"' && tekst[i + 1] === '"') {
        pole += '"';
        i++;
      } else if (z === '"') wCudzyslowie = false;
      else pole += z;
    } else if (z === '"') wCudzyslowie = true;
    else if (z === ",") {
      wiersz.push(pole);
      pole = "";
    } else if (z === "\r" && tekst[i + 1] === "\n") {
      wiersz.push(pole);
      wiersze.push(wiersz);
      wiersz = [];
      pole = "";
      i++;
    } else pole += z;
  }
  return wiersze;
}

describe("tryb panelu (ciasteczko `tryb`)", () => {
  it("tylko dokładnie `zaawansowany` włącza tryb zaawansowany; reszta = zwykły", () => {
    expect(trybZCiasteczka("zaawansowany")).toBe("zaawansowany");
    for (const w of [undefined, "", "zwykly", "Zaawansowany", "zaawansowany ", "1", "tak"]) {
      expect(trybZCiasteczka(w)).toBe("zwykly");
    }
  });
});

describe("surowe liczby: reguły prezentacji wyników (ADR-0011 pkt 2, W1)", () => {
  const s = surowe(OCENA, DOWODY);

  it("szansa oceny 51,9% (poniżej 60% w każdą stronę) ukryta z powodem, nie zgubiona", () => {
    expect(OCENA.p_up).toBeCloseTo(0.5186, 4);
    expect(s.ocena?.p_up).toEqual({ wartosc: null, ukryte: "no_edge" });
  });

  it("szansa oceny ≥ 60% w którąś stronę pokazana bez zaokrągleń", () => {
    expect(surowe({ ...OCENA, p_up: 0.62 }, []).ocena?.p_up).toEqual({
      wartosc: 0.62,
      ukryte: null,
    });
    expect(surowe({ ...OCENA, p_up: 0.4 }, []).ocena?.p_up).toEqual({
      wartosc: 0.4,
      ukryte: null,
    });
    expect(surowe({ ...OCENA, p_up: null }, []).ocena?.p_up).toEqual({
      wartosc: null,
      ukryte: null,
    });
  });

  it("szansa agenta ukryta także przy 71,2% i 60%: żaden agent nie ma potwierdzonej przewagi", () => {
    expect(AGENCI_Z_PRZEWAGA.size).toBe(0);
    const hist = s.dowody.find((d) => d.agent === "historical");
    const ml = s.dowody.find((d) => d.agent === "ml_forecaster");
    expect(hist?.p_up).toEqual({ wartosc: null, ukryte: "no_edge" });
    expect(ml?.p_up).toEqual({ wartosc: null, ukryte: "no_edge" });
    // agent bez szansy w API (risk): brak, nie ukrycie
    expect(s.dowody.find((d) => d.agent === "risk")?.p_up).toEqual({
      wartosc: null,
      ukryte: null,
    });
  });

  it("fakty: szanse stanu rynku, szansa w stanie, licznik wzrostów i logit ukryte", () => {
    const fakt = (agent: string, klucz: string) =>
      s.dowody.find((d) => d.agent === agent)?.facts.find((f) => f.klucz === klucz)?.pole;
    expect(fakt("regime", "prob_high_volatility")).toEqual({ wartosc: null, ukryte: "unverified" });
    expect(fakt("regime", "p_up_state_range")).toEqual({ wartosc: null, ukryte: "unverified" });
    expect(fakt("historical", "n_up")).toEqual({ wartosc: null, ukryte: "no_edge" });
    expect(fakt("baseline_freq", "n_up")).toEqual({ wartosc: null, ukryte: "no_edge" });
    // logit 0,1358 = szansa 53,4% agenta Trend: ta sama informacja co ukryte p_up
    expect(fakt("trend", "logit")).toEqual({ wartosc: null, ukryte: "no_edge" });
    // próba pary częstości (n_up / k) ukryta razem z licznikiem (recenzja E12-2, B1)
    expect(fakt("historical", "k")).toEqual({ wartosc: null, ukryte: "no_edge" });
    expect(fakt("baseline_freq", "n_windows")).toEqual({ wartosc: null, ukryte: "no_edge" });
    // reszta bez zmian, bez zaokrągleń i w kolejności kluczy
    expect(fakt("historical", "library_size")).toEqual({ wartosc: 28533, ukryte: null });
    expect(fakt("risk", "var_95")).toEqual({ wartosc: 0.10130590382641062, ukryte: null });
    expect(fakt("regime", "regime")).toEqual({ wartosc: "high_volatility", ukryte: null });
    const klucze = s.dowody.find((d) => d.agent === "risk")?.facts.map((f) => f.klucz) ?? [];
    expect(klucze).toEqual([...klucze].sort((a, b) => a.localeCompare(b)));
  });

  it("nic, co tryb zwykły ukrywa (opisaneFakty), nie jest widoczne w trybie zaawansowanym", () => {
    const ukryteZwykly = new Set([
      pl.etykiety.bezSprawdzonejTrafnosci,
      pl.etykiety.bezPotwierdzonejPrzewagi,
      pl.etykiety.bezPrzegladu,
    ]);
    let sprawdzone = 0;
    for (const d of DOWODY) {
      const { glowne, techniczne } = opisaneFakty(d.facts, undefined, d.agent.name, "pl");
      for (const f of [...glowne, ...techniczne]) {
        if (!ukryteZwykly.has(f.wartosc)) continue;
        sprawdzone++;
        expect(faktUkryty(f.klucz, d.facts, d.agent.name), `${d.agent.name}.${f.klucz}`).not.toBe(
          null,
        );
      }
    }
    expect(sprawdzone).toBeGreaterThanOrEqual(10);
  });

  it("licznik wzrostów widoczny dopiero u agenta z przewagą i przy częstości ≥ 60%", () => {
    // (36 + 1) / (50 + 2) = 71,2%: liczba zostałaby pokazana tylko agentowi z przewagą
    expect(faktUkryty("n_up", { n_up: 36, k: 50 }, "historical")).toBe("no_edge");
    // zbiór z kodu jest tylko do odczytu; test dodaje agenta na chwilę i zawsze go zdejmuje
    const zbior = AGENCI_Z_PRZEWAGA as Set<string>;
    zbior.add("historical");
    try {
      expect(faktUkryty("n_up", { n_up: 36, k: 50 }, "historical")).toBe(null);
      // (27 + 1) / 52 = 53,8%: blisko 50% bez licznika
      expect(faktUkryty("n_up", { n_up: 27, k: 50 }, "historical")).toBe("no_edge");
      expect(faktUkryty("n_up", { n_up: 36 }, "historical")).toBe("no_edge");
      expect(faktUkryty("logit", { logit: 0.1358 }, "historical")).toBe("no_edge");
      // logit 1 = szansa 73,1%
      expect(faktUkryty("logit", { logit: 1 }, "historical")).toBe(null);
    } finally {
      zbior.delete("historical");
    }
  });

  it("bez aktualnej oceny i bez dowodów: pusto (panel pokazuje stan braku danych)", () => {
    expect(surowe(null, [])).toEqual({ ocena: null, dowody: [] });
  });
});

describe("pliki CSV i JSON", () => {
  const s = surowe(OCENA, DOWODY);

  it("CSV: nagłówek, zastrzeżenie w pierwszym wierszu, jedna wartość na wiersz", () => {
    const tabela = parsujCsv(doCsv(s, ZASTRZEZENIE));
    expect(tabela[0]).toEqual([...KOLUMNY_CSV]);
    expect(tabela[1]).toEqual(["meta", "", "", "", "", "disclaimer", ZASTRZEZENIE, ""]);
    expect(ZASTRZEZENIE).toContain("To nie jest porada inwestycyjna");
    expect(tabela.every((w) => w.length === KOLUMNY_CSV.length)).toBe(true);
    // liczba wierszy = pola oceny (8 + 5 kwantyli + 3 rozbieżności + braki + 3 wersje)
    // + pola każdego dowodu (11 stałych + fakty)
    const polaDowodow = DOWODY.reduce((n, d) => n + 11 + Object.keys(d.facts).length, 0);
    expect(tabela.length).toBe(2 + 20 + polaDowodow);
  });

  it("CSV: liczby bez zaokrągleń, ukryte jako pusta wartość z powodem", () => {
    const tabela = parsujCsv(doCsv(s, ZASTRZEZENIE));
    const wiersz = (zrodlo: string, pole: string) =>
      tabela.find((w) => w[0] === zrodlo && w[5] === pole);
    expect(wiersz("assessment", "q05")?.[6]).toBe("-0.10263543088947619");
    expect(wiersz("assessment", "p_up")?.slice(6)).toEqual(["", "hidden:no_edge"]);
    expect(wiersz("regime", "fact:prob_crisis")?.slice(6)).toEqual(["", "hidden:unverified"]);
    expect(wiersz("historical", "fact:k")?.slice(6)).toEqual(["", "hidden:no_edge"]);
    expect(wiersz("historical", "fact:library_size")?.[6]).toBe("28533");
    expect(wiersz("historical", "fact:analog_01")?.[6]).toBe("2025-02-25T11:00:00Z LINK");
    expect(wiersz("historical", "as_of")).toBeUndefined();
    const hist = dowod("historical");
    expect(wiersz("historical", "q95")?.slice(1, 5)).toEqual([
      hist.agent.version,
      hist.evidence_id,
      hist.as_of,
      hist.data_cutoff,
    ]);
    // żadna ukryta szansa nie przecieka do pliku jako liczba
    for (const w of tabela.filter((x) => x[7]?.startsWith("hidden:"))) expect(w[6]).toBe("");
  });

  it("CSV: cudzysłowy, przecinki i nowe wiersze według RFC 4180; tekst-formuła z apostrofem", () => {
    expect(komorkaCsv('a,"b"\nc')).toBe('"a,""b""\nc"');
    expect(komorkaCsv("=HYPERLINK(1)")).toBe("'=HYPERLINK(1)");
    expect(komorkaCsv("@SUM(A1)")).toBe("'@SUM(A1)");
    expect(komorkaCsv("-1+1")).toBe("'-1+1");
    expect(komorkaCsv(-0.5)).toBe("-0.5");
    expect(komorkaCsv(Number.NaN)).toBe("");
    expect(komorkaCsv(null)).toBe("");
    expect(komorkaCsv(true)).toBe("true");
    expect(komorkaCsv(" x")).toBe('" x"');
    // formuła po wiodących białych znakach (importery przycinające spacje; recenzja E12-2, D2)
    expect(komorkaCsv(" =1+1")).toBe("' =1+1");
    expect(komorkaCsv("\t=1+1")).toBe("'\t=1+1");
    expect(komorkaCsv("\n@SUM(A1)")).toBe(`"'\n@SUM(A1)"`);
    expect(komorkaCsv("  -2")).toBe("'  -2");
    expect(komorkaCsv("a = b")).toBe("a = b");
    // zapis i odczyt dają ten sam tekst (parser z testu)
    const tekst = 'linia 1\r\nlinia "2", koniec';
    const csv = doCsv(
      { ocena: null, dowody: surowe(null, [{ ...dowod("risk"), invalidation: tekst }]).dowody },
      ZASTRZEZENIE,
    );
    expect(parsujCsv(csv).find((w) => w[5] === "invalidation")?.[6]).toBe(tekst);
  });

  it("JSON: pola jak w API, ukryte jako null z listą `hidden`, zastrzeżenie na górze", () => {
    const j = JSON.parse(doJson(s, "BTC", ZASTRZEZENIE));
    expect(j.disclaimer).toBe(ZASTRZEZENIE);
    expect(j.symbol).toBe("BTC");
    expect(j.assessment.p_up).toBeNull();
    expect(j.assessment.hidden).toEqual({ p_up: "no_edge" });
    expect(j.assessment.quantiles).toEqual(OCENA.quantiles);
    const regime = j.evidence.find((d: { agent: string }) => d.agent === "regime");
    expect(regime.facts.prob_crisis).toBeNull();
    expect(regime.hidden["facts.prob_crisis"]).toBe("unverified");
    expect(regime.facts.steps_observed).toBe(120);
    expect(j.evidence).toHaveLength(DOWODY.length);
    // żadna liczba szansy wzrostu agenta w pliku (dziś bez potwierdzonej przewagi)
    for (const d of j.evidence) expect(d.p_up).toBeNull();
    expect(JSON.parse(doJson(surowe(null, []), "BTC", ZASTRZEZENIE)).assessment).toBeNull();
  });

  it("wiersze CSV bez oceny: tylko zastrzeżenie i dowody", () => {
    const w = wierszeCsv(surowe(null, [dowod("risk")]), ZASTRZEZENIE);
    expect(w[0]?.source).toBe("meta");
    expect(w.some((x) => x.source === "assessment")).toBe(false);
  });

  it("adres data: odwracalny (base64 UTF-8) i nazwa pliku z symbolu i chwili oceny", () => {
    const tresc = "a,b\r\nż,1%#&\r\n";
    const adres = adresDanych("text/csv", tresc);
    expect(adres.startsWith("data:text/csv;charset=utf-8;base64,")).toBe(true);
    const zapis = adres.slice(adres.indexOf(",") + 1);
    expect(zapis).toMatch(/^[A-Za-z0-9+/]+=*$/);
    expect(new TextDecoder().decode(Uint8Array.from(atob(zapis), (z) => z.charCodeAt(0)))).toBe(
      tresc,
    );
    expect(nazwaPliku("BTC", "2026-12-05T11:00:00Z", "csv")).toBe("goatcash-BTC-202612051100.csv");
    expect(nazwaPliku("../x y", null, "json")).toBe("goatcash-xy.json");
    expect(nazwaPliku("", null, "json")).toBe("goatcash-aktywo.json");
  });
});

/** Nazwy agentów z rejestru (agents.yaml), czytane z pliku bez parsera YAML: wiersze
 * `  - name: <nazwa>` listy `agents`. */
function agenciRejestru(): string[] {
  const plik = path.resolve(
    __dirname,
    "../../../services/platform/src/goatcash/agents/config/agents.yaml",
  );
  return [...readFileSync(plik, "utf8").matchAll(/^ {2}- name: ([a-z0-9_]+)\s*$/gm)].map(
    (m) => m[1] as string,
  );
}

/** Klucze jawnie ukrywane przez reguły (pary częstości agenta, szanse w faktach, szanse
 * stanu rynku): to, czego nie ma na liście dozwolonych, a jednak ma decyzję w kodzie. */
function jawnieUkryty(agent: string, klucz: string): boolean {
  const para = (PARY_CZESTOSCI[agent] ?? []).some((p) => p.licznik === klucz || p.proba === klucz);
  return (
    para ||
    ["p_same_direction", "logit", "shap_dir_base"].includes(klucz) ||
    klucz.startsWith("prob_") ||
    klucz.includes("p_up")
  );
}

/** Liczby z recenzji E12-2 (B1), z których szansa kierunku wynika wprost. */
const KLUCZE_B1: readonly [string, string][] = [
  ["baseline_persistence", "p_same_direction"],
  ["baseline_persistence", "n_same_direction"],
  ["baseline_persistence", "n_windows"],
  ["derivatives", "bucket_up"],
  ["derivatives", "bucket_n"],
  ["levels", "support_bounces"],
  ["levels", "support_touches"],
  ["levels", "resistance_rejections"],
  ["levels", "resistance_touches"],
  ["historical", "n_up"],
  ["historical", "k"],
  ["baseline_freq", "n_up"],
  ["baseline_freq", "n_windows"],
  ["trend", "logit"],
  ["ml_forecaster", "shap_dir_base"],
  ["ml_forecaster_4h", "shap_dir_base"],
  ["ml_forecaster_7d", "shap_dir_base"],
];

describe("lista dozwolonych kluczy faktów (recenzja E12-2, B1 i W2)", () => {
  const s = surowe(null, DOWODY_WSZYSTKICH);
  const wartosc = (agent: string, klucz: string) => {
    const d = DOWODY_WSZYSTKICH.find((x) => x.agent.name === agent);
    return d?.facts[klucz];
  };

  it("dane testowe mają dowód każdego agenta z rejestru, z wszystkimi kluczami kodu", () => {
    const rejestr = agenciRejestru();
    expect(rejestr).toHaveLength(14);
    expect(new Set(DOWODY_WSZYSTKICH.map((d) => d.agent.name))).toEqual(new Set(rejestr));
    for (const [agent, klucz] of KLUCZE_B1) {
      expect(typeof wartosc(agent, klucz), `${agent}.${klucz}`).toBe("number");
    }
  });

  it("każdy klucz liczbowy ma decyzję: lista dozwolonych albo jawne ukrycie", () => {
    const bezDecyzji: string[] = [];
    for (const d of [...DOWODY_WSZYSTKICH, ...DOWODY]) {
      for (const [klucz, w] of Object.entries(d.facts)) {
        if (typeof w !== "number") continue;
        if (!faktDozwolony(klucz) && !jawnieUkryty(d.agent.name, klucz)) {
          bezDecyzji.push(`${d.agent.name}.${klucz}`);
        }
      }
    }
    expect(bezDecyzji).toEqual([]);
  });

  it("klucze z B1 bez liczby w danych, w CSV i w JSON (z powodem ukrycia)", () => {
    const tabela = parsujCsv(doCsv(s, ZASTRZEZENIE));
    const json = JSON.parse(doJson(s, "BTC", ZASTRZEZENIE));
    for (const [agent, klucz] of KLUCZE_B1) {
      const opis = `${agent}.${klucz}`;
      const d = s.dowody.find((x) => x.agent === agent);
      expect(d?.facts.find((f) => f.klucz === klucz)?.pole, opis).toEqual({
        wartosc: null,
        ukryte: "no_edge",
      });
      const wiersz = tabela.find((w) => w[0] === agent && w[5] === `fact:${klucz}`);
      expect(wiersz?.slice(6), opis).toEqual(["", "hidden:no_edge"]);
      const j = json.evidence.find((x: { agent: string }) => x.agent === agent);
      expect(j.facts[klucz], opis).toBeNull();
      expect(j.hidden[`facts.${klucz}`], opis).toBe("no_edge");
    }
    // i żadna z tych liczb nie trafia do pliku pod inną nazwą (wartość w całym tekście)
    const csv = doCsv(s, ZASTRZEZENIE);
    for (const [agent, klucz] of [
      ["baseline_persistence", "p_same_direction"],
      ["derivatives", "bucket_up"],
      ["levels", "support_bounces"],
      ["levels", "resistance_rejections"],
    ] as const) {
      const w = String(wartosc(agent, klucz));
      expect(csv.split(/[,\r\n]/).includes(w), `${agent}.${klucz}=${w}`).toBe(false);
    }
  });

  it("nowy klucz liczbowy spoza listy: ukryty z powodem `unreviewed`, tekst zostaje", () => {
    const nowy = { ...dowod("risk"), facts: { ...dowod("risk").facts, hit_rate: 0.52, nota: "x" } };
    const d = surowe(null, [nowy]).dowody[0];
    expect(d?.facts.find((f) => f.klucz === "hit_rate")?.pole).toEqual({
      wartosc: null,
      ukryte: "unreviewed",
    });
    expect(d?.facts.find((f) => f.klucz === "nota")?.pole).toEqual({ wartosc: "x", ukryte: null });
    const s1 = surowe(null, [nowy]);
    const w = parsujCsv(doCsv(s1, ZASTRZEZENIE)).find((x) => x[5] === "fact:hit_rate");
    expect(w?.slice(6)).toEqual(["", "hidden:unreviewed"]);
    const j = JSON.parse(doJson(s1, "BTC", ZASTRZEZENIE)).evidence[0];
    expect(j.facts.hit_rate).toBeNull();
    expect(j.hidden["facts.hit_rate"]).toBe("unreviewed");
    // dozwolony klucz u agenta, u którego jest w parze częstości: para ma pierwszeństwo
    expect(faktUkryty("n_windows", { n_windows: 1176 }, "baseline_vol")).toBe(null);
    expect(
      faktUkryty("n_windows", { n_windows: 1152, n_same_direction: 598 }, "baseline_persistence"),
    ).toBe("no_edge");
  });

  it("pary częstości i szanse w faktach widoczne tylko u agenta z przewagą i przy ≥ 60%", () => {
    const zbior = AGENCI_Z_PRZEWAGA as Set<string>;
    const f = (agent: string) =>
      (DOWODY_WSZYSTKICH.find((x) => x.agent.name === agent)?.facts ?? {}) as Record<
        string,
        number | string | boolean
      >;
    for (const a of ["derivatives", "levels", "baseline_persistence"]) zbior.add(a);
    try {
      // derivatives: (95 + 1) / (865 + 2) = 11,1%, czyli ≥ 60% w dół: obie liczby widoczne
      expect(faktUkryty("bucket_up", f("derivatives"), "derivatives")).toBe(null);
      expect(faktUkryty("bucket_n", f("derivatives"), "derivatives")).toBe(null);
      // levels: odbicia (258 + 1) / 322 = 80,4% → widoczne; odrzucenia (130 + 1) / 455 = 28,8%
      // → 71,2% w drugą stronę, też widoczne
      expect(faktUkryty("support_bounces", f("levels"), "levels")).toBe(null);
      expect(faktUkryty("resistance_touches", f("levels"), "levels")).toBe(null);
      // baseline_persistence: (598 + 1) / 1154 = 51,9% → ukryte mimo przewagi agenta
      expect(
        faktUkryty("n_same_direction", f("baseline_persistence"), "baseline_persistence"),
      ).toBe("no_edge");
      expect(
        faktUkryty("p_same_direction", f("baseline_persistence"), "baseline_persistence"),
      ).toBe("no_edge");
      expect(
        faktUkryty("p_same_direction", { p_same_direction: 0.7 }, "baseline_persistence"),
      ).toBe(null);
      // brak próby albo próba 0: ukryte
      expect(faktUkryty("bucket_up", { bucket_up: 5 }, "derivatives")).toBe("no_edge");
      expect(faktUkryty("bucket_up", { bucket_up: 0, bucket_n: 0 }, "derivatives")).toBe("no_edge");
    } finally {
      for (const a of ["derivatives", "levels", "baseline_persistence"]) zbior.delete(a);
    }
    // bez przewagi agenta: ukryte także przy 11%
    expect(faktUkryty("bucket_up", f("derivatives"), "derivatives")).toBe("no_edge");
  });
});

describe("ponowna recenzja E12-2 (N2, N3)", () => {
  it("N2: tekst faktu z liczbą dziesiętną albo procentem jest ukryty, zwykłe teksty widoczne", () => {
    expect(faktUkryty("opis", { opis: "szansa 0.53" }, "trend")).toBe("unreviewed");
    expect(faktUkryty("opis", { opis: "szansa 0,53" }, "trend")).toBe("unreviewed");
    expect(faktUkryty("opis", { opis: "53% wzrostów" }, "trend")).toBe("unreviewed");
    expect(faktUkryty("opis", { opis: "53 %" }, "trend")).toBe("unreviewed");
    expect(faktUkryty("model", { model: "garch" }, "risk")).toBe(null);
    expect(faktUkryty("a", { a: "2024-01-12T00:00:00Z BTC" }, "historical")).toBe(null);
    // żaden tekst faktu w danych wszystkich agentów nie jest dziś ukryty tą regułą
    for (const d of DOWODY_WSZYSTKICH) {
      const f = d.facts as Record<string, number | string | boolean>;
      for (const [k, v] of Object.entries(f)) {
        if (typeof v === "string")
          expect(faktUkryty(k, f, d.agent.name), `${d.agent.name}.${k}`).toBe(null);
      }
    }
  });

  it("N3: nazwa agenta z kluczy prototypu nie wywraca reguł", () => {
    for (const agent of ["constructor", "__proto__", "toString", "hasOwnProperty"]) {
      expect(() => faktUkryty("n_up", { n_up: 5, k: 10 }, agent)).not.toThrow();
      expect(faktUkryty("toString", { toString: 0.5 }, agent)).toBe("unreviewed");
    }
  });
});
