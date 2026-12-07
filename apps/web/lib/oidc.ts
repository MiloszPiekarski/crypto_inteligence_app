/** Adres atrapy dostawcy OIDC dla testów (G6p2 `auth-e2e`) albo null. Tylko http na adresie
 * pętli zwrotnej (127.0.0.1, [::1]; bez `localhost`, który zależy od /etc/hosts); inny adres
 * to błąd konfiguracji: zmienna ustawiona omyłkowo na serwerze nie podmieni Google na obcy
 * serwer ani nie poszerzy CSP. Zmienna obok konfiguracji produkcyjnej (klient Google albo baza
 * sesji) też jest błędem, a nie cichym przełączeniem na atrapę i sesje w pamięci (recenzja
 * logowania panelu, F4). Błąd przerywa start panelu (`proxy.ts` czyta to przy załadowaniu).
 * Bez `server-only`, bo czyta go też `proxy.ts` (CSP `form-action`). */
const PETLA = new Set(["127.0.0.1", "[::1]"]);
const PRODUKCYJNE = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "AUTH_DATABASE_URL"] as const;

export function atrapaOidc(env: NodeJS.ProcessEnv = process.env): string | null {
  const adres = env.GOATCASH_AUTH_TEST_OIDC;
  if (!adres) return null;
  const url = new URL(adres);
  if (url.protocol !== "http:" || !PETLA.has(url.hostname)) {
    throw new Error("GOATCASH_AUTH_TEST_OIDC: tylko http na adresie pętli zwrotnej");
  }
  const konflikt = PRODUKCYJNE.filter((nazwa) => env[nazwa]);
  if (konflikt.length > 0) {
    throw new Error(
      `GOATCASH_AUTH_TEST_OIDC razem z ${konflikt.join(", ")}: atrapa tylko w testach`,
    );
  }
  return url.origin;
}

/** Strona logowania Google (przekierowanie po wysłaniu formularza logowania bez JS). */
export const GOOGLE_LOGOWANIE = "https://accounts.google.com";
