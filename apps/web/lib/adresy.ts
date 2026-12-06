/** Identyfikator aktywa w adresie strony: UUID z API (`/aktywa/<uuid>`). Wspólny dla strony
 * aktywa i `proxy.ts`, który adres bez UUID kieruje do 404 przed strumieniowaniem
 * (drugi audyt E12b, U14). */
export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const ADRES_AKTYWA = /^\/aktywa\/([^/]+)\/?$/;

/** Adres strony aktywa z identyfikatorem, który nie jest UUID (np. `/aktywa/abc`). */
export function zlyAdresAktywa(sciezka: string): boolean {
  const m = ADRES_AKTYWA.exec(sciezka);
  return m !== null && !UUID.test(decodeURIComponent(m[1] ?? ""));
}

/** Ścieżka bez trasy w aplikacji: Next.js odpowiada na nią stroną 404 z kodem 404. */
export const BEZ_TRASY = "/nie-ma-takiej-strony";
