import "server-only";
import type { BetterAuthPlugin } from "better-auth";
import { createAuthMiddleware, isAPIError } from "better-auth/api";

/** Zdarzenia bezpieczeństwa z panelu w `audit_log` (pełny E6, E6-7).
 *
 * Panel dopisuje do tej samej tabeli co API (konto `goatcash_users`: profil, zgody, rola,
 * blokada); administrator czyta ją przez `GET /v1/admin/audit`, a opisy akcji są w
 * `lib/profil.ts` (`opisWpisu`). `actor` to identyfikator użytkownika Better Auth (API
 * zapisuje tak samo `user_id`), `target` ten sam identyfikator. W `details` tylko rodzaj
 * zdarzenia (sposób logowania, zakres): bez adresów IP, e-maili, nazw kluczy i tokenów.
 *
 * Źródła zdarzeń (ścieżki z kodu Better Auth 1.7.27 w `node_modules`, nie z dokumentacji):
 * - wtyczka `audyt` (hak `after`, `wpisPunktu`): wywołania endpointów przez `auth.api` i HTTP;
 *   wpis tylko przy powodzeniu (`ctx.context.returned` bez błędu). Wtyczka jest za `twoFactor`,
 *   bo haki `after` wtyczek idą w kolejności listy: przy logowaniu hasłem konta z TOTP hak
 *   `twoFactor` usuwa sesję i ustawia `newSession = null` (wpis logowania dopiero po kodzie);
 *   hak `hooks.after` z opcji szedłby przed nim i widziałby sesję, której już nie ma;
 * - haki bazy (`databaseHooks` w `lib/auth.ts`) tam, gdzie hak endpointu nie zna konta albo
 *   dostawcy: wylogowanie (`/sign-out` usuwa sesję przed hakiem), połączenie Google i ustawienie
 *   hasła (nowy wiersz `account` przy drugim sposobie logowania), odłączenie (`/unlink-account`
 *   dostaje tylko identyfikator wiersza);
 * - `onPasswordReset` (nowe hasło z linku: Better Auth woła go po zmianie hasła).
 *
 * Zapis best effort: błąd zapisu (baza, uprawnienia) nie psuje logowania; w logu tylko rodzaj
 * błędu, bez danych osobowych. */

export const AKCJE = [
  "logowanie",
  "wylogowanie",
  "haslo_zmienione",
  "haslo_zresetowane",
  "haslo_ustawione",
  "haslo_usuniete",
  "email_zmieniony",
  "totp_wlaczony",
  "totp_wylaczony",
  "kody_zapasowe_wygenerowane",
  "passkey_dodany",
  "passkey_usuniety",
  "sesje_uniewaznione",
  "google_polaczone",
  "google_odlaczone",
] as const;
export type AkcjaAudytu = (typeof AKCJE)[number];

export type WpisAudytu = {
  actor: string;
  action: AkcjaAudytu;
  target: string | null;
  details: Record<string, string>;
};

export interface Dziennik {
  zapisz(wpis: WpisAudytu): Promise<void>;
}

const INSERT = "INSERT INTO audit_log (actor, action, target, details) VALUES ($1, $2, $3, $4)";

/** Zapis do Postgresa tą samą pulą co Better Auth (konto `goatcash_panel`, prawo tylko
 * `INSERT(actor|action|target|details)`): bez drugiej puli połączeń w limicie konta. */
export function dziennikPg(pula: {
  query: (sql: string, parametry: unknown[]) => Promise<unknown>;
}): Dziennik {
  return {
    async zapisz(w) {
      await pula.query(INSERT, [w.actor, w.action, w.target, JSON.stringify(w.details)]);
    },
  };
}

const MAKS_W_PAMIECI = 1000;

