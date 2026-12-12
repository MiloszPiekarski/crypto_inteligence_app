// @vitest-environment node
import { describe, expect, it } from "vitest";
import { kluczIp, Limiter, REGULY } from "@/lib/limity";

describe("limiter prób", () => {
  it("przepuszcza do limitu w oknie, potem podaje czas oczekiwania, a po oknie znowu przepuszcza", () => {
    let t = 1_000_000;
    const l = new Limiter(() => t);
    const r = { nazwa: "test", limit: 3, oknoS: 60 };
    for (let i = 0; i < 3; i++) expect(l.sprawdz([[r, "a@b.pl"]])).toBeNull();
    expect(l.sprawdz([[r, "a@b.pl"]])).toBe(60);
    t += 30_000;
    expect(l.sprawdz([[r, "a@b.pl"]])).toBe(30);
    t += 30_001;
    expect(l.sprawdz([[r, "a@b.pl"]])).toBeNull();
  });

  it("wielkość liter i spacje w adresie nie omijają limitu", () => {
    const l = new Limiter(() => 0);
    const r = { nazwa: "test", limit: 1, oknoS: 60 };
    expect(l.sprawdz([[r, "A@B.pl"]])).toBeNull();
    expect(l.sprawdz([[r, " a@b.PL "]])).not.toBeNull();
  });

  it("blokada jednej reguły nie zużywa prób pozostałych (para sprawdzana razem)", () => {
    const l = new Limiter(() => 0);
    const email = { nazwa: "e", limit: 1, oknoS: 60 };
    const ip = { nazwa: "i", limit: 2, oknoS: 60 };
    expect(
      l.sprawdz([
        [email, "x"],
        [ip, "1.2.3.4"],
      ]),
    ).toBeNull();
    expect(
      l.sprawdz([
        [email, "x"],
        [ip, "1.2.3.4"],
      ]),
    ).not.toBeNull();
    // IP ma jeszcze jedną próbę, bo odrzucona para jej nie zużyła
    expect(
      l.sprawdz([
        [email, "y"],
        [ip, "1.2.3.4"],
      ]),
    ).toBeNull();
    expect(
      l.sprawdz([
        [email, "z"],
        [ip, "1.2.3.4"],
      ]),
    ).not.toBeNull();
  });

  it("udane logowanie czyści licznik adresu", () => {
    const l = new Limiter(() => 0);
    const r = REGULY.logowanieEmail;
    for (let i = 0; i < r.limit; i++) l.sprawdz([[r, "a@b.pl"]]);
    expect(l.sprawdz([[r, "a@b.pl"]])).not.toBeNull();
    l.wyczysc(r, "a@b.pl");
    expect(l.sprawdz([[r, "a@b.pl"]])).toBeNull();
  });

  it("pamięć ograniczona: zalew unikalnych kluczy nie rośnie bez końca", () => {
    const l = new Limiter(() => 0);
    const r = { nazwa: "t", limit: 5, oknoS: 3600 };
    for (let i = 0; i < 50_100; i++) l.sprawdz([[r, `k${i}`]]);
    expect(l.rozmiar).toBeLessThanOrEqual(50_000);
  });

  it("odrzucone próby z unikalnymi kluczami nie zajmują pamięci (recenzja R1)", () => {
    const l = new Limiter(() => 0);
    const ip = REGULY.logowanieIp;
    for (let i = 0; i < ip.limit; i++) l.sprawdz([[ip, "1.2.3.4"]]);
    const przed = l.rozmiar;
    for (let i = 0; i < 60_000; i++) {
      expect(
        l.sprawdz([
          [REGULY.logowanieEmail, `ofiara${i}@x.pl`],
          [ip, "1.2.3.4"],
        ]),
      ).not.toBeNull();
    }
    expect(l.rozmiar).toBe(przed);
  });

  it("wygasłe listy znikają z pamięci", () => {
    let t = 0;
    const l = new Limiter(() => t);
    const r = { nazwa: "t", limit: 1, oknoS: 60 };
    l.sprawdz([[r, "a"]]);
    t += 61_000;
    expect(l.wyczerpana(r, "a")).toBe(false);
    l.sprawdz([
      [{ nazwa: "inna", limit: 0, oknoS: 60 }, "x"],
      [r, "a"],
    ]);
    expect(l.rozmiar).toBe(0);
  });

  it("obcy klient nie blokuje logowania właścicielowi adresu (recenzja R3)", () => {
    const l = new Limiter(() => 0);
    const proba = (ip: string) =>
      l.sprawdz([
        [REGULY.logowanieEmailIp, `ofiara@x.pl|${ip}`],
        [REGULY.logowanieEmail, "ofiara@x.pl"],
        [REGULY.logowanieIp, ip],
      ]);
    for (let i = 0; i < REGULY.logowanieEmailIp.limit; i++) expect(proba("6.6.6.6")).toBeNull();
    expect(proba("6.6.6.6")).not.toBeNull();
    expect(proba("1.1.1.1")).toBeNull();
  });

  it("dzienny limit wiadomości serwera (recenzja R4)", () => {
    const l = new Limiter(() => 0);
    const r = REGULY.pocztaSerwer;
    for (let i = 0; i < r.limit; i++) expect(l.sprawdz([[r, "serwer"]])).toBeNull();
    expect(l.wyczerpana(r, "serwer")).toBe(true);
    expect(l.sprawdz([[r, "serwer"]])).toBe(24 * 60 * 60);
  });

  it("klucze w pamięci to skróty, nie adresy", () => {
    const l = new Limiter(() => 0);
    l.sprawdz([[REGULY.logowanieEmail, "tajny@adres.pl"]]);
    expect(
      JSON.stringify([...(l as unknown as { proby: Map<string, number[]> }).proby.keys()]),
    ).not.toContain("tajny");
  });
});

describe("klucz IP", () => {
  it("IPv4 bez zmian, IPv6 na /64, brak nagłówka wspólny klucz", () => {
    expect(kluczIp("203.0.113.7")).toBe("203.0.113.7");
    expect(kluczIp("2001:db8:1:2:3:4:5:6")).toBe("2001:db8:1:2::/64");
    expect(kluczIp("2001:db8:1:2::9")).toBe("2001:db8:1:2::/64");
    expect(kluczIp("2001:0db8:0001:0002:ffff::1")).toBe("2001:db8:1:2::/64");
    expect(kluczIp(null)).toBe("brak");
  });
});
