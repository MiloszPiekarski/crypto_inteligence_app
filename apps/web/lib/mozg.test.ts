import { describe, expect, it } from "vitest";
import dane from "@/e2e/fixtures/brain-data-status.json";
import brak from "@/e2e/fixtures/brain-data-status-brak.json";
import {
  czasDzialania,
  czesciTytulu,
  duzaLiczba,
  funding,
  nazwaZrodla,
  wiadomosciNaMinute,
  wierszeRynkow,
  wniosekMozgu,
} from "@/lib/mozg";
import type { BrainDataStatus } from "@/lib/typy";

const S = dane as BrainDataStatus;
const PUSTO = brak as BrainDataStatus;

// Mózg AI, krok M1 (decyzja M39): liczby zakładki z odpowiedzi API (plik z prawdziwej
// aplikacji API, `test_api_brain.py`)
describe("wiadomosciNaMinute", () => {
  it("sumuje połączenia i dzieli na giełdy", () => {
    expect(wiadomosciNaMinute(S)).toEqual({ razem: 19_400, okx: 1400, bybit: 18_000 });
    expect(wiadomosciNaMinute(PUSTO)).toEqual({ razem: 0, okx: 0, bybit: 0 });
  });
});

describe("duzaLiczba", () => {
  it("miliony skrótem, mniejsze z grupami", () => {
    expect(duzaLiczba(2_175_940)).toBe("2,18 mln");
    expect(duzaLiczba(19_400)).toBe("19 400");
    expect(duzaLiczba(Number.NaN)).toBe("brak danych");
  });
});

describe("czasDzialania", () => {
  const teraz = new Date("2026-12-17T15:00:00Z");
  it("godziny i minuty, potem dni", () => {
    expect(czasDzialania("2026-12-17T12:55:00Z", teraz)).toBe("2 h 05 min");
    expect(czasDzialania("2026-12-16T11:00:00Z", teraz)).toBe("1 dzień 4 h");
    expect(czasDzialania("2026-12-13T15:00:00Z", teraz)).toBe("4 dni 0 h");
  });
  it("brak albo przyszłość: bez liczby", () => {
    expect(czasDzialania(null, teraz)).toBeNull();
    expect(czasDzialania("2026-12-18T00:00:00Z", teraz)).toBeNull();
  });
});

describe("funding", () => {
  it("procent z czterema miejscami", () => {
    expect(funding(0.0001)).toBe("0,0100%");
    expect(funding(-0.000064)).toBe("−0,0064%");
    expect(funding(null)).toBe("—");
  });
});

describe("wniosekMozgu", () => {
  it("dane świeże: giełdy, wiadomości, pary i brak sygnałów", () => {
    const w = wniosekMozgu(S);
    expect(w).toContain("OKX i Bybit");
    expect(w).toContain("19 400 wiadomości na minutę dla 2 par");
    expect(w).toContain("sygnałów jeszcze nie ma");
  });
  it("brak stanu i stan nieświeży mówią to wprost", () => {
    expect(wniosekMozgu(PUSTO)).toContain("jeszcze nie zapisało stanu");
    expect(wniosekMozgu({ ...S, fresh: false })).toContain("starszy niż 3 minuty");
  });
});

describe("wierszeRynkow i nazwaZrodla", () => {
  it("para z obu giełd w kolejności par; para bez danych pominięta", () => {
    const w = wierszeRynkow(S);
    expect(w.map((x) => x.para)).toEqual(["BTC-USDT"]);
    expect(w[0]?.okx?.close).toBe(45_000.5);
    expect(w[0]?.bybit).toBeNull();
  });
  it("znane źródła po polsku, nieznane bez zmian", () => {
    expect(nazwaZrodla("okx-announcements")).toBe("Ogłoszenia OKX");
    expect(nazwaZrodla("okx-status")).toBe("Przerwy techniczne OKX");
    expect(nazwaZrodla("inne")).toBe("inne");
  });
});

describe("czesciTytulu", () => {
  it("długi ciąg bez spacji dzielony co 32 znaki, zwykły tytuł w jednej części", () => {
    expect(czesciTytulu("Bitcoin rośnie po decyzji Fed")).toEqual([
      "Bitcoin rośnie po decyzji Fed",
    ]);
    const c = czesciTytulu(`Start ${"x".repeat(70)} koniec`);
    expect(c.map((x) => x.length)).toEqual([38, 32, 13]);
    expect(c.join("")).toBe(`Start ${"x".repeat(70)} koniec`);
    expect(c.join("")).not.toMatch(/\p{Cf}/u);
  });
});
