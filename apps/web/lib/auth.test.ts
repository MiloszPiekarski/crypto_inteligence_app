// @vitest-environment node
import { betterAuth } from "better-auth";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NAGLOWEK_IP, opcje, origin } from "@/lib/auth";

/** Opcje Better Auth panelu (recenzja logowania panelu: F3, F5, F8, F9). Baza: pula Postgresa
 * bez połączenia (Pool łączy się dopiero przy zapytaniu). */
const PRODUKCJA = {
  BETTER_AUTH_URL: "https://app.goatcash.app",
  BETTER_AUTH_SECRET: "test-sekret-panelu-0123456789-0123456789",
  AUTH_DATABASE_URL: "postgresql://nikt@127.0.0.1:1/brak",
  GOOGLE_CLIENT_ID: "klient",
  GOOGLE_CLIENT_SECRET: "sekret",
} as unknown as NodeJS.ProcessEnv;

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("origin (F9, F3)", () => {
  it("sprowadza adres do originu: iss bez ukośnika i ścieżki", () => {
    expect(origin("https://app.goatcash.app/", false)).toBe("https://app.goatcash.app");
    expect(origin("https://app.goatcash.app/konto?x=1", false)).toBe("https://app.goatcash.app");
  });

  it("poza atrapą tylko https", () => {
    expect(() => origin("http://app.goatcash.app", false)).toThrow(/https/);
    expect(origin("http://127.0.0.1:3210", true)).toBe("http://127.0.0.1:3210");
  });
});

describe("opcje Better Auth", () => {
  it("iss i trustedOrigins z originu, nie z surowej zmiennej (F9)", () => {
    const o = opcje({ ...PRODUKCJA, BETTER_AUTH_URL: "https://app.goatcash.app/" });
    expect(o.baseURL).toBe("https://app.goatcash.app");
    expect(o.trustedOrigins).toEqual(["https://app.goatcash.app"]);
  });

  it("adres klienta z nagłówka Caddy, ciasteczka Secure, tokeny Google szyfrowane (F5, F3, F8)", () => {
    const o = opcje(PRODUKCJA);
    expect(o.advanced.ipAddress.ipAddressHeaders).toEqual([NAGLOWEK_IP]);
    expect(o.advanced.useSecureCookies).toBe(true);
    expect(o.account.encryptOAuthTokens).toBe(true);
  });

  it("zmienna TEST nie wyłącza sprawdzania Origin i CSRF (F3)", async () => {
    vi.stubEnv("TEST", "1");
    vi.stubEnv("NODE_ENV", "test");
    const kontekst = await betterAuth(opcje(PRODUKCJA)).$context;
    expect(kontekst.skipOriginCheck).toBe(false);
    expect(kontekst.skipCSRFCheck).toBe(false);
  });
});
