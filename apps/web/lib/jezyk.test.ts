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
