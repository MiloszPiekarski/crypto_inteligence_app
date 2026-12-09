// @vitest-environment node
import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const { slabeHaslo } = await import("@/lib/hasla");
const lista = (await import("@/lib/hasla-czeste.json")).default as string[];

describe("słabe hasła (recenzja „Moje konto”, R6)", () => {
  it("lista: tylko hasła 10–128 znaków, małe litery, bez powtórzeń", () => {
    expect(lista.length).toBe(9126); // zmiana listy = świadoma zmiana tego testu (wyjątek gitleaks)
    expect(new Set(lista).size).toBe(lista.length);
    for (const h of lista) {
      expect(h.length).toBeGreaterThanOrEqual(10);
      expect(h.length).toBeLessThanOrEqual(128);
      expect(h).toBe(h.toLowerCase());
    }
  });

  it.each([
    "1234567890",
    "qwertyuiop",
    "QWERTYUIOP",
    "1q2w3e4r5t",
    "password12",
    "aaaaaaaaaa",
    "abcabcabcabc",
    "ababababab1",
    "mojegoatcash1",
  ])("odrzuca %s", (h) => {
    expect(slabeHaslo(h)).not.toBeNull();
  });

  it("odrzuca hasło z nazwą skrzynki z adresu konta", () => {
    expect(slabeHaslo("milosz.kozy2026", "Milosz.Kozy@example.com")).not.toBeNull();
    expect(slabeHaslo("kozia grań 2026 mgła", "milosz@example.com")).toBeNull();
  });

  it.each(["kozia grań 2026 mgła", "Tr4wers-nad-Morskim", "zielona herbata o 7:15"])(
    "przepuszcza %s",
    (h) => {
      expect(slabeHaslo(h)).toBeNull();
    },
  );
});
