import { STREFA_DOMYSLNA } from "@/lib/format";

/** Strefa czasu użytkownika (decyzja właściciela 08.12.2026: czasy w strefie przeglądarki,
 * z datą). Przeglądarka zapisuje swoją strefę IANA w ciasteczku `strefa`
 * (`components/Strefa.tsx`), serwer czyta je przy każdym renderze, więc HTML z serwera
 * i komponenty klienta pokazują ten sam czas. Bez ciasteczka (pierwsza wizyta, przeglądarka
 * bez JS): UTC z nazwą strefy. */
export const CIASTECZKO_STREFY = "strefa";

/** Strefa z ciasteczka tylko, jeśli to prawdziwa strefa IANA znana środowisku; inaczej UTC.
 * Ciasteczko ustawia klient, więc wartość jest niezaufana: krótka, tylko znaki nazw stref. */
export function poprawnaStrefa(wartosc: string | undefined | null): string {
  if (!wartosc || wartosc.length > 64 || !/^[A-Za-z][A-Za-z0-9_+\-/]*$/.test(wartosc)) {
    return STREFA_DOMYSLNA;
  }
  try {
    return new Intl.DateTimeFormat("pl-PL", { timeZone: wartosc }).resolvedOptions().timeZone;
  } catch {
    return STREFA_DOMYSLNA;
  }
}
