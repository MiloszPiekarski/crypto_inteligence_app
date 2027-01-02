/** Tryb panelu (E12-2, persona quant): zwykły domyślnie, zaawansowany tylko z jawnego wyboru
 * przełącznikiem na stronie aktywa (decyzja asystenta w docs/produkt/stan/07.md, pkt 19).
 * Tryb w ciasteczku, serwer renderuje panel „Surowe liczby” od razu w wybranym trybie (bez
 * mignięcia), a przełącznik działa bez JavaScriptu w przeglądarce (wzór: lib/motyw.ts). */
export const TRYBY = ["zwykly", "zaawansowany"] as const;
export type Tryb = (typeof TRYBY)[number];
export const DOMYSLNY_TRYB: Tryb = "zwykly";
export const CIASTECZKO_TRYBU = "tryb";
/** Rok: wybór trybu przeżywa zamknięcie przeglądarki (jak motyw i język). */
export const WAZNOSC_TRYBU_S = 365 * 24 * 3600;
/** Kotwica panelu trybu zaawansowanego: po zmianie trybu przeglądarka wraca do tego panelu,
 * a nie na górę długiej strony aktywa. Stała w kodzie, nie z żądania. */
export const KOTWICA_TRYBU = "tryb-zaawansowany";

/** Tryb z wartości ciasteczka; wszystko poza dokładnie `zaawansowany` daje zwykły. */
export function trybZCiasteczka(wartosc: string | undefined): Tryb {
  return wartosc === "zaawansowany" ? "zaawansowany" : DOMYSLNY_TRYB;
}
