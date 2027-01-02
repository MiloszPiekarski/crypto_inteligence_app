import { describe, expect, it } from "vitest";
import { opisaneFakty } from "@/lib/fakty";
import {
  adresDanych,
  doCsv,
  doJson,
  faktUkryty,
  KOLUMNY_CSV,
  komorkaCsv,
  nazwaPliku,
  surowe,
  wierszeCsv,
} from "@/lib/quant";
import { AGENCI_Z_PRZEWAGA } from "@/lib/sygnaly";
import { trybZCiasteczka } from "@/lib/tryb";
import pl from "@/messages/pl.json";
import { DOWODY, dowod, OCENA } from "@/test/dane";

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
    // reszta bez zmian, bez zaokrągleń i w kolejności kluczy
    expect(fakt("historical", "k")).toEqual({ wartosc: 50, ukryte: null });
    expect(fakt("risk", "var_95")).toEqual({ wartosc: 0.10130590382641062, ukryte: null });
    expect(fakt("regime", "regime")).toEqual({ wartosc: "high_volatility", ukryte: null });
    const klucze = s.dowody.find((d) => d.agent === "risk")?.facts.map((f) => f.klucz) ?? [];
    expect(klucze).toEqual([...klucze].sort((a, b) => a.localeCompare(b)));
  });

  it("nic, co tryb zwykły ukrywa (opisaneFakty), nie jest widoczne w trybie zaawansowanym", () => {
    const ukryteZwykly = new Set([
      pl.etykiety.bezSprawdzonejTrafnosci,
      pl.etykiety.bezPotwierdzonejPrzewagi,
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
    expect(wiersz("historical", "fact:k")?.[6]).toBe("50");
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
