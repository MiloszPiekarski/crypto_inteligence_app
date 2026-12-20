import "server-only";
import { passkey } from "@better-auth/passkey";
import {
  type BetterAuthOptions,
  betterAuth,
  type DBAdapter,
  type GenericEndpointContext,
} from "better-auth";
import { memoryAdapter } from "better-auth/adapters/memory";
import { nextCookies } from "better-auth/next-js";
import { genericOAuth, jwt, twoFactor } from "better-auth/plugins";
import { Pool } from "pg";
import {
  audyt,
  type Dziennik,
  dziennikPg,
  dziennikWPamieci,
  wpisNowegoKonta,
  wpisOdlaczenia,
  wpisResetuHasla,
  wpisUsunieciaSesji,
  zapiszBezpiecznie,
} from "@/lib/audyt";
import { atrapaOidc } from "@/lib/oidc";
import { konfiguracjaPoczty, type Poczta, wiadomosc, wyslijWTle } from "@/lib/poczta";
import { czySposob, sposobSesji } from "@/lib/sposob-logowania";

/** Logowanie (ADR-0004 „Zmiany” 07.12.2026, G6p2): Better Auth w panelu, Google OAuth (od
 * 08.12.2026 także e-mail i hasło, gdy jest poczta: `emailDostepny`),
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
 * podmieni Google na obcy serwer.
 *
 * Rejestracja e-mailem i hasłem (ADR-0004 „Zmiany” 08.12.2026, prośba właściciela): włączona
 * tylko z wysyłką poczty (`lib/poczta.ts`: Resend albo atrapa w testach), bo bez potwierdzenia
 * adresu każdy mógłby założyć konto na cudzy e-mail. Adres trzeba potwierdzić przed pierwszym
 * logowaniem; link z wiadomości prowadzi do strony `/konto` z przyciskiem (akcja serwera woła
 * `auth.api`), więc trasy HTTP Better Auth zostają zamknięte (`TRASY_HTTP`). */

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
/** Nazwa wystawcy kodów TOTP w aplikacji uwierzytelniającej (pełny E6, rozmowa 02). */
export const WYSTAWCA_TOTP = "GoatCash";

/** Czy jest logowanie przez Google (klient Google albo atrapa OIDC w testach). */
export function googleDostepne(env: NodeJS.ProcessEnv = process.env): boolean {
  return atrapaOidc(env) !== null || Boolean(env.GOOGLE_CLIENT_ID && env.GOOGLE_CLIENT_SECRET);
}

/** Czy jest rejestracja i logowanie e-mailem (wymaga wysyłki poczty). */
export function emailDostepny(env: NodeJS.ProcessEnv = process.env): boolean {
  return konfiguracjaPoczty(env) !== null;
}

/** Czy logowanie jest skonfigurowane: adres i sekret, baza sesji (albo atrapa OIDC w testach,
 * sesje w pamięci) i co najmniej jeden sposób logowania (Google albo e-mail). */
export function logowanieDostepne(env: NodeJS.ProcessEnv = process.env): boolean {
  const podstawa = Boolean(env.BETTER_AUTH_URL && env.BETTER_AUTH_SECRET);
  if (atrapaOidc(env)) return podstawa;
  return podstawa && Boolean(env.AUTH_DATABASE_URL) && (googleDostepne(env) || emailDostepny(env));
}

/** Minimalna długość hasła (NIST SP 800-63B: co najmniej 8; 10 przy braku drugiego składnika)
 * i maksymalna (scrypt liczy skrót z całego hasła: bez limitu długie hasło to koszt CPU). */
export const HASLO_MIN = 10;
/** Dodanie sposobu logowania (Google, hasło) tylko z sesji młodszej niż tyle minut (recenzja
 * „Moje konto”, R2: przejęte ciasteczko sesji nie daje trwałego dostępu). */
export const SWIEZA_SESJA_MIN = 10;
export const HASLO_MAX = 128;
/** Ważność linków z wiadomości (potwierdzenie adresu, nowe hasło): 1 h. */
const WAZNOSC_S = 60 * 60;

/** Rodzaj tokenu potwierdzenia (JWT HS256 Better Auth, bez sprawdzania podpisu: tylko wybór
 * treści wiadomości; podpis sprawdza `verifyEmail` przy użyciu). */
/** Pola z treści tokenu potwierdzenia adresu (JWT Better Auth) do wyświetlenia i wyboru
 * wiadomości; **bez weryfikacji podpisu** (tę robi `verifyEmail`), więc nie do decyzji. */
