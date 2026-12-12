// @vitest-environment node
import { describe, expect, it } from "vitest";
import { atrapaOidc } from "@/lib/oidc";

/** Atrapa OIDC tylko w testach (recenzja logowania panelu, F4): adres spoza pętli zwrotnej
 * i zmienna obok konfiguracji produkcyjnej to błąd, nie cicha podmiana Google. */
const z = (adres: string, reszta: Record<string, string> = {}) =>
  atrapaOidc({ GOATCASH_AUTH_TEST_OIDC: adres, ...reszta } as unknown as NodeJS.ProcessEnv);

describe("atrapaOidc", () => {
  it("bez zmiennej: brak atrapy", () => {
    expect(atrapaOidc({} as unknown as NodeJS.ProcessEnv)).toBeNull();
  });

  it.each([
    "http://127.0.0.1.evil.com",
    "http://localhost@evil.com",
    "http://127.0.0.1%2eevil.com",
    "http://0.0.0.0:4020",
    "http://[::ffff:127.0.0.1]:4020",
    "http://127.0.0.2:4020",
    "http://localhost:4020",
    "http://localhost.:4020",
    "https://127.0.0.1:4020",
    "http://evil.com",
    "nie-adres",
  ])("odrzuca %s", (adres) => {
    expect(() => z(adres)).toThrow();
  });

  it.each([
    ["http://127.0.0.1:4020", "http://127.0.0.1:4020"],
    ["http://[::1]:4020/sciezka?x=1", "http://[::1]:4020"],
    ["http://evil.com@127.0.0.1:4020", "http://127.0.0.1:4020"],
    ["HTTP://127.0.0.1:4020", "http://127.0.0.1:4020"],
    ["http://127.1:4020", "http://127.0.0.1:4020"],
    ["http://2130706433:4020", "http://127.0.0.1:4020"],
  ])("przyjmuje %s tylko jako origin na pętli zwrotnej", (adres, wynik) => {
    expect(z(adres)).toBe(wynik);
  });

  it.each(["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "AUTH_DATABASE_URL"])(
    "atrapa obok %s to błąd konfiguracji",
    (nazwa) => {
      expect(() => z("http://127.0.0.1:4020", { [nazwa]: "x" })).toThrow(/tylko w testach/);
    },
  );
});
