/** Tryb kolorów (E12-6): ciemny domyślnie, jasny tylko z jawnego wyboru przełącznikiem
 * w nagłówku sceny (decyzja asystenta w docs/produkt/stan/07.md). Tryb w ciasteczku, serwer
 * ustawia `data-motyw` na <html> przy renderowaniu, więc strona od pierwszego piksela ma
 * właściwe kolory (bez mignięcia) i przełącznik działa bez JavaScriptu w przeglądarce. */
export const MOTYWY = ["ciemny", "jasny"] as const;
export type Motyw = (typeof MOTYWY)[number];
export const DOMYSLNY_MOTYW: Motyw = "ciemny";
export const CIASTECZKO_MOTYWU = "motyw";
/** Rok: wybór trybu przeżywa zamknięcie przeglądarki (jak język). */
export const WAZNOSC_MOTYWU_S = 365 * 24 * 3600;
/** Barwa paska przeglądarki (`theme-color`) = tło sceny w danym trybie (tokeny `kino.tlo`
 * i `kino-jasny.tlo`). */
export const BARWA_PASKA: Record<Motyw, string> = { ciemny: "#04060B", jasny: "#F4F1EA" };

/** Tryb z wartości ciasteczka; wszystko poza dokładnie `jasny` daje ciemny. */
export function motywZCiasteczka(wartosc: string | undefined): Motyw {
  return wartosc === "jasny" ? "jasny" : DOMYSLNY_MOTYW;
}

/** Adres powrotu po zmianie trybu: ścieżka z nagłówka Referer tego samego hosta, inaczej
 * strona startowa (bez otwartego przekierowania na obcy adres). */
export function adresPowrotu(referer: string | null, host: string | null): string {
  if (!referer || !host) return "/";
  try {
    const u = new URL(referer);
    if (u.host !== host) return "/";
    const sciezka = `${u.pathname}${u.search}`;
    return sciezka.startsWith("/") && !sciezka.startsWith("//") ? sciezka : "/";
  } catch {
    return "/";
  }
}
