import { describe, expect, it } from "vitest";
import wpisy from "@/e2e/fixtures/brain-decisions.json";
import biurko from "@/e2e/fixtures/brain-desk.json";
import {
  adresDziennika,
  kiedy,
  odczytajSzukanie,
  opisZdarzenia,
  podsumowaniePogody,
  pytanieDziennika,
  type Szukanie,
  type Wpis,
  zdaniePogody,
} from "@/lib/dziennik";
import { dzienPola, poczatekDnia } from "@/lib/format";
import type { BrainDesk } from "@/lib/typy";

const DZIS = "2026-12-05";
const H = 3_600_000;
const STREFA = "Europe/Warsaw";
const pogoda = biurko.weather as BrainDesk["weather"];

const szukaj = (p: Record<string, string>): Szukanie => {
  const s = odczytajSzukanie(p, DZIS);
  if (!s) throw new Error("bez pytania");
  return s;
};

describe("dzień w strefie użytkownika", () => {
  it.each([
    ["2026-12-05", "Europe/Warsaw", "2026-12-04T23:00:00.000Z"],
    ["2026-07-05", "Europe/Warsaw", "2026-07-04T22:00:00.000Z"],
    ["2026-12-05", "America/Los_Angeles", "2026-12-05T08:00:00.000Z"],
    ["2026-12-05", "Asia/Kathmandu", "2026-12-04T18:15:00.000Z"],
    ["2026-12-05", "UTC", "2026-12-05T00:00:00.000Z"],
  ])("%s w %s zaczyna się %s", (dzien, strefa, chwila) => {
    const od = poczatekDnia(dzien, strefa);
    expect(new Date(od ?? 0).toISOString()).toBe(chwila);
    expect(dzienPola(od ?? 0, strefa)).toBe(dzien);
    expect(dzienPola((od ?? 0) - 1, strefa)).not.toBe(dzien);
  });
  it("odrzuca daty, których nie ma", () => {
    for (const zla of ["2026-02-30", "2026-13-01", "5.12.2026", "", "2026-12-05x"])
      expect(poczatekDnia(zla, STREFA)).toBeNull();
  });
});

describe("pytanie do dziennika", () => {
  it("bez parametrów dziennik jest zamknięty", () => {
    expect(odczytajSzukanie({}, DZIS)).toBeNull();
    expect(odczytajSzukanie({ rynki: "x" }, DZIS)).toBeNull();
  });
  it.each([
    ["2026-12-05", 24],
    ["2026-10-25", 25],
    ["2026-03-29", 23],
  ])("doba %s ma %i h", (dzien, godzin) => {
    const p = pytanieDziennika(szukaj({ dzien }), STREFA);
    expect(((p?.to_ms ?? 0) - (p?.from_ms ?? 0)) / H).toBe(godzin);
  });
  it("czyta walutę w każdym zapisie, a zły wybór zamienia na okazje", () => {
    for (const waluta of ["eth", " ETH-USDT", "ethusdt", "ETH/USDT"])
      expect(pytanieDziennika(szukaj({ waluta, pokaz: "x" }), STREFA)).toMatchObject({
        symbol: "ETH-USDT",
        show: "chances",
      });
    expect(pytanieDziennika(szukaj({ waluta: "" }), STREFA)).not.toHaveProperty("symbol");
  });
  it("nie pyta API o bzdury", () => {
    const zle: Record<string, string>[] = [{ waluta: "%'" }, { dzien: "2026-02-31" }];
    for (const p of zle) expect(pytanieDziennika(szukaj(p), STREFA)).toBeNull();
    expect(szukaj({ przed: "-1", wpis: "1e9" })).toMatchObject({ przed: null, wpis: null });
  });
  it("adres prowadzi do tego samego pytania", () => {
    const s = szukaj({ dzien: DZIS, waluta: "ETH", pokaz: "all", przed: "8" });
    const url = new URL(adresDziennika(s, { wpis: 7 }), "https://x.pl");
    expect(url.hash).toBe("#biurko-wpis");
    expect(szukaj(Object.fromEntries(url.searchParams))).toEqual({ ...s, wpis: 7 });
    expect(adresDziennika(s, { przed: 3 })).toContain("przed=3");
  });
});

describe("zdania", () => {
  const w = (kind: Wpis["kind"], event: Partial<NonNullable<Wpis["event"]>>): Wpis => ({
    seq: 1,
    at_ms: 60_000,
    from_ms: 0,
    minutes: 2,
    kind,
    reasons: [],
    chances: [],
    closed: [],
    event: {
      source: null,
      close_positions: null,
      limit: null,
      value: null,
      late: null,
      ...event,
    },
  });
  it("mówi, co się stało i skąd przyszło polecenie", () => {
    expect(opisZdarzenia(w("stop", { source: "panel", close_positions: true }))).toBe(
      "Zatrzymanie z panelu z zamknięciem pozycji.",
    );
    expect(opisZdarzenia(w("restart", { source: "server" }))).toBe(
      "Wznowienie poleceniem na serwerze.",
    );
    expect(opisZdarzenia(w("limit", { limit: "open_risk", value: 0.025 }))).toContain(
      "Ryzyko otwartych pozycji = 0,025",
    );
    expect(opisZdarzenia(w("unreadable", {}))).toContain("Nieczytelny wpis");
    expect(opisZdarzenia(w("prices", { late: 0 }))).toBe("");
    expect(opisZdarzenia(w("prices", { late: -5.5 }))).toContain("−5,50 USD");
  });
  it("każdy nagrany wpis ma treść", () => {
    for (const e of wpisy.entries as Wpis[])
      expect(
        opisZdarzenia(e) !== "" || e.reasons.length + e.chances.length + e.closed.length > 0,
      ).toBe(true);
  });
  it("kilka minut to zakres z liczbą decyzji", () => {
    expect(kiedy(w("cycle", {}), "UTC")).toBe(
      "01.01.1970, 00:00 UTC – 01.01.1970, 00:01 UTC (decyzji: 2)",
    );
  });
});

describe("pogoda rynkowa", () => {
  it("mówi od kiedy, co wolno i że stan jest chwiejny, bez procentu dopasowania", () => {
    const zdanie = zdaniePogody(pogoda, undefined, STREFA);
    expect(zdanie).toContain("Rynek: spokojny wzrost, od ");
    expect(zdanie).toContain("chwiejny");
    expect(zdanie).not.toContain("%");
  });
  it("nie zmyśla stanu", () => {
    const bez = { ...pogoda, now: null };
    const swiatlo = { name: "regime", state: "bad", text: "Stan rynku nieznany." } as const;
    expect(zdaniePogody(bez, swiatlo, STREFA)).toContain("odrzuca każdą okazję");
    const nieWiadomo = { ...swiatlo, state: "unknown", text: "Nie wiadomo: mózg stoi." } as const;
    expect(zdaniePogody(bez, nieWiadomo, STREFA)).toBe("Nie wiadomo: mózg stoi.");
  });
  it("podsumowanie obejmuje cały czas, także przerwy", () => {
    const suma = podsumowaniePogody(pogoda.history);
    expect(suma[0]?.stan).toBe("rynek boczny");
    expect(suma.reduce((a, b) => a + b.udzial, 0)).toBeCloseTo(1);
    expect(suma.find((x) => x.stan === "mózg nie działał")?.godziny).toBe(3);
  });
});
