// Sposób logowania sesji (`session.amr`) dla wymogu 2FA roli administratora (ADR-0004 pkt 6;
// rozmowa 02, audyt 19.12.2026, A1). Wartość ustawia wyłącznie hak bazy Better Auth przy
// tworzeniu sesji (`session.create.before` w `lib/auth.ts`) z trasy endpointu; pole ma
// `input: false`, więc klient go nie poda. Token JWT przenosi ją do API (`amr`), które
// przepuszcza rolę `admin` tylko przy sposobie z `SILNE`.

export const SPOSOBY = ["haslo", "totp", "passkey", "google", "link", "inne"] as const;
export type Sposob = (typeof SPOSOBY)[number];

/** Silne logowanie: hasło z kodem TOTP (albo kodem zapasowym), passkey z weryfikacją
 * użytkownika (`userVerification: required`), Google (decyzja 13 w `docs/produkt/stan/02.md`;
 * ten sam zbiór co `STRONG_AMR` w API i warunek workflow `staging-admin.yml`). */
export const SILNE: ReadonlySet<Sposob> = new Set<Sposob>(["totp", "passkey", "google"]);

/** Trasy, na których powstaje nowa sesja z logowania (ścieżka endpointu Better Auth). */
const LOGOWANIE: Readonly<Record<string, Sposob>> = {
  "/sign-in/email": "haslo",
  "/sign-up/email": "haslo",
  "/two-factor/verify-totp": "totp",
  "/two-factor/verify-backup-code": "totp",
  "/passkey/verify-authentication": "passkey",
  // Google, a w testach atrapa OIDC (`genericOAuth` używa tej samej trasy)
  "/callback/:id": "google",
  // link potwierdzający adres loguje (autoSignInAfterVerification): sam adres e-mail
  "/verify-email": "link",
};

/** Trasy, które wymieniają sesję zalogowanego użytkownika na nową (zmiana hasła z
 * unieważnieniem sesji): nowa sesja dziedziczy sposób bieżącej. Włączenie i wyłączenie TOTP
 * przekazują bieżącą sesję wprost (`createSession(…, override)`), więc pole przychodzi
 * w danych sesji. */
const WYMIANA = new Set(["/change-password"]);

export function czySposob(x: unknown): x is Sposob {
  return typeof x === "string" && (SPOSOBY as readonly string[]).includes(x);
}

/** Sposób logowania nowej sesji. Kolejność: wymiana sesji przez Better Auth z przekazaną
 * bieżącą sesją (włączenie, wyłączenie i potwierdzenie TOTP: klucz `amr` jest wtedy w danych
 * sesji, także jako null w sesji sprzed migracji 0023, i trasa nie ma znaczenia; recenzja
 * silnego logowania, R1), trasa logowania, wymiana sesji na trasie z listy `WYMIANA` (sposób
 * bieżącej sesji), w pozostałych przypadkach `inne` (słabe; trasa spoza listy nie daje
 * uprawnień administratora). Wyłączenie TOTP odbiera sesji sposób `totp` (R4). */
export function sposobSesji(
  sciezka: string | undefined,
  wDanych: unknown,
  biezacej: unknown,
  wymiana = false,
): Sposob {
  if (wymiana) {
    if (!czySposob(wDanych)) return "inne";
    return sciezka === "/two-factor/disable" && wDanych === "totp" ? "inne" : wDanych;
  }
  const zTrasy = sciezka ? LOGOWANIE[sciezka] : undefined;
  if (zTrasy) return zTrasy;
  if (sciezka && WYMIANA.has(sciezka) && czySposob(biezacej)) return biezacej;
  return "inne";
}

/** Najdłuższy wiek sesji (od logowania), z którym działa rola administratora: 12 godzin
 * (recenzja silnego logowania, R4: sesja Better Auth przesuwa się bez końca; ta sama wartość
 * co `STRONG_LOGIN_MAX_AGE_S` w API). */
export const SILNA_SESJA_MAKS_S = 12 * 3600;

export function silne(sposob: unknown): boolean {
  return czySposob(sposob) && SILNE.has(sposob);
}
