// @vitest-environment node
import { betterAuth } from "better-auth";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  emailDostepny,
  googleDostepne,
  logowanieDostepne,
  NAGLOWEK_IP,
  opcje,
  origin,
} from "@/lib/auth";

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

  it("ciasteczko sesji na produkcji: prefiks __Secure-, Secure, HttpOnly, SameSite=Lax", async () => {
    // audyt końcowy rozszerzenia 12.12.2026 (macierz kont, poz. 12): test samej opcji nie
    // pokazywał, jakie ciasteczko Better Auth naprawdę ustawi; e2e działa na http bez Secure
    const { authCookies } = await betterAuth(opcje(PRODUKCJA)).$context;
    expect(authCookies.sessionToken.name).toMatch(/^__Secure-/);
    expect(authCookies.sessionToken.attributes).toMatchObject({
      secure: true,
      httpOnly: true,
      sameSite: "lax",
    });
  });

  it("zmienna TEST nie wyłącza sprawdzania Origin i CSRF (F3)", async () => {
    vi.stubEnv("TEST", "1");
    vi.stubEnv("NODE_ENV", "test");
    const kontekst = await betterAuth(opcje(PRODUKCJA)).$context;
    expect(kontekst.skipOriginCheck).toBe(false);
    expect(kontekst.skipCSRFCheck).toBe(false);
  });
});

const POCZTA = {
  RESEND_API_KEY: "re_test123",
  GOATCASH_MAIL_FROM: "GoatCash <konto@goatcash.app>",
};

describe("rejestracja e-mailem (ADR-0004 „Zmiany” 08.12.2026)", () => {
  it("bez poczty wyłączona: bez potwierdzenia adresu każdy założyłby konto na cudzy e-mail", () => {
    const o = opcje(PRODUKCJA);
    expect(o.emailAndPassword.enabled).toBe(false);
    expect(emailDostepny(PRODUKCJA)).toBe(false);
  });

  it("z pocztą: potwierdzenie adresu przed logowaniem, hasło 10–128, bez auto-logowania", () => {
    const o = opcje({ ...PRODUKCJA, ...POCZTA } as NodeJS.ProcessEnv);
    expect(o.emailAndPassword).toMatchObject({
      enabled: true,
      requireEmailVerification: true,
      autoSignIn: false,
      minPasswordLength: 10,
      maxPasswordLength: 128,
      revokeSessionsOnPasswordReset: true,
      resetPasswordTokenExpiresIn: 3600,
    });
    // ponowny link przy logowaniu wysyła akcja panelu w granicach limitu, nie Better Auth
    expect(o.emailVerification).toMatchObject({
      sendOnSignIn: false,
      expiresIn: 3600,
      autoSignInAfterVerification: false, // recenzja „Moje konto”, R5
    });
    expect(o.user?.changeEmail?.enabled).toBe(true);
  });

  it("łączenie z Google tylko z potwierdzonym adresem; ostatniego sposobu nie da się odłączyć", () => {
    const o = opcje(PRODUKCJA);
    expect(o.account.accountLinking).toMatchObject({
      requireLocalEmailVerified: true,
      allowUnlinkingAll: false,
    });
  });

  it("logowanie dostępne z samym e-mailem albo samym Google; bez bazy sesji nie", () => {
    const baza = {
      BETTER_AUTH_URL: "https://app.goatcash.app",
      BETTER_AUTH_SECRET: "s",
      AUTH_DATABASE_URL: "postgresql://x@y/z",
    };
    const e = (x: Record<string, string>) => x as unknown as NodeJS.ProcessEnv;
    expect(logowanieDostepne(e({ ...baza, ...POCZTA }))).toBe(true);
    expect(googleDostepne(e({ ...baza, ...POCZTA }))).toBe(false);
    expect(
      logowanieDostepne(e({ ...baza, GOOGLE_CLIENT_ID: "a", GOOGLE_CLIENT_SECRET: "b" })),
    ).toBe(true);
    expect(logowanieDostepne(e(baza))).toBe(false);
    const { AUTH_DATABASE_URL: _, ...bezBazy } = baza;
    expect(logowanieDostepne(e({ ...bezBazy, ...POCZTA }))).toBe(false);
  });

  it("rejestracja przez Better Auth: niepotwierdzony nie loguje się, link z poczty potwierdza", async () => {
    const poczta: { do: string; tekst: string }[] = [];
    const f = async (_a: unknown, o?: RequestInit) => {
      const c = JSON.parse(String(o?.body)) as { to: string[]; text: string };
      poczta.push({ do: c.to[0] ?? "", tekst: c.text });
      return new Response("{}");
    };
    vi.stubGlobal("fetch", f);
    const env = {
      BETTER_AUTH_URL: "http://127.0.0.1:3210",
      BETTER_AUTH_SECRET: "test-sekret-panelu-0123456789-0123456789",
      GOATCASH_AUTH_TEST_OIDC: "http://127.0.0.1:4020",
      GOATCASH_AUTH_TEST_MAIL: "http://127.0.0.1:4010",
    } as unknown as NodeJS.ProcessEnv;
    const a = betterAuth(opcje(env));
    const email = "jednostkowa@example.com";
    await a.api.signUpEmail({ body: { name: "K", email, password: "hasło testowe 1" } });
    await expect(
      a.api.signInEmail({ body: { email, password: "hasło testowe 1" } }),
    ).rejects.toMatchObject({ body: { code: "EMAIL_NOT_VERIFIED" } });
    await vi.waitFor(() => expect(poczta).toHaveLength(1));
    const link = poczta[0]?.tekst.match(/http:\/\/127\.0\.0\.1:3210\/konto\?potwierdz=(\S+)/);
    expect(link).not.toBeNull();
    await a.api.verifyEmail({ query: { token: decodeURIComponent(link?.[1] ?? "") } });
    const ok = await a.api.signInEmail({ body: { email, password: "hasło testowe 1" } });
    expect(ok.user.emailVerified).toBe(true);
    // za krótkie hasło odrzucone
    await expect(
      a.api.signUpEmail({ body: { name: "K", email: "inna@example.com", password: "krótkie1" } }),
    ).rejects.toMatchObject({ body: { code: "PASSWORD_TOO_SHORT" } });
  });
});

describe("#230: łączenie kont", () => {
  it("logowanie Google nie łączy się z kontem po samym adresie e-mail", () => {
    const o = opcje(PRODUKCJA);
    expect(o.account.accountLinking.disableImplicitLinking).toBe(true);
    expect(o.account.accountLinking.requireLocalEmailVerified).toBe(true);
  });

  it("passkeys: domena panelu, w trybie testowym localhost", () => {
    const o = opcje(PRODUKCJA);
    expect(o.trustedOrigins).toEqual(["https://app.goatcash.app"]);
    expect(o.plugins.map((p) => p.id)).toEqual(
      expect.arrayContaining(["jwt", "two-factor", "passkey"]),
    );
  });
});

describe("pula bazy panelu (recenzja audytu panelu, R3)", () => {
  it("limity czasu połączenia, blokady i zapytania: logowanie nie wisi na zablokowanej tabeli", async () => {
    const o = opcje(PRODUKCJA);
    const pula = o.database as unknown as {
      options: Record<string, unknown>;
      end(): Promise<void>;
    };
    expect(pula.options).toMatchObject({
      max: 5,
      connectionTimeoutMillis: 5_000,
      lock_timeout: 2_000,
      statement_timeout: 10_000,
    });
    await pula.end();
  });
});
