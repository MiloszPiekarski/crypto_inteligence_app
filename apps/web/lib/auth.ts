import "server-only";
import { type BetterAuthOptions, betterAuth } from "better-auth";
import { memoryAdapter } from "better-auth/adapters/memory";
import { nextCookies } from "better-auth/next-js";
import { genericOAuth, jwt } from "better-auth/plugins";
import { Pool } from "pg";
import { atrapaOidc } from "@/lib/oidc";

/** Logowanie (ADR-0004 „Zmiany” 07.12.2026, G6p2): Better Auth w panelu, tylko Google OAuth,
 * sesja w Postgresie (tabele z migracji Alembic 0001, bez `better-auth migrate`), wtyczka
 * `jwt` wydaje tokeny EdDSA dla API (`aud` = `goatcash-api`, 15 min, `sat` = chwila
 * utworzenia sesji; API sprawdza je przez `/api/auth/jwks`).
 *
 * Konfiguracja tylko ze zmiennych środowiska (sekrety z SOPS, nigdy w repo):
 * `BETTER_AUTH_URL`, `BETTER_AUTH_SECRET`, `AUTH_DATABASE_URL`, `GOOGLE_CLIENT_ID`,
 * `GOOGLE_CLIENT_SECRET`. Bez klienta Google logowanie jest wyłączone (przycisk nieaktywny),
 * a reszta panelu działa bez zmian.
 *
 * Tryb testowy (Playwright, G6p2 `auth-e2e`): `GOATCASH_AUTH_TEST_OIDC` z adresem atrapy
 * dostawcy OIDC **tylko na adresie pętli zwrotnej** (127.0.0.1, ::1, localhost); wtedy dostawca
 * `google` to atrapa, a sesje są w pamięci procesu (bez Postgresa i Dockera, także na macOS).
 * Adres spoza pętli zwrotnej jest odrzucany: zmienna ustawiona omyłkowo na serwerze nie
 * podmieni Google na obcy serwer. */

export const AUDIENCE = "goatcash-api";
/** Nagłówek z adresem klienta, który ustawia Caddy z `CF-Connecting-IP` (G6p2). */
export const NAGLOWEK_IP = "x-goatcash-client-ip";
/** Trasy `/api/auth/*` dostępne przez HTTP (recenzja logowania panelu, F1): powrót od Google
 * i klucze publiczne dla API. Logowanie, wylogowanie, sesja i token idą przez `auth.api`
 * w procesie serwera panelu, więc reszta tras Better Auth (m.in. `/token`, `/get-session`,
 * `/get-access-token`, `/list-sessions`, `/update-user`) daje 404. */
export const TRASY_HTTP: ReadonlySet<string> = new Set([
  "/api/auth/callback/google",
  "/api/auth/jwks",
]);

/** Adres panelu sprowadzony do originu (`iss` tokenów musi być dokładnie taki jak
 * `GOATCASH_AUTH_ISSUER` w API, F9); poza atrapą tylko https (ciasteczka `Secure`, F3). */
export function origin(adres: string | undefined, atrapa: boolean): string {
  if (!adres) return "";
  const url = new URL(adres);
  if (!atrapa && url.protocol !== "https:") {
    throw new Error("BETTER_AUTH_URL: poza testami tylko https");
  }
  return url.origin;
}
export const DOSTAWCA = "google";

/** Czy logowanie jest skonfigurowane (klient Google albo atrapa w testach, adres i sekret). */
export function logowanieDostepne(env: NodeJS.ProcessEnv = process.env): boolean {
  const podstawa = Boolean(env.BETTER_AUTH_URL && env.BETTER_AUTH_SECRET);
  if (atrapaOidc(env)) return podstawa;
  return (
    podstawa && Boolean(env.AUTH_DATABASE_URL && env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET)
  );
}

/** Opcje Better Auth (wspólne dla panelu i kontroli `auth-schema-drift`, która porównuje schemat
 * wymagany przez te opcje z bazą po migracjach Alembic). */
