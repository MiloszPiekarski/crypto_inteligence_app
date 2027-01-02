import { describe, expect, it } from "vitest";
import en from "@/messages/en.json";
import pl from "@/messages/pl.json";
import { jezykZCiasteczka } from "./jezyk";
import { TEKST_PORADY } from "./porada";

function klucze(o: object, p = ""): string[] {
  return Object.entries(o).flatMap(([k, v]) =>
    v && typeof v === "object" ? klucze(v, `${p}${k}.`) : [`${p}${k}`],
  );
}

describe("język interfejsu (E12-5)", () => {
  it.each([
    ["en", "en"],
    ["pl", "pl"],
    [undefined, "pl"],
    ["", "pl"],
    ["EN", "pl"],
    ["de", "pl"],
    ["en; Path=/", "pl"],
  ])("ciasteczko %j → %s", (w, oczekiwany) => expect(jezykZCiasteczka(w)).toBe(oczekiwany));

  it("słowniki PL i EN mają te same klucze i niepuste teksty", () => {
    expect(klucze(en).sort()).toEqual(klucze(pl).sort());
    for (const k of klucze(en)) {
      const w = k.split(".").reduce<unknown>((o, c) => (o as Record<string, unknown>)[c], en);
      expect(String(w).trim(), k).not.toBe("");
    }
  });

  it("porada po polsku = TEKST_PORADY (F-37; testy i API używają tego tekstu)", () => {
    expect(pl.porada.tekst).toBe(TEKST_PORADY);
  });
});

