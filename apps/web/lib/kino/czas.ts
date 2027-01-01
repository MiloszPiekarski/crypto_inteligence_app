import { pobierzPrzeglad } from "@/lib/api";
import { czas, type JezykFormatu, koniecSwiecy } from "@/lib/format";
import { podsumowanie, wiersze } from "@/lib/przeglad";

/** Nagłówek sceny „Dane do …”: koniec ostatniej pełnej świecy z datą, w strefie użytkownika
 * („08.12.2026, 13:00 CET”; decyzja właściciela 08.12.2026, wcześniej sama godzina UTC). */
export function czasDanych(
  ostatniaSwieca: string | null,
  strefa: string,
  jf: JezykFormatu = "pl",
): string | null {
  return ostatniaSwieca ? czas(koniecSwiecy(ostatniaSwieca), strefa, jf) : null;
}

/** Czas danych sceny z przeglądu rynku dla zakładek bez własnych danych rynkowych (Zapytaj
 * rynek, Konto); `null`, gdy przeglądu brak. */
export async function czasDanychSceny(
  strefa: string,
  teraz = new Date(),
  jf: JezykFormatu = "pl",
): Promise<string | null> {
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  return czasDanych(w.length > 0 ? podsumowanie(w).ostatniaSwieca : null, strefa, jf);
}
