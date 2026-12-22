import type { Metadata } from "next";

/** Indeksowanie panelu przez wyszukiwarki według zmiennej serwera `GOATCASH_INDEXING`
 * (uzgodnienie rozmów produktu 07 i 10, 21.12.2026): tylko dokładnie `allow` włącza
 * indeksowanie (produkcja przy GA); brak zmiennej i każda inna wartość = `noindex, nofollow`,
 * więc staging i beta zostają jak od audytu 19.12.2026 (decyzja S46). Nagłówek `X-Robots-Tag`
 * w Caddy prowadzi rozmowa 10 osobno. */
export function robotyIndeksowania(wartosc: string | undefined): Metadata["robots"] {
  return wartosc === "allow" ? { index: true, follow: true } : { index: false, follow: false };
}