export function daneTokenu(token: string): {
  rodzaj?: string;
  email?: string;
  nowy?: string;
} {
  try {
    const czesc = token.split(".")[1] ?? "";
    const p = JSON.parse(Buffer.from(czesc, "base64url").toString("utf-8")) as Record<
      string,
      unknown
    >;
    const s = (k: string) => (typeof p[k] === "string" ? (p[k] as string) : undefined);
    return { rodzaj: s("requestType"), email: s("email"), nowy: s("updateTo") };
  } catch {
    return {};
  }
}

const rodzajTokenu = (token: string) => daneTokenu(token).rodzaj;

/** Wiadomość o nowym sposobie logowania na istniejącym koncie (połączenie z Google,
 * ustawienie hasła) na adres konta (recenzja „Moje konto”, R2: przejęta sesja nie dodaje go
 * po cichu). Tylko z pocztą. */
function nowySposob(adres: string, poczta: Poczta) {
  return async (
    konto: { userId: string; providerId: string },
    kontekst: GenericEndpointContext | null,
  ) => {
    // tylko w endpointach Better Auth (callback Google, ustawienie hasła): kontekst tej
    // samej instancji; bezpośrednie wywołania adaptera (migracje, testy bazy) bez wiadomości
    const ctx = kontekst?.context;
    if (!ctx) return;
    // pierwszy sposób logowania to założenie konta (rejestracja, pierwsze logowanie
    // przez Google), nie dodanie sposobu
    const sposoby = await ctx.internalAdapter.findAccounts(konto.userId);
    if (sposoby.length < 2) return;
    const user = await ctx.internalAdapter.findUserById(konto.userId);
    if (!user) return;
    const sposob = konto.providerId === "credential" ? "hasło" : "Google";
    wyslijWTle(
      poczta,
      wiadomosc("nowy-sposob", user.email, `${adres}/konto?sekcja=bezpieczenstwo`, sposob),
    );
  };
}

/** Sprzątanie przy każdej nowej sesji (audyt końcowy, K5): wygasłe sesje (z IP i nagłówkiem
 * User-Agent), których Better Auth sam nie usuwa; wygasłe linki i stany OAuth (Better Auth
 * kasuje je tylko przy odczycie linku albo stanu, najwyżej raz na minutę, więc bez powrotów
 * z Google i resetów hasła leżałyby dalej); `idToken` Google zalogowanego konta (zostawiony
 * przez wersje sprzed tej zmiany; zapis tylko kont, które go mają, żeby logowanie nie
 * zmieniało `updatedAt` pozostałych). Błąd sprzątania nie blokuje logowania. */
export async function sprzatnij(
  adapter: Pick<DBAdapter, "deleteMany" | "updateMany">,
  userId: string,
  teraz: Date,
) {
  const wygasle = [{ field: "expiresAt", operator: "lt" as const, value: teraz }];
  await adapter.deleteMany({ model: "session", where: wygasle });
  await adapter.deleteMany({ model: "verification", where: wygasle });
  await adapter.updateMany({
    model: "account",
    where: [
      { field: "userId", value: userId },
      { field: "idToken", operator: "ne", value: null },
    ],
    update: { idToken: null },
  });
}

/** Konto OAuth bez `idToken`: panel go nie używa, a Better Auth zapisuje go bez szyfrowania
 * (zawiera e-mail, nazwę i zdjęcie z Google; recenzja K5, R3). Skutek uboczny: endpoint
 * Better Auth `/account-info` dla Google wymaga zapisanego `idToken` i bez niego zwraca 401;
 * panel go nie woła, a trasa HTTP jest zamknięta (`TRASY_HTTP`). */
export async function bezIdTokenu<T extends { idToken?: string | null }>(konto: T) {
  return { data: { ...konto, idToken: null } };
}

