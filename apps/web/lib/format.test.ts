import { describe, expect, it } from "vitest";
import {
  BRAK_LICZBY,
  cena,
  cenaZLiczby,
  czas,
  czasTrwania,
  data,
  dzienDanych,
  etykietaOsi,
  godzina,
  liczba,
  nazwaStrefy,
  procent,
  szansa,
  wolumen,
  zaokraglijZapis,
  zmiana,
} from "@/lib/format";
import wektory from "@/lib/format.wektory.json";

describe("zgodność z formatowaniem Pythona (komunikaty API)", () => {
  it("liczba() daje te same napisy co number() w Pythonie", () => {
    expect(wektory.liczba.length).toBeGreaterThan(1000);
    for (const w of wektory.liczba)
      expect(liczba(w.x, w.digits), `${w.x}/${w.digits}`).toBe(w.tekst);
  });
  it("procent() daje te same napisy co percent() w Pythonie", () => {
    for (const w of wektory.procent)
      expect(procent(w.x, w.digits), `${w.x}/${w.digits}`).toBe(w.tekst);
  });
});

describe("zaokrąglanie zapisu dziesiętnego", () => {
  it.each([
    ["0.125", 2, "0.12"],
    ["0.135", 2, "0.14"],
    ["0.1250001", 2, "0.13"],
    ["2.5", 0, "2"],
    ["3.5", 0, "4"],
    ["-0.004", 2, "0.00"],
    ["-0.005", 2, "0.00"],
    ["-0.015", 2, "-0.02"],
    ["999.995", 2, "1000.00"],
    ["0.9999", 2, "1.00"],
    ["12", 2, "12.00"],
    ["0", 0, "0"],
  ])("%s do %i miejsc = %s", (zapis, digits, wynik) => {
    expect(zaokraglijZapis(zapis, digits)).toBe(wynik);
  });
  it("NaN i nieskończoność: „brak danych” zamiast liczby i bez błędu strony (U8)", () => {
    for (const x of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      expect(liczba(x, 2)).toBe(BRAK_LICZBY);
      expect(procent(x)).toBe(BRAK_LICZBY);
      expect(cenaZLiczby(x)).toBe(BRAK_LICZBY);
      expect(zmiana(x)).toEqual({
        kierunek: "neutralny",
        tekst: BRAK_LICZBY,
        czytnik: BRAK_LICZBY,
      });
    }
  });
});

describe("ceny, wolumen, szansa", () => {
  it("cena: grupy tysięcy, przecinek, więcej miejsc poniżej 1", () => {
    expect(cena("96432.1")).toBe("96 432,10");
    expect(cena("1399.584")).toBe("1 399,58");
    expect(cena("0.12056")).toBe("0,1206");
    expect(cena("0.00001234")).toBe("0,000012");
    expect(cena("1234567.005")).toBe("1 234 567,00");
    expect(cena("0")).toBe("0,000000");
  });
  it("cena: liczba miejsc na granicach 1 i 0,01 (drugi audyt E12b, U6: M02, M03)", () => {
    expect(cena("1")).toBe("1,00");
    expect(cena("0.9999")).toBe("0,9999");
    expect(cena("0.01")).toBe("0,0100");
    expect(cena("0.0099")).toBe("0,009900");
  });
  it("wolumen w skrócie", () => {
    expect(wolumen("1300000000")).toBe("1,3 mld");
    expect(wolumen("103500000")).toBe("103,5 mln");
    expect(wolumen("47600.4")).toBe("47,6 tys.");
    expect(wolumen("999")).toBe("999");
    // granice skal (mutacja M04: `>=` → `>`) i skala po zaokrągleniu (drugi audyt E12b, U17)
    expect(wolumen("1000")).toBe("1,0 tys.");
    expect(wolumen("1000000")).toBe("1,0 mln");
    expect(wolumen("1000000000")).toBe("1,0 mld");
    expect(wolumen("999.6")).toBe("1,0 tys.");
    expect(wolumen("999.4")).toBe("999");
    expect(wolumen("999950")).toBe("1,0 mln");
    expect(wolumen("999949")).toBe("999,9 tys.");
    expect(wolumen("999999999")).toBe("1,0 mld");
    expect(wolumen("1300000000000")).toBe("1300,0 mld");
    expect(wolumen("0")).toBe("0");
  });
  it("szansa wzrostu bez miejsc po przecinku", () => {
    expect(szansa(0.5186164801627671)).toBe("52%");
    expect(szansa(0)).toBe("0%");
    expect(szansa(1)).toBe("100%");
    expect(szansa(0.005)).toBe("0%");
  });
});

