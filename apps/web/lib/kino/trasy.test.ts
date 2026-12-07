import { describe, expect, it } from "vitest";
import { kierunekLotu, miejsceSciezki, trasaKina } from "@/lib/kino/trasy";

const ID = "0b9f6c1e-2a3d-4e5f-8a9b-0c1d2e3f4a5b";
const BAZA = "https://goatcash.app/kino/aktywa/abc";

describe("trasaKina", () => {
  it("przegląd rynku i strona aktywa prowadzą do odpowiedników w /kino", () => {
    expect(trasaKina("/", BAZA)).toBe("/kino");
    expect(trasaKina(`/aktywa/${ID}`, BAZA)).toBe(`/kino/aktywa/${ID}`);
    expect(trasaKina(`/kino/aktywa/${ID}`, BAZA)).toBe(`/kino/aktywa/${ID}`);
    expect(trasaKina("/kino", BAZA)).toBe("/kino");
    expect(trasaKina("/laboratorium", BAZA)).toBe("/kino/laboratorium");
    expect(trasaKina("/kino/laboratorium/", BAZA)).toBe("/kino/laboratorium");
    expect(trasaKina("/metody?zrodlo=zywo", BAZA)).toBe("/kino/metody?zrodlo=zywo");
  });

  it("Zapytaj rynek i Konto (rozszerzenie 07.12.2026) też w scenie", () => {
    expect(trasaKina("/zapytaj", BAZA)).toBe("/kino/zapytaj");
    expect(trasaKina("/konto?blad=logowanie", BAZA)).toBe("/kino/konto?blad=logowanie");
    expect(trasaKina("/kino/konto/", BAZA)).toBe("/kino/konto");
    expect(trasaKina("/konto/usun", BAZA)).toBeNull();
  });

  it("parametry i kotwica zostają", () => {
    expect(trasaKina("/?szukaj=eth", BAZA)).toBe("/kino?szukaj=eth");
    expect(trasaKina(`/aktywa/${ID}?interwal=4h#agenci`, BAZA)).toBe(
      `/kino/aktywa/${ID}?interwal=4h#agenci`,
    );
  });

  it("link względny liczony od bieżącej strony", () => {
    expect(trasaKina("?interwal=1d", BAZA)).toBe("/kino/aktywa/abc?interwal=1d");
  });

  it("inne podstrony i inne domeny: zwykły link (null)", () => {
    expect(trasaKina("/api/zdrowie", BAZA)).toBeNull();
    expect(trasaKina("https://www.coingecko.com/", BAZA)).toBeNull();
    expect(trasaKina(`/aktywa/${ID}/cos`, BAZA)).toBeNull();
    expect(trasaKina("http://[zly", BAZA)).toBeNull();
  });
});

describe("miejsceSciezki", () => {
  it("rozpoznaje zakładki pod /kino", () => {
    expect(miejsceSciezki("/kino")).toBe("panorama");
    expect(miejsceSciezki(`/kino/aktywa/${ID}`)).toBe("obserwatorium");
    expect(miejsceSciezki(`/aktywa/${ID}`)).toBeNull();
    expect(miejsceSciezki("/kino/laboratorium")).toBe("laboratorium");
    expect(miejsceSciezki("/laboratorium")).toBeNull();
    expect(miejsceSciezki("/kino/metody")).toBe("stacja");
    expect(miejsceSciezki("/kino/zapytaj")).toBe("rozmowa");
    expect(miejsceSciezki("/kino/konto")).toBe("konto");
    expect(miejsceSciezki("/konto")).toBeNull();
  });
});

describe("kierunekLotu", () => {
  it("dalej w kolejności zakładek w prawo, wstecz w lewo", () => {
    expect(kierunekLotu("panorama", "obserwatorium")).toBe(1);
    expect(kierunekLotu("obserwatorium", "panorama")).toBe(-1);
    expect(kierunekLotu("intro", "panorama")).toBe(1);
    expect(kierunekLotu("obserwatorium", "obserwatorium")).toBe(1);
    expect(kierunekLotu("laboratorium", "panorama")).toBe(-1);
    expect(kierunekLotu("stacja", "rozmowa")).toBe(1);
    expect(kierunekLotu("konto", "rozmowa")).toBe(-1);
  });
});