/** Opcje rejestracji e-mailem; wyłączona bez poczty. Linki prowadzą do `/konto` w panelu. */
function opcjeEmail(adres: string, poczta: Poczta | null, dziennik: Dziennik) {
  if (!poczta) return { emailAndPassword: { enabled: false } } as const;
  const link = (parametr: string, token: string) =>
    `${adres}/konto?${parametr}=${encodeURIComponent(token)}`;
  return {
    emailAndPassword: {
      enabled: true,
      requireEmailVerification: true,
      autoSignIn: false,
      minPasswordLength: HASLO_MIN,
      maxPasswordLength: HASLO_MAX,
      resetPasswordTokenExpiresIn: WAZNOSC_S,
      // nowe hasło wylogowuje wszystkie sesje (ktoś mógł znać stare)
      revokeSessionsOnPasswordReset: true,
      sendResetPassword: async ({ user, token }: { user: { email: string }; token: string }) => {
        wyslijWTle(poczta, wiadomosc("reset", user.email, link("haslo", token)));
      },
      // rejestracja na istniejący adres: ta sama odpowiedź co dla nowego (bez wyliczania kont);
      // właściciel adresu dostaje informację i drogę do nowego hasła zamiast drugiego konta
      onExistingUserSignUp: async ({ user }: { user: { email: string } }) => {
        wyslijWTle(poczta, wiadomosc("konto-istnieje", user.email, `${adres}/konto?widok=reset`));
      },
      // nowe hasło z linku z wiadomości potwierdza też adres (odbiorca ma dostęp do skrzynki);
      // konto założone na cudzy adres przestaje mieć hasło napastnika (ochrona przed przejęciem
      // konta przed jego założeniem przez właściciela adresu)
      onPasswordReset: async ({ user }: { user: { id: string; emailVerified: boolean } }) => {
        // Better Auth woła to po zmianie hasła (E6-7: dziennik audytu)
        await zapiszBezpiecznie(dziennik, wpisResetuHasla(user.id));
        if (user.emailVerified) return;
        const ctx = await auth().$context;
        await ctx.internalAdapter.updateUser(user.id, { emailVerified: true });
      },
    },
    emailVerification: {
      sendOnSignUp: true,
      // ponowny link po logowaniu na niepotwierdzone konto wysyła akcja panelu w granicach
      // limitu poczty (`zalogujEmailem`); Better Auth wysyłałby przy każdej próbie
      sendOnSignIn: false,
      // bez logowania po kliknięciu linku (recenzja „Moje konto”, R5): link potwierdzający
      // konta założonego przez kogoś innym hasłem nie daje sesji ani nie loguje ofiary na
      // cudze konto; po potwierdzeniu logowanie hasłem (kto go nie zna, ustawia nowe z linku)
      autoSignInAfterVerification: false,
      expiresIn: WAZNOSC_S,
      sendVerificationEmail: async ({
        user,
        token,
      }: {
        user: { email: string };
        token: string;
      }) => {
        const rodzaj =
          rodzajTokenu(token) === "change-email-verification" ? "nowy-adres" : "potwierdzenie";
        wyslijWTle(poczta, wiadomosc(rodzaj, user.email, link("potwierdz", token)));
      },
    },
    user: {
      changeEmail: {
        enabled: true,
        // najpierw potwierdzenie ze starego adresu, potem link na nowy (oba muszą przejść)
        sendChangeEmailConfirmation: async ({
          user,
          newEmail,
          token,
        }: {
          user: { email: string };
          newEmail: string;
          token: string;
        }) => {
          wyslijWTle(
            poczta,
            wiadomosc("zmiana-adresu", user.email, link("potwierdz", token), newEmail),
          );
        },
      },
    },
  } as const;
}

/** Opcje Better Auth (wspólne dla panelu i kontroli `auth-schema-drift`, która porównuje schemat
 * wymagany przez te opcje z bazą po migracjach Alembic). */
