import { pobierzPrzeglad } from "@/lib/api";
import { godzinaUTC, koniecSwiecy } from "@/lib/format";
import { podsumowanie, wiersze } from "@/lib/przeglad";

/** Godzina końca ostatniej pełnej świecy z przeglądu (nagłówek sceny „Dane do …”) dla
 * zakładek bez własnych danych rynkowych (Zapytaj rynek, Konto); `null`, gdy przeglądu brak. */
export async function czasDanychSceny(teraz = new Date()): Promise<string | null> {
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const ostatnia = w.length > 0 ? podsumowanie(w).ostatniaSwieca : null;
  return ostatnia ? godzinaUTC(koniecSwiecy(ostatnia)) : null;
}