describe("zmiana procentowa", () => {
  it("kierunek znakiem, prefiksem i słowem", () => {
    expect(zmiana(0.0214)).toEqual({
      kierunek: "wzrost",
      tekst: "▲ +2,14%",
      czytnik: "wzrost o 2,14 procent",
    });
    expect(zmiana(-0.1393)).toEqual({
      kierunek: "spadek",
      tekst: "▼ −13,93%",
      czytnik: "spadek o 13,93 procent",
    });
  });
  it("wartość, która zaokrągla się do zera, jest neutralna (nie „−0,00%”)", () => {
    for (const x of [0, -0, 0.00004, -0.00004]) {
      expect(zmiana(x)).toEqual({
        kierunek: "neutralny",
        tekst: "■ ±0,00%",
        czytnik: "bez zmiany",
      });
    }
  });
  it("wartości skrajne", () => {
    expect(zmiana(12.3456).tekst).toBe("▲ +1 234,56%");
    expect(zmiana(-1).tekst).toBe("▼ −100,00%");
    expect(zmiana(0.00004).tekst).toBe("■ ±0,00%");
    expect(zmiana(0.000051).tekst).toBe("▲ +0,01%");
  });
});

describe("czas w strefie użytkownika (decyzja właściciela 08.12.2026)", () => {
  it("bez strefy: UTC (serwer bez ciasteczka)", () => {
    expect(czas("2026-12-05T11:00:00Z")).toBe("05.12.2026, 11:00 UTC");
    expect(czas("2026-12-31T23:30:00+02:00")).toBe("31.12.2026, 21:30 UTC");
    expect(czas("2026-01-01T00:00:00Z")).toBe("01.01.2026, 00:00 UTC");
    expect(data("2026-12-05T23:59:59Z")).toBe("05.12.2026");
    expect(godzina("2026-12-05T09:05:00Z")).toBe("09:05 UTC");
  });
  it("Polska: czas zimowy i letni, z przejściem przez północ i koniec roku", () => {
    expect(czas("2026-12-05T11:00:00Z", "Europe/Warsaw")).toBe("05.12.2026, 12:00 CET");
    expect(czas("2026-07-05T11:00:00Z", "Europe/Warsaw")).toBe("05.07.2026, 13:00 CEST");
    expect(czas("2026-12-31T23:30:00Z", "Europe/Warsaw")).toBe("01.01.2027, 00:30 CET");
    expect(data("2026-12-31T23:30:00Z", "Europe/Warsaw")).toBe("01.01.2027");
    expect(godzina("2026-12-05T23:05:00Z", "Europe/Warsaw")).toBe("00:05 CET");
  });
  it("strefa na zachód od UTC cofa datę", () => {
    expect(czas("2026-12-05T03:00:00Z", "America/Los_Angeles")).toBe("04.12.2026, 19:00 GMT-8");
  });
  it("zła strefa (np. podmienione ciasteczko) to UTC, nie błąd strony", () => {
    expect(czas("2026-12-05T11:00:00Z", "Mars/Olympus")).toBe("05.12.2026, 11:00 UTC");
    expect(czas("2026-12-05T11:00:00Z", "")).toBe("05.12.2026, 11:00 UTC");
  });
  it("dzień danych dziennych zostaje dniem UTC w każdej strefie", () => {
    expect(dzienDanych("2026-12-05T00:00:00Z")).toBe("05.12.2026");
    expect(data("2026-12-05T00:00:00Z", "America/Los_Angeles")).toBe("04.12.2026");
  });
  it("etykieta osi i nazwa strefy", () => {
    const ms = Date.parse("2026-12-05T11:00:00Z");
    expect(etykietaOsi(ms, "Europe/Warsaw")).toBe("05.12 12:00");
    expect(nazwaStrefy(ms, "Europe/Warsaw")).toBe("CET");
    expect(nazwaStrefy(ms)).toBe("UTC");
  });
  it("niepoprawny czas jest nazwany, nie zgadywany", () => {
    expect(czas("wczoraj")).toBe("czas nieznany");
    expect(data("")).toBe("data nieznana");
    expect(godzina("x", "Europe/Warsaw")).toBe("czas nieznany");
  });
  it("czas trwania", () => {
    expect(czasTrwania(0)).toBe("0 h");
    expect(czasTrwania(23)).toBe("23 h");
    expect(czasTrwania(24)).toBe("1 d");
    expect(czasTrwania(16419)).toBe("684 d 3 h");
  });
});