describe("napisy ramy dla klienta (lib/napisy.ts)", () => {
  it("wstaw: podstawia {nazwa}, zostawia nieznane, nie tworzy HTML", async () => {
    const { wstaw } = await import("./napisy");
    expect(wstaw("Aktywo: {nazwa}", { nazwa: "BTC" })).toBe("Aktywo: BTC");
    expect(wstaw("Dane do {czas}", {})).toBe("Dane do {czas}");
    expect(wstaw("{a}{a}", { a: "<b>" })).toBe("<b><b>");
  });

  it("słowniki bez składni ICU (plural, select, #), bo napisy tylko podstawiają {nazwa}", () => {
    for (const slownik of [pl, en]) {
      for (const k of klucze(slownik)) {
        const v = k
          .split(".")
          .reduce<unknown>((o, c) => (o as Record<string, unknown>)[c], slownik);
        expect(String(v), k).not.toMatch(/,\s*(plural|select|selectordinal)\b|#/);
      }
    }
  });

  it("w każdym tekście EN te same miejsca {nazwa} co w PL", () => {
    const miejsca = (t: unknown) => (String(t).match(/\{\w+\}/g) ?? []).sort();
    for (const k of klucze(pl)) {
      const w = (o: object) =>
        k.split(".").reduce<unknown>((x, c) => (x as Record<string, unknown>)[c], o);
      expect(miejsca(w(en)), k).toEqual(miejsca(w(pl)));
    }
  });
});

describe("polski słownik = dawne teksty start i rynek (E12, EN część 2: PL bez zmian)", () => {
  it("etykiety nazw technicznych jak w lib/etykiety.ts i lib/ocena.ts", async () => {
    const e = await import("./etykiety");
    const n = await import("./napisy");
    const { BRAK_AKTUALNEJ_OCENY } = await import("./ocena");
    for (const kod of [...Object.keys(pl.etykiety.rezim), "nowy_stan", null, undefined]) {
      expect(n.rezimN(pl.etykiety, kod)).toBe(e.rezim(kod));
    }
    for (const r of e.POZIOMY_RYZYKA) expect(n.ryzykoN(pl.etykiety, r)).toBe(r);
    for (const d of ["ok", "degraded", "stale", "down", null] as const) {
      expect(n.jakoscDanychN(pl.etykiety, d)).toBe(e.jakoscDanych(d));
    }
    for (const k of ["up", "down", "no_edge", null] as const) {
      expect(n.werdyktN(pl.etykiety, k)).toBe(e.werdykt(k));
    }
    expect(pl.etykiety.opisWerdyktu).toBe(e.OPIS_WERDYKTU);
    expect(pl.etykiety.brakAktualnejOceny).toBe(BRAK_AKTUALNEJ_OCENY);
  });

  it("zakładki „Rynki teraz” jak RYNKI, czynność i opis typu testowego jak lib/sygnaly.ts", async () => {
    const { RYNKI } = await import("./przeglad");
    const { czynnosc, OPIS_TESTOWEGO } = await import("./sygnaly");
    for (const r of RYNKI) {
      expect(pl.start.rynki.lista[r.id]).toEqual({ nazwa: r.nazwa, opis: r.opis, pusto: r.pusto });
    }
    expect(Object.keys(pl.start.rynki.lista).sort()).toEqual(RYNKI.map((r) => r.id).sort());
    expect(pl.start.sygnaly.kup).toBe(czynnosc("long"));
    expect(pl.start.sygnaly.sprzedaj).toBe(czynnosc("short"));
    expect(pl.start.sygnaly.opisTestowego).toBe(OPIS_TESTOWEGO);
  });

  it("nazwy sal sceny jak w lib/kino/pokoje.ts, w tej samej kolejności i liczbie", async () => {
    const { pokoje } = await import("./kino/pokoje");
    expect(pl.rama.sale).toEqual(pokoje.map((p) => p[1]));
    expect(en.rama.sale).toHaveLength(pokoje.length);
  });

  it("teksty EN bez polskich znaków (poza nazwą języka w przełączniku)", () => {
    for (const k of klucze(en)) {
      if (k.startsWith("jezyk.")) continue;
      const v = k.split(".").reduce<unknown>((o, c) => (o as Record<string, unknown>)[c], en);
      expect(String(v), k).not.toMatch(/[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/);
    }
  });
});

describe("polski słownik = dawne teksty strony aktywa i biura (E12, EN część 3: PL bez zmian)", () => {
  it("agenci, metody oceny i zastrzeżenia jak w lib/etykiety.ts i lib/sygnaly.ts", async () => {
    const e = await import("./etykiety");
    const n = await import("./napisy");
    const sy = await import("./sygnaly");
    expect(Object.keys(pl.etykiety.agenci).sort()).toEqual(Object.keys(e.AGENCI).sort());
    for (const [kod, o] of Object.entries(e.AGENCI)) {
      expect(n.opisAgentaN(pl.etykiety, kod), kod).toEqual({
        etykieta: o.etykieta,
        krotko: o.krotko,
        ...(o.poLudzku ? { poLudzku: o.poLudzku } : {}),
      });
      expect(n.agentN(pl.etykiety, kod)).toBe(e.agent(kod));
    }
    expect(n.agentN(pl.etykiety, "nowy_agent")).toBe(e.agent("nowy_agent"));
    expect(pl.etykiety.metoda).toEqual(e.METODA_OCENY);
    expect(pl.etykiety.bezPrzewagi).toBe(sy.BEZ_PRZEWAGI);
    expect(pl.etykiety.bezPotwierdzonejPrzewagi).toBe(sy.BEZ_POTWIERDZONEJ_PRZEWAGI);
    expect(pl.etykiety.bezSprawdzonejTrafnosci).toBe(sy.BEZ_SPRAWDZONEJ_TRAFNOSCI);
    // werdykt i jego opis są już w etykietach z EN części 2
    for (const k of ["up", "down", "no_edge"] as const) {
      expect(pl.etykiety.werdykt[k]).toBe(e.WERDYKT[k].tekst);
    }
  });

  it("podgląd Laboratorium na starcie = STRATEGIE, biuro: stanowiska w kolejności agentów", async () => {
    const { STRATEGIE } = await import("@/components/strategie");
    const e = await import("./etykiety");
    const n = await import("./napisy");
    expect(pl.start.pokazy.laboratorium.kroki).toEqual(STRATEGIE);
    for (const slownik of [pl, en]) {
      const b = n.napisyBiura(slownik);
      expect(b.agenci).toHaveLength(e.KOLEJNOSC_AGENTOW.length);
      for (const a of b.agenci) expect(a.opis).not.toBe("");
    }
    expect(n.napisyBiura(pl).agenci.map((a) => a.nazwa)).toEqual(e.KOLEJNOSC_AGENTOW.map(e.agent));
  });

  it("wstawElementy: elementy w miejscach {nazwa}, reszta tekstu bez zmian", async () => {
    const { wstawElementy } = await import("./napisy");
    const { renderToStaticMarkup } = await import("react-dom/server");
    const { createElement } = await import("react");
    const html = renderToStaticMarkup(
      createElement(
        "p",
        null,
        wstawElementy("między {od} a {do} USDT, {x}", {
          od: createElement("strong", null, "1"),
          do: "2",
        }),
      ),
    );
    expect(html).toBe("<p>między <strong>1</strong> a 2 USDT, {x}</p>");
  });
});

describe("cechy modelu i fakty agentów po angielsku (lib/cechy.ts, lib/fakty.ts)", () => {
  const POLSKIE = /[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/;

  it("każda cecha ma opis EN bez polskich znaków; wartości słowami po angielsku", async () => {
    const c = await import("./cechy");
    expect(Object.keys(c.CECHY_EN).sort()).toEqual(Object.keys(c.CECHY).sort());
    for (const [k, o] of Object.entries(c.CECHY_EN)) {
      expect(o.nazwa + o.objasnienie, k).not.toMatch(POLSKIE);
      const xs = ["rsi_14", "adx_14"].includes(k)
        ? [10, 22, 50, 80]
        : [-1, -0.5, 0, 0.1, 0.5, 0.9, 1, 1.2, 3];
      for (const x of xs) {
        expect(o.wartosc(x).replace(/[\d,.\s%+−-]/g, ""), `${k}(${x})`).not.toMatch(POLSKIE);
      }
    }
    expect(c.wartoscCechy("rsi_14", null, "en")).toBe("no data");
    expect(c.nazwaCechy("nieznana", "opis z API", "en")).toBe("opis z API");
  });

  it("podsumowanie SHAP po angielsku z tych samych warunków co po polsku", async () => {
    const { podsumowanieShap } = await import("./cechy");
    const przypadki = [
      [
        { feature: "rsi_14", contribution: 0.3, value: 70 },
        { feature: "adx_14", contribution: 0.1, value: 30 },
        { feature: "macd_rel", contribution: -0.2, value: -0.01 },
      ],
      [
        { feature: "rsi_14", contribution: -0.3, value: 70 },
        { feature: "adx_14", contribution: 0.1, value: 30 },
      ],
      [{ feature: "rsi_14", contribution: 0, value: 70 }],
    ];
    for (const top of przypadki) {
      const en = podsumowanieShap(top, "en");
      expect(en).toHaveLength(podsumowanieShap(top).length);
      for (const z of en) expect(z).not.toMatch(POLSKIE);
    }
    expect(podsumowanieShap(przypadki[1] ?? [], "en")).toEqual([
      "The feature with the strongest effect on the model's result is “Strength of recent rises (RSI)”: it lowers the chance of a rise.",
      "The chance of a rise is raised by “Trend strength (ADX)”.",
    ]);
  });

  it("fakty: te same klucze i wartości liczbowe, opisy i słowa po angielsku", async () => {
    const { opisaneFakty } = await import("./fakty");
    const facts = {
      ema_20_dist: 0.01,
      ema_50_slope_24h: 0.2,
      adx_14: 30,
      vol_realized_24h: 0.02,
      sigma_24h: 0.03,
      var_95: -0.05,
      cvar_95: -0.07,
      garch_persistence: 0.9,
      model: "GARCH(1,1)",
      regime: "range",
      prob_range: 0.6,
      k: 50,
      n_up: 30,
      first_analog: "2026-01-01T00:00:00Z",
      last_analog: "2026-06-01T00:00:00Z",
      q10_ret_24h: -0.02,
      q90_ret_24h: 0.02,
      features_with_value: 19,
      features_total: 19,
      n_windows: 100,
      p_up_state_trend_up: 0.6,
      zmienna_bez_opisu: true,
    };
    const p = opisaneFakty(facts, "UTC", "historical");
    const a = opisaneFakty(facts, "UTC", "historical", "en");
    expect(a.glowne.map((f) => f.klucz)).toEqual(p.glowne.map((f) => f.klucz));
    expect(a.techniczne.map((f) => f.klucz)).toEqual(p.techniczne.map((f) => f.klucz));
    for (const f of [...a.glowne, ...a.techniczne]) {
      expect(f.opis + f.wartosc, f.klucz).not.toMatch(POLSKIE);
    }
    expect(a.glowne.find((f) => f.klucz === "regime")?.wartosc).toBe("sideways");
    expect(a.techniczne.find((f) => f.klucz === "zmienna_bez_opisu")?.wartosc).toBe("yes");
  });
});

describe("polski słownik = dawne teksty metod, czatu, prywatności i stanów (E12, EN część 4)", () => {
  it("źródła i zdania odpowiedzi metod: domyślnie polskie, po angielsku z tymi samymi liczbami", async () => {
    const m = await import("./metody");
    expect(pl.metody.zrodla).toEqual({
      historia: "test na historii",
      zywo: "prognozy sprawdzone na żywo",
    });
    expect(m.odpowiedzKalibracji("Trend", 0.0712, pl.metody.odpowiedz)).toBe(
      m.odpowiedzKalibracji("Trend", 0.0712),
    );
    expect(m.odpowiedzKalibracji("Trend", 0.0712, en.metody.odpowiedz)).toBe(
      'The chances stated by the "Trend" model differed from how often the price really rose by 7,1 percentage points on average. That is more than 5 percentage points, so we treat this model as experimental. On the chart: the closer to the diagonal, the better.',
    );
    const punkty = [
      { brier: 0.2, brier_baseline_freq: 0.25 },
      { brier: 0.3, brier_baseline_freq: 0.25 },
    ];
    expect(m.odpowiedzBriera(punkty, en.metody.odpowiedz)).toBe(
      "On 1 of 2 days the model had a smaller error than guessing from the frequency of rises.",
    );
    const p = await import("./przewaga");
    expect(p.przewagaPoLudzku(0.021, en.metody.przewaga)).toBe("2,1% more accurate than guessing");
    expect(p.opisPrzewagi(-0.0004, en.metody.przewaga)).toBe("same as the baseline");
  });

  it("czat: przykłady jak PRZYKLADY, limit z szablonów = dawny tekst", async () => {
    const { PRZYKLADY } = await import("@/components/OdpowiedzCzatu");
    const { opisLimitu } = await import("@/components/Czat");
    expect(pl.zapytaj.czat.przyklady).toEqual([...PRZYKLADY]);
    expect(en.zapytaj.czat.przyklady).toHaveLength(PRZYKLADY.length);
    for (const s of [undefined, 0, 59, 61, 3599, 7200]) {
      expect(opisLimitu(s, "pytanie", pl.zapytaj.czat.limit)).toBe(opisLimitu(s, "pytanie"));
    }
    expect(opisLimitu(120, "pytanie", en.zapytaj.czat.limit)).toBe(
      "The question limit is used up. The next question in 2 min.",
    );
  });

  it("polityka prywatności opisuje każde ciasteczko platformy, w obu językach te same", async () => {
    const { CIASTECZKO_JEZYKA } = await import("./jezyk");
    const { CIASTECZKO_MOTYWU } = await import("./motyw");
    const { CIASTECZKO_TRYBU } = await import("./tryb");
    const kody = (s: typeof pl) => s.prywatnosc.przegladarka.lista.map((c) => c.kod);
    expect(kody(pl)).toContain(CIASTECZKO_JEZYKA);
    // tryb kolorów (E12-6) i tryb zaawansowany (E12-2): ciasteczka od 01.01 i 02.01.2027
    expect(kody(pl)).toContain(CIASTECZKO_MOTYWU);
    expect(kody(pl)).toContain(CIASTECZKO_TRYBU);
    expect(kody(pl)).toEqual(
      expect.arrayContaining(["better-auth.session_token", "porada", "strefa", "gc_kapital"]),
    );
    expect(kody(en)).toEqual(kody(pl));
    for (const s of [pl, en]) {
      for (const c of s.prywatnosc.przegladarka.lista) expect(c.tekst).toContain("{kod}");
      expect(s.prywatnosc.dane.wiersze.every((w) => w.length === 3)).toBe(true);
      expect(s.prywatnosc.spis).toHaveLength(7);
      expect(s.prywatnosc.skrot.karty).toHaveLength(4);
    }
  });

  it("stany i 404: polskie napisy = dawne teksty komponentów", async () => {
    expect(pl.stany).toMatchObject({
      brakDanych: "Brak danych",
      ostatnie: "Ostatnie dane",
      ladowanie: "Trwa ładowanie danych",
      ponow: "Spróbuj ponownie",
      pobieram: "Pobieram…",
    });
    expect(pl.brak.tytul).toBe("Nie ma takiej strony");
    expect(pl.metody.spis).toHaveLength(en.metody.spis.length);
    expect(pl.metody.objasnienia).toHaveLength(en.metody.objasnienia.length);
    expect(pl.metody.listaZasad).toHaveLength(en.metody.listaZasad.length);
  });
});

describe("polski słownik = dawne teksty Laboratorium (E12, EN część 5: PL bez zmian)", () => {
  it("nazwy strategii, powody zakończenia, okresy generatora jak w kodzie", async () => {
    const { NAZWA_STRATEGII } = await import("./laboratorium");
    const { powodWyjscia } = await import("./etykiety");
    const { OKRESY_GENERATORA, opisOkresuPominietego } = await import("./ai");
    const { wstaw } = await import("./napisy");
    expect(pl.laboratorium.nazwyStrategii).toEqual(NAZWA_STRATEGII);
    for (const [kod, tekst] of Object.entries(pl.laboratorium.wyniki.powody)) {
      expect(tekst).toBe(powodWyjscia(kod));
    }
    const g = pl.laboratorium.generator;
    expect(g.okresy).toBe(OKRESY_GENERATORA);
    expect(wstaw(g.okresPominiety, { okres: "45 dni", okresy: g.okresy })).toBe(
      opisOkresuPominietego("45 dni"),
    );
    expect(Object.keys(en.laboratorium.nazwyStrategii)).toEqual(Object.keys(NAZWA_STRATEGII));
  });

  it("opcje formularza = STRATEGIE (te same co podgląd na starcie), trzy przykłady", async () => {
    const { STRATEGIE } = await import("@/components/strategie");
    const { napisyLaboratorium } = await import("./napisy-laboratorium");
    expect(napisyLaboratorium(pl).strategie).toEqual(STRATEGIE);
    expect(napisyLaboratorium(en).strategie.map((s) => s.id)).toEqual(STRATEGIE.map((s) => s.id));
    // ta sama nazwa strategii w formularzu, w wyniku, w podglądzie generatora i na koncie
    for (const s of [pl, en]) {
      for (const o of napisyLaboratorium(s).strategie) {
        expect(
          s.laboratorium.nazwyStrategii[o.id as keyof typeof s.laboratorium.nazwyStrategii],
        ).toBe(o.nazwa);
      }
    }
    expect(pl.laboratorium.formularz.przyklad).toHaveLength(3);
    expect(en.laboratorium.formularz.przyklad).toHaveLength(3);
  });

  it("walidacja formularza: te same reguły, komunikaty w języku słownika", async () => {
    const { domyslne, sprawdz } = await import("./laboratorium");
    const teraz = new Date("2026-12-31T12:00:00Z");
    const zle = {
      ...domyslne("00000000-0000-0000-0000-000000000001", teraz),
      strategia: "ema_cross",
      emaSzybka: "abc",
      sl: "100",
      od: "2022-01-01",
    };
    const p = sprawdz(zle, teraz, pl.laboratorium.bledy);
    const e = sprawdz(zle, teraz, en.laboratorium.bledy);
    expect(p.ok || e.ok).toBe(false);
    if (p.ok || e.ok) return;
    expect(Object.keys(e.bledy).sort()).toEqual(Object.keys(p.bledy).sort());
    expect(p.bledy).toMatchObject({
      emaSzybka: "Liczba całkowita od 2 do 500.",
      sl: "Wartość większa od 0 i mniejsza od 100 (procent) albo puste pole.",
      od: "Dane są dostępne od 01.01.2023.",
    });
    expect(e.bledy).toMatchObject({
      emaSzybka: "A whole number from 2 to 500.",
      sl: "A value greater than 0 and less than 100 (percent), or an empty field.",
    });
  });

  it("podsumowanie testu po angielsku: te same liczby co po polsku", async () => {
    const { podsumowanieTestu } = await import("@/components/WynikiTestu");
    const { napisyLaboratorium } = await import("./napisy-laboratorium");
    const { TEST_EMA } = await import("@/test/dane");
    const [pierwsze, drugie] = podsumowanieTestu(TEST_EMA, napisyLaboratorium(en));
    expect(pierwsze).toBe(
      "Had you put 10 000,00 USDT into BTC on 05.12.2024 following the \u201cEMA crossover\u201d strategy, by 05.12.2026 after costs you would have 4 315,44 USDT (\u221256,8%).",
    );
    expect(drugie).toBe(
      "Just holding the asset for the whole period would have given 4 601,00 USDT (\u221254,0%), so the strategy did 285,55 USDT worse.",
    );
  });
});

describe("liczby po angielsku w cechach, faktach i odczytach (E12, EN część 6)", () => {
  it("wartości cech i faktów: kropka dziesiętna po angielsku, przecinek po polsku", async () => {
    const { wartoscCechy } = await import("./cechy");
    expect(wartoscCechy("vol_realized_24h", 0.0321, "en")).toBe("3.2%");
    expect(wartoscCechy("vol_realized_24h", 0.0321, "pl")).toBe("3,2%");
    expect(wartoscCechy("nieznana_cecha", 1.23456, "en")).toBe("1.2346");
    expect(wartoscCechy("nieznana_cecha", 1.23456)).toBe("1,2346");
    const { przewagaPoLudzku, opisPrzewagi } = await import("./przewaga");
    expect(przewagaPoLudzku(0.0004, en.metody.przewaga, "en")).toBe(en.metody.przewaga.tak);
    expect(opisPrzewagi(0.021, en.metody.przewaga, "en")).toContain("2.1%");
    expect(opisPrzewagi(0.021)).toContain("2,1%");
  });
});

describe("uwagi recenzji E12-en-laboratorium (N1, N4)", () => {
  it("nazwa strategii z API: tylko własne klucze słownika, nieznany typ jako nazwa techniczna (N1)", async () => {
    const { nazwaStrategiiN } = await import("./nazwa-strategii");
    const nazwy = pl.laboratorium.nazwyStrategii;
    expect(nazwaStrategiiN(nazwy, "ema_cross")).toBe(nazwy.ema_cross);
    for (const zly of [
      "toString",
      "constructor",
      "__proto__",
      "hasOwnProperty",
      "nowa_strategia",
    ]) {
      expect(nazwaStrategiiN(nazwy, zly)).toBe(zly);
    }
  });

  it("opcje formularza dobierane po id kroku, nie po pozycji w słowniku (N4)", async () => {
    const { napisyLaboratorium } = await import("./napisy-laboratorium");
    const odwrocone = structuredClone(pl);
    odwrocone.start.pokazy.laboratorium.kroki.reverse();
    expect(napisyLaboratorium(odwrocone).strategie).toEqual(napisyLaboratorium(pl).strategie);
    for (const s of [pl, en]) {
      const ids = s.start.pokazy.laboratorium.kroki.map((k) => k.id);
      expect(ids).toEqual(["buy_and_hold", "ema_cross", "assessment_threshold"]);
    }
  });
});
