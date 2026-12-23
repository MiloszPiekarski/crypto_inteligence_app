/** Język interfejsu (E12-5): polski domyślnie, angielski z przełącznika w nagłówku sceny.
 * Język w ciasteczku (bez prefiksu w adresie), więc adresy zakładek i odnośniki innych rozmów
 * się nie zmieniają. Treści zakładek są tłumaczone stopniowo (stan: docs/gates/G12.md). */
export const JEZYKI = ["pl", "en"] as const;
export type Jezyk = (typeof JEZYKI)[number];
export const DOMYSLNY: Jezyk = "pl";
export const CIASTECZKO_JEZYKA = "jezyk";
/** Rok: wybór języka przeżywa zamknięcie przeglądarki. */
export const WAZNOSC_JEZYKA_S = 365 * 24 * 3600;

/** Język z wartości ciasteczka; wszystko poza dokładnie `en` daje polski. */
export function jezykZCiasteczka(wartosc: string | undefined): Jezyk {
  return wartosc === "en" ? "en" : DOMYSLNY;
}
