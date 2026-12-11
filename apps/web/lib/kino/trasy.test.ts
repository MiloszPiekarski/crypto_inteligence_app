import { describe, expect, it } from "vitest";
import { DAWNE_ADRESY_KINA, kierunekLotu, miejsceSciezki, trasaKina } from "@/lib/kino/trasy";

const ID = "0b9f6c1e-2a3d-4e5f-8a9b-0c1d2e3f4a5b";
const BAZA = "https://goatcash.app/aktywa/abc";

describe("trasaKina", () => {
  it("zakładki sceny pod adresami głównymi (ADR-0010)", () => {
    expect(trasaKina("/", BAZA)).toBe("/");
    expect(trasaKina("/rynek", BAZA)).toBe("/rynek");
    expect(trasaKina(`/aktywa/${ID}`, BAZA)).toBe(`/aktywa/${ID}`);
    expect(trasaKina(`/aktywa/${ID}/`, BAZA)).toBe(`/aktywa/${ID}`);
    expect(trasaKina("/laboratorium", BAZA)).toBe("/laboratorium");
    expect(trasaKina("/laboratorium/", BAZA)).toBe("/laboratorium");
    expect(trasaKina("/metody?zrodlo=zywo", BAZA)).toBe("/metody?zrodlo=zywo");
  });

  it("Zapytaj rynek i Konto też w scenie", () => {
    expect(trasaKina("/zapytaj", BAZA)).toBe("/zapytaj");
    expect(trasaKina("/konto?blad=logowanie", BAZA)).toBe("/konto?blad=logowanie");
    expect(trasaKina("/konto/", BAZA)).toBe("/konto");
    expect(trasaKina("/konto/usun", BAZA)).toBeNull();
  });

  it("parametry i kotwica zostają", () => {
    expect(trasaKina("/rynek?szukaj=eth", BAZA)).toBe("/rynek?szukaj=eth");
    expect(trasaKina(`/aktywa/${ID}?interwal=4h#agenci`, BAZA)).toBe(
      `/aktywa/${ID}?interwal=4h#agenci`,
    );
  });

  it("link względny liczony od bieżącej strony", () => {
    expect(trasaKina("?interwal=1d", BAZA)).toBe("/aktywa/abc?interwal=1d");
  });

  it("inne podstrony, dawne adresy /kino, inne domeny: zwykły link (null)", () => {
    expect(trasaKina("/api/zdrowie", BAZA)).toBeNull();
    expect(trasaKina("/kino", BAZA)).toBeNull();
    expect(trasaKina("/kino/panorama.webp", BAZA)).toBeNull();
    expect(trasaKina("/constructor", BAZA)).toBeNull();
    expect(trasaKina("https://www.coingecko.com/", BAZA)).toBeNull();
    expect(trasaKina(`/aktywa/${ID}/cos`, BAZA)).toBeNull();
    expect(trasaKina("http://[zly", BAZA)).toBeNull();
  });
});

describe("miejsceSciezki", () => {
  it("rozpoznaje zakładki", () => {
    expect(miejsceSciezki("/")).toBe("start");
    expect(miejsceSciezki("/rynek")).toBe("panorama");
    expect(miejsceSciezki(`/aktywa/${ID}`)).toBe("obserwatorium");
    expect(miejsceSciezki("/laboratorium")).toBe("laboratorium");
    expect(miejsceSciezki("/laboratorium/")).toBe("laboratorium");
    expect(miejsceSciezki("/metody")).toBe("stacja");
    expect(miejsceSciezki("/zapytaj")).toBe("rozmowa");
    expect(miejsceSciezki("/konto")).toBe("konto");
    expect(miejsceSciezki("/kino")).toBeNull();
    expect(miejsceSciezki("/toString")).toBeNull();
    expect(miejsceSciezki("/prywatnosc")).toBe("konto");
    expect(miejsceSciezki("/regulamin")).toBeNull();
  });
});

describe("DAWNE_ADRESY_KINA", () => {
  it("każda dawna zakładka /kino prowadzi do adresu zakładki, obrazy /kino/*.webp nie", () => {
    const zrodla = DAWNE_ADRESY_KINA.map((r) => r.source);
    expect(zrodla).toEqual([
      "/kino",
      "/kino/aktywa/:id",
      "/kino/laboratorium",
      "/kino/metody",
      "/kino/zapytaj",
      "/kino/konto",
    ]);
    for (const r of DAWNE_ADRESY_KINA) {
      // dawna Panorama (/kino) to dziś Przegląd rynku pod /rynek (strona główna pod /)
      expect(r.destination).toBe(r.source.replace(/^\/kino/, "") || "/rynek");
      expect(r.source).not.toContain("*");
    }
  });
});

describe("kierunekLotu", () => {
  it("dalej w kolejności zakładek w prawo, wstecz w lewo", () => {
    expect(kierunekLotu("panorama", "obserwatorium")).toBe(1);
    expect(kierunekLotu("obserwatorium", "panorama")).toBe(-1);
    expect(kierunekLotu("intro", "panorama")).toBe(1);
    expect(kierunekLotu("start", "panorama")).toBe(1);
    expect(kierunekLotu("panorama", "start")).toBe(-1);
    expect(kierunekLotu("obserwatorium", "obserwatorium")).toBe(1);
    expect(kierunekLotu("laboratorium", "panorama")).toBe(-1);
    expect(kierunekLotu("stacja", "rozmowa")).toBe(1);
    expect(kierunekLotu("konto", "rozmowa")).toBe(-1);
  });
});