/** Dziennik w pamięci procesu (tryb atrapy w testach: sesje też są w pamięci). */
export function dziennikWPamieci(): Dziennik & { wpisy: WpisAudytu[] } {
  const wpisy: WpisAudytu[] = [];
  return {
    wpisy,
    async zapisz(w) {
      wpisy.push(w);
      if (wpisy.length > MAKS_W_PAMIECI) wpisy.splice(0, wpisy.length - MAKS_W_PAMIECI);
    },
  };
}

/** Zapis bez rzucania: błąd idzie do logu bez treści wpisu (identyfikator konta zostaje poza
 * logiem). */
export async function zapiszBezpiecznie(dziennik: Dziennik, wpis: WpisAudytu | null) {
  if (!wpis) return;
  try {
    await dziennik.zapisz(wpis);
  } catch (e) {
    console.error(
      `audyt: zapis „${wpis.action}” nieudany (${e instanceof Error ? e.name : "nieznany błąd"})`,
    );
  }
}

type Uzytkownik = { user: { id: string } } | null | undefined;

/** To, czego hak potrzebuje z kontekstu endpointu Better Auth. */
export type PunktKoncowy = {
  path: string | undefined;
  returned: unknown;
  /** Nowa sesja z tego wywołania (null także przy logowaniu czekającym na kod TOTP). */
  newSession: Uzytkownik;
  /** Sesja z zapytania (endpointy zalogowanego konta). */
  session: Uzytkownik;
  query?: unknown;
};

/** Czy endpoint się udał: wynik bez błędu albo przekierowanie bez parametru `error` (powrót
 * od Google i linki z `callbackURL` kończą się przekierowaniem także przy powodzeniu, a każdy
 * błąd Better Auth kieruje na adres z `?error=`). */
export function udany(wynik: unknown): boolean {
  if (!isAPIError(wynik)) return true;
  if (wynik.statusCode !== 302) return false;
  const adres = new Headers(wynik.headers as HeadersInit | undefined).get("location");
  if (!adres) return false;
  try {
    return !new URL(adres, "http://panel.invalid").searchParams.has("error");
  } catch {
    return false;
  }
}

/** Treść tokenu JWT bez sprawdzania podpisu: tylko po udanym `/verify-email`, który podpis
 * już sprawdził. */