export function opcje(env: NodeJS.ProcessEnv) {
  const atrapa = atrapaOidc(env);
  const adres = origin(env.BETTER_AUTH_URL, atrapa !== null);
  return {
    appName: "GoatCash",
    baseURL: adres,
    secret: env.BETTER_AUTH_SECRET,
    trustedOrigins: [adres],
    database: atrapa
      ? memoryAdapter({ user: [], session: [], account: [], verification: [], jwks: [] })
      : new Pool({ connectionString: env.AUTH_DATABASE_URL, max: 5 }),
    emailAndPassword: { enabled: false },
    socialProviders:
      !atrapa && env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET
        ? {
            google: {
              clientId: env.GOOGLE_CLIENT_ID,
              clientSecret: env.GOOGLE_CLIENT_SECRET,
              prompt: "select_account",
            },
          }
        : {},
    session: { expiresIn: 60 * 60 * 24 * 7, updateAge: 60 * 60 * 24, freshAge: 60 * 60 * 24 },
    // tokeny Google w tabeli `account` szyfrowane sekretem (recenzja logowania panelu, F8)
    account: { encryptOAuthTokens: true },
    advanced: {
      // jawnie, a nie z domyślnych: Better Auth wyłącza sprawdzanie Origin, gdy w środowisku jest
      // `TEST` albo `NODE_ENV=test` (recenzja logowania panelu, F3)
      disableOriginCheck: false,
      disableCSRFCheck: false,
      useSecureCookies: atrapa === null,
      // adres klienta od Caddy (z CF-Connecting-IP), nie krawędź Cloudflare z X-Forwarded-For:
      // limiter Better Auth i `session.ipAddress` (F5)
      ipAddress: { ipAddressHeaders: [NAGLOWEK_IP] },
    },
    plugins: [
      jwt({
        // token tylko w procesie serwera panelu (`auth.api.getToken`), nigdy w odpowiedzi do
        // przeglądarki: bez nagłówka `set-auth-jwt`, trasa `/token` zamknięta w route.ts (F1)
        disableSettingJwtHeader: true,
        jwks: { keyPairConfig: { alg: "EdDSA", crv: "Ed25519" } },
        jwt: {
          issuer: adres,
          audience: AUDIENCE,
          expirationTime: "15m",
          // tylko to, czego potrzebuje API: `sub` (identyfikator) i `sat` (świeżość sesji
          // przy usuwaniu konta); bez e-maila i nazwy w tokenie
          definePayload: ({ session }) => ({
            sat: Math.floor(new Date(session.createdAt).getTime() / 1000),
          }),
        },
      }),
      // atrapa OIDC tylko w testach; w produkcji lista dostawców jest pusta
      genericOAuth({
        config: atrapa
          ? [
              {
                providerId: DOSTAWCA,
                clientId: "atrapa",
                clientSecret: "atrapa",
                discoveryUrl: `${atrapa}/.well-known/openid-configuration`,
                scopes: ["openid", "email", "profile"],
                pkce: true,
              },
            ]
          : [],
      }),
      nextCookies(),
    ],
  } satisfies BetterAuthOptions;
}

function utworz(env: NodeJS.ProcessEnv) {
  return betterAuth(opcje(env));
}

export type Auth = ReturnType<typeof utworz>;
// Jedna instancja na proces: akcje serwera i route handler `/api/auth` są w Next.js osobnymi
// paczkami z osobnymi kopiami modułów, a muszą dzielić stan (w trybie atrapy bazę w pamięci,
// w produkcji pulę połączeń).
const globalny = globalThis as typeof globalThis & { __goatcashAuth?: Auth };

/** Instancja Better Auth tworzona przy pierwszym użyciu (konfiguracja z czasu uruchomienia,
 * nie z czasu budowania obrazu). */
export function auth(): Auth {
  globalny.__goatcashAuth ??= utworz(process.env);
  return globalny.__goatcashAuth;
}