export function opcje(env: NodeJS.ProcessEnv, dziennikAudytu?: Dziennik) {
  const atrapa = atrapaOidc(env);
  const adres = origin(env.BETTER_AUTH_URL, atrapa !== null);
  const poczta = konfiguracjaPoczty(env);
  // jedna pula dla Better Auth i dziennika audytu (E6-7): konto `goatcash_panel` ma limit
  // połączeń, a wpis to jedno krótkie zapytanie po endpoincie, który tej puli już użył
  // Limity czasu (recenzja audytu panelu, R3): zapis audytu jest czekany w ścieżce logowania,
  // więc zablokowana tabela albo wyczerpana pula nie mogą zawiesić logowania bez końca.
  // Dotyczą też zapytań Better Auth (krótkie: sesje, konta, weryfikacje).
  const pula = atrapa
    ? null
    : new Pool({
        connectionString: env.AUTH_DATABASE_URL,
        max: 5,
        connectionTimeoutMillis: 5_000,
        lock_timeout: 2_000,
        statement_timeout: 10_000,
      });
  // `dziennikAudytu`: tylko testy jednostkowe (wpisy do sprawdzenia)
  const dziennik = dziennikAudytu ?? (pula ? dziennikPg(pula) : dziennikWPamieci());
  const email = opcjeEmail(adres, poczta, dziennik);
  const powiadomienie = poczta ? nowySposob(adres, poczta) : null;
  // WebAuthn nie przyjmuje adresu IP jako domeny (rpID), więc w trybie testowym (tylko pętla
  // zwrotna, `atrapaOidc`) passkeys działają na `localhost` z tym samym portem
  const lokalny = atrapa && adres ? adres.replace("://127.0.0.1", "://localhost") : null;
  const domenaPasskey = lokalny ? "localhost" : adres ? new URL(adres).hostname : "localhost";
  return {
    appName: "GoatCash",
    baseURL: adres,
    secret: env.BETTER_AUTH_SECRET,
    trustedOrigins: lokalny && lokalny !== adres ? [adres, lokalny] : [adres],
    // błąd powrotu OAuth sprzed odczytu stanu (podmieniony albo brakujący `state`) prowadzi na
    // Konto z komunikatem, a nie na `/api/auth/error` (trasa zamknięta, 404 w JSON; audyt
    // końcowy rozszerzenia, K3)
    onAPIError: { errorURL: "/konto?blad=logowanie" },
    database: atrapa
      ? memoryAdapter({
          user: [],
          session: [],
          account: [],
          verification: [],
          jwks: [],
          two_factor: [],
          passkey: [],
        })
      : (pula as Pool),
    ...email,
    databaseHooks: {
      account: {
        create: {
          before: bezIdTokenu,
          after: async (
            konto: { userId: string; providerId: string },
            kontekst: GenericEndpointContext | null,
          ) => {
            const ctx = kontekst?.context;
            // tylko w endpointach Better Auth (callback Google, ustawienie hasła)
            if (!ctx) return;
            try {
              const sposoby = await ctx.internalAdapter.findAccounts(konto.userId);
              await zapiszBezpiecznie(dziennik, wpisNowegoKonta(konto, sposoby.length));
            } catch (e) {
              console.error("audyt: odczyt kont nieudany", e instanceof Error ? e.name : "");
            }
            await powiadomienie?.(konto, kontekst);
          },
        },
        update: {
          before: async (konto: { idToken?: string | null }) =>
            "idToken" in konto ? bezIdTokenu(konto) : undefined,
        },
        delete: {
          after: async (
            konto: { userId: string; providerId: string },
            kontekst: GenericEndpointContext | null,
          ) => zapiszBezpiecznie(dziennik, wpisOdlaczenia(konto, kontekst?.path)),
        },
      },
      session: {
        create: {
          // sposób logowania sesji z trasy endpointu (wymóg 2FA roli administratora, ADR-0004
          // pkt 6; `lib/sposob-logowania.ts`)
          before: async (
            sesja: { amr?: unknown } & Record<string, unknown>,
            kontekst: GenericEndpointContext | null,
          ) => ({
            data: {
              ...sesja,
              amr: sposobSesji(
                kontekst?.path,
                sesja.amr,
                (kontekst?.context.session?.session as { amr?: unknown } | undefined)?.amr,
                // klucz w danych = wymiana sesji z przekazaną bieżącą sesją (przy logowaniu
                // go nie ma: pole bez wartości domyślnej)
                "amr" in sesja,
              ),
            },
          }),
          after: async (sesja: { userId: string }, kontekst: GenericEndpointContext | null) => {
            const ctx = kontekst?.context;
            if (!ctx) return;
            try {
              await sprzatnij(ctx.adapter, sesja.userId, new Date());
            } catch (e) {
              console.error("sesja: sprzatanie nieudane", e instanceof Error ? e.name : "");
            }
          },
        },
        // wylogowanie: `/sign-out` usuwa sesję przed hakiem endpointu, więc konto zna tylko
        // usuwany wiersz
        delete: {
          after: async (sesja: { userId: string }, kontekst: GenericEndpointContext | null) =>
            zapiszBezpiecznie(dziennik, wpisUsunieciaSesji(sesja, kontekst?.path)),
        },
      },
    },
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
    session: {
      expiresIn: 60 * 60 * 24 * 7,
      updateAge: 60 * 60 * 24,
      freshAge: 60 * 60 * 24,
      // kolumna `session.amr` z migracji 0023; ustawia ją tylko hak `session.create.before`
      additionalFields: { amr: { type: "string", required: false, input: false } },
    },
    account: {
      // tokeny Google w tabeli `account` szyfrowane sekretem (recenzja logowania panelu, F8)
      encryptOAuthTokens: true,
      accountLinking: {
        enabled: true,
        // #230 (recenzja wdrożenia logowania, R10; pełny E6): bez łączenia po samym adresie
        // e-mail przy logowaniu Google (np. adres Workspace przydzielony ponownie innej osobie
        // dostałby istniejące konto); łączy tylko zalogowany użytkownik w „Moje konto”
        disableImplicitLinking: true,
        // logowanie Google łączy się z kontem e-mailowym o tym samym adresie tylko wtedy, gdy
        // adres konta jest potwierdzony (jawnie, choć to domyślne: konto założone na cudzy
        // adres bez potwierdzenia nie przejmie logowania Google właściciela adresu)
        requireLocalEmailVerified: true,
        // połączenie z „Moje konto” robi zalogowany użytkownik, więc konto Google może mieć
        // inny adres niż konto GoatCash
        allowDifferentEmails: true,
        // ostatniego sposobu logowania nie da się odłączyć
        allowUnlinkingAll: false,
        updateUserInfoOnLink: false,
      },
    },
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
          // tylko to, czego potrzebuje API: `sub` (identyfikator), `sat` (świeżość sesji
          // przy usuwaniu konta) i `amr` (sposób logowania: rola administratora tylko przy
          // silnym, ADR-0004 pkt 6); bez e-maila i nazwy w tokenie
          definePayload: ({ session }) => {
            const amr: unknown = (session as { amr?: unknown }).amr;
            return {
              sat: Math.floor(new Date(session.createdAt).getTime() / 1000),
              amr: czySposob(amr) ? amr : "inne",
            };
          },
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
      // TOTP (pełny E6, rozmowa 02): drugi składnik przy logowaniu hasłem (Better Auth nie
      // stosuje go do logowania przez Google ani passkey, które same są silnym logowaniem).
      // `allowPasswordless`: konto tylko z Google też może włączyć TOTP; akcje panelu wymagają
      // wtedy świeżej sesji (`SWIEZA_SESJA_MIN`), żeby przejęte ciasteczko nie zablokowało
      // właściciela konta. Tabela `two_factor` z migracji Alembic (v0001, v0021).
      twoFactor({
        issuer: WYSTAWCA_TOTP,
        allowPasswordless: true,
        schema: { twoFactor: { modelName: "two_factor" } },
      }),
      // passkeys (WebAuthn): ceremonia przez akcje serwera panelu, trasy HTTP zamknięte
      // (`TRASY_HTTP`); domena i origin panelu z `BETTER_AUTH_URL`
      passkey({
        rpID: domenaPasskey,
        rpName: "GoatCash",
        origin: lokalny ?? (adres || null),
        // passkey omija TOTP, więc weryfikacja użytkownika (PIN, biometria) wymagana
        // (recenzja 02 C, R5)
        authenticatorSelection: { residentKey: "preferred", userVerification: "required" },
      }),
      // dziennik audytu (E6-7): za `twoFactor` i `passkey`, bo haki `after` wtyczek idą
      // w kolejności tej listy (logowanie czekające na kod TOTP ma już `newSession = null`)
      audyt(dziennik),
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

/** Usuwa linki nowego hasła usuniętego konta: Better Auth zapisuje je w `verification`
 * z identyfikatorem użytkownika jako wartością, bez klucza obcego, a kasuje dopiero przy
 * odczycie (audyt końcowy rozszerzenia, K4). Stan OAuth zostaje do wygaśnięcia (10 minut):
 * przy logowaniu bez danych konta, przy łączeniu z Google z identyfikatorem i adresem konta,
 * ale bez żywej sesji (usuniętej kaskadowo) nie da się go użyć (recenzja K3/K4, R1). Tokeny są
 * w bazie, bo panel nie ma `secondaryStorage`; z nim leżałyby pod kluczem identyfikatora
 * i `deleteMany` by ich nie znalazło (R3). Ścieżką inną niż ta akcja panelu (API wprost)
 * wiersze zostają do wygaśnięcia (godzina), bez skutku: konta już nie ma (R2). */
export async function usunLinkiKonta(
  kontekst: { adapter: Pick<DBAdapter, "deleteMany"> },
  userId: string,
) {
  await kontekst.adapter.deleteMany({
    model: "verification",
    where: [{ field: "value", value: userId }],
  });
}

/** Instancja Better Auth tworzona przy pierwszym użyciu (konfiguracja z czasu uruchomienia,
 * nie z czasu budowania obrazu). */
export function auth(): Auth {
  globalny.__goatcashAuth ??= utworz(process.env);
  return globalny.__goatcashAuth;
}