function ladunek(token: unknown): Record<string, unknown> {
  if (typeof token !== "string") return {};
  try {
    const czesc = token.split(".")[1] ?? "";
    const p: unknown = JSON.parse(Buffer.from(czesc, "base64url").toString("utf-8"));
    return typeof p === "object" && p !== null ? (p as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

const wpis = (
  actor: string | undefined,
  action: AkcjaAudytu,
  details: Record<string, string> = {},
): WpisAudytu | null => (actor ? { actor, action, target: actor, details } : null);

const ZAKRES: Record<string, string> = {
  "/revoke-session": "jedna",
  "/revoke-other-sessions": "inne",
  "/revoke-sessions": "wszystkie",
};

/** Wpis dziennika dla wywołania endpointu Better Auth albo null (błąd, zdarzenie spoza listy,
 * logowanie czekające na drugi składnik). */
export function wpisPunktu(p: PunktKoncowy): WpisAudytu | null {
  if (!p.path || !udany(p.returned)) return null;
  const nowa = p.newSession?.user.id;
  const zalogowany = p.session?.user.id;
  const logowanie = (sposob: string) => wpis(nowa, "logowanie", { sposob });
  switch (p.path) {
    case "/sign-in/email":
      return logowanie("haslo");
    // logowanie i pierwsze logowanie (założenie konta) przez Google; połączenie z kontem
    // zalogowanego użytkownika nie tworzy sesji, zapisuje je hak bazy (`wpisNowegoKonta`)
    case "/sign-in/social":
    case "/callback/:id":
      return logowanie("google");
    case "/passkey/verify-authentication":
      return logowanie("passkey");
    // ten sam endpoint potwierdza włączenie TOTP (sesja w zapytaniu, Better Auth wymienia
    // sesję) i drugi krok logowania hasłem (bez sesji, nowa sesja po kodzie)
    case "/two-factor/verify-totp":
      if (!nowa) return null;
      return zalogowany ? wpis(zalogowany, "totp_wlaczony") : logowanie("totp");
    case "/two-factor/verify-backup-code":
      return zalogowany ? null : logowanie("kod_zapasowy");
    case "/two-factor/disable":
      return wpis(zalogowany, "totp_wylaczony");
    case "/two-factor/generate-backup-codes":
      return wpis(zalogowany, "kody_zapasowe_wygenerowane");
    case "/change-password":
      return wpis(zalogowany, "haslo_zmienione");
    case "/passkey/verify-registration":
      return wpis(zalogowany, "passkey_dodany");
    case "/passkey/delete-passkey":
      return wpis(zalogowany, "passkey_usuniety");
    case "/revoke-session":
    case "/revoke-other-sessions":
    case "/revoke-sessions":
      return wpis(zalogowany, "sesje_uniewaznione", { zakres: ZAKRES[p.path] ?? "" });
    case "/verify-email": {
      // zmiana adresu kończy się linkiem z nowego adresu; potwierdzenie ze starego adresu
      // tylko wysyła ten link, a zwykłe potwierdzenie adresu nie jest zmianą
      const t = ladunek((p.query as { token?: unknown } | undefined)?.token);
      if (typeof t.updateTo !== "string" || t.requestType === "change-email-confirmation")
        return null;
      return wpis(typeof t.userId === "string" ? t.userId : undefined, "email_zmieniony");
    }
    default:
      return null;
  }
}

/** Nowy wiersz `account` (hak bazy po zapisie): drugi i kolejny sposób logowania to
 * połączenie z Google albo ustawienie hasła; pierwszy to założenie konta (bez wpisu). */
export function wpisNowegoKonta(
  konto: { userId: string; providerId: string },
  liczbaSposobow: number,
): WpisAudytu | null {
  if (liczbaSposobow < 2) return null;
  return konto.providerId === "credential"
    ? wpis(konto.userId, "haslo_ustawione")
    : wpis(konto.userId, "google_polaczone", { dostawca: konto.providerId });
}

/** Usunięty wiersz `account` w `/unlink-account` (odłączenie sposobu logowania). */
export function wpisOdlaczenia(
  konto: { userId: string; providerId: string },
  sciezka: string | undefined,
): WpisAudytu | null {
  if (sciezka !== "/unlink-account") return null;
  return konto.providerId === "credential"
    ? wpis(konto.userId, "haslo_usuniete")
    : wpis(konto.userId, "google_odlaczone", { dostawca: konto.providerId });
}

/** Usunięta sesja w `/sign-out` (wylogowanie; inne usunięcia sesji to wymiana sesji przy
 * TOTP, wygaśnięcie i unieważnienie, zapisywane osobno). */
export function wpisUsunieciaSesji(
  sesja: { userId: string },
  sciezka: string | undefined,
): WpisAudytu | null {
  return sciezka === "/sign-out" ? wpis(sesja.userId, "wylogowanie") : null;
}

export function wpisResetuHasla(userId: string): WpisAudytu | null {
  return wpis(userId, "haslo_zresetowane");
}

/** Wtyczka Better Auth z hakiem `after` na każdy endpoint (ma stać za `twoFactor`). */
export function audyt(dziennik: Dziennik) {
  return {
    id: "goatcash-audyt",
    hooks: {
      after: [
        {
          matcher: () => true,
          handler: createAuthMiddleware(async (ctx) => {
            let w: WpisAudytu | null = null;
            try {
              w = wpisPunktu({
                path: ctx.path,
                returned: ctx.context.returned,
                newSession: ctx.context.newSession,
                session: ctx.context.session,
                query: ctx.query,
              });
            } catch (e) {
              console.error(`audyt: odczyt zdarzenia nieudany (${(e as Error)?.name ?? ""})`);
            }
            await zapiszBezpiecznie(dziennik, w);
          }),
        },
      ],
    },
  } satisfies BetterAuthPlugin;
}
