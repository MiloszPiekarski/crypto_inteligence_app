import { describe, expect, it } from "vitest";
import { SILNE, SPOSOBY, silne, sposobSesji } from "@/lib/sposob-logowania";

// Wymóg 2FA roli administratora (ADR-0004 pkt 6; audyt 19.12.2026, A1): sposób logowania
// sesji z trasy endpointu Better Auth; nieznana trasa nigdy nie daje silnego logowania.
describe("sposobSesji", () => {
  it.each([
    ["/sign-in/email", "haslo"],
    ["/sign-up/email", "haslo"],
    ["/two-factor/verify-totp", "totp"],
    ["/two-factor/verify-backup-code", "totp"],
    ["/passkey/verify-authentication", "passkey"],
    ["/callback/:id", "google"],
    ["/verify-email", "link"],
  ])("logowanie %s → %s", (sciezka, oczekiwany) => {
    expect(sposobSesji(sciezka, undefined, undefined)).toBe(oczekiwany);
  });

  it("trasa spoza listy i brak trasy: słabe „inne”, także przy silnej bieżącej sesji", () => {
    for (const sciezka of [undefined, "", "/sign-in/social", "/update-user", "/callback/google"])
      expect(sposobSesji(sciezka, undefined, "totp")).toBe("inne");
  });

  it("wymiana sesji przy zmianie hasła dziedziczy sposób bieżącej sesji", () => {
    expect(sposobSesji("/change-password", undefined, "passkey")).toBe("passkey");
    expect(sposobSesji("/change-password", undefined, "haslo")).toBe("haslo");
    expect(sposobSesji("/change-password", undefined, "ADMIN")).toBe("inne");
    expect(sposobSesji("/change-password", undefined, undefined)).toBe("inne");
  });

  it("wymiana sesji z przekazaną sesją: sposób z danych, nigdy z trasy (R1)", () => {
    expect(sposobSesji("/two-factor/enable", "google", undefined, true)).toBe("google");
    expect(sposobSesji("/two-factor/verify-totp", "haslo", undefined, true)).toBe("haslo");
    // sesja sprzed migracji 0023 (null) potwierdzająca TOTP nie staje się „totp”
    expect(sposobSesji("/two-factor/verify-totp", null, null, true)).toBe("inne");
    expect(sposobSesji("/two-factor/enable", "root", undefined, true)).toBe("inne");
    // wyłączenie TOTP odbiera sposób `totp`, inne zostają (R4)
    expect(sposobSesji("/two-factor/disable", "totp", undefined, true)).toBe("inne");
    expect(sposobSesji("/two-factor/disable", "passkey", undefined, true)).toBe("passkey");
  });

  it("logowanie (bez klucza w danych): z trasy, wartość w danych bez znaczenia", () => {
    expect(sposobSesji("/sign-in/email", "totp", undefined)).toBe("haslo");
  });
});

describe("silne", () => {
  it("tylko TOTP, passkey i Google", () => {
    expect([...SILNE].sort()).toEqual(["google", "passkey", "totp"]);
    expect(SPOSOBY.filter(silne).sort()).toEqual(["google", "passkey", "totp"]);
    for (const x of ["haslo", "link", "inne", "TOTP", "", null, undefined, 1, ["totp"]])
      expect(silne(x)).toBe(false);
  });
});
