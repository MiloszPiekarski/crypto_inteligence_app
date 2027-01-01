import { type JezykFormatu, procent } from "@/lib/format";
import { wstaw } from "@/lib/napisy";
import pl from "@/messages/pl.json";

/** Szablony odczytu w języku interfejsu (E12, EN część 4); domyślnie polskie. Moduł tylko dla
 * komponentów serwerowych. */
export type NapisyPrzewagi = (typeof pl)["metody"]["przewaga"];

/** Zakres toru przyrządu Stacji kalibracji: symetryczny wokół punktu odniesienia, co najmniej
 * ±2%. */
export function zakresToru(przewagi: number[]): number {
  const maks = Math.max(0, ...przewagi.map(Math.abs));
  return Math.max(0.02, Math.ceil(maks * 100 - 1e-9) / 100);
}

/** Ten sam odczyt prostym językiem (przyrząd na stronie „Trafność modeli”, poprawki interfejsu
 * 10.12.2026, pkt 9): „trafniej o 2,1% niż zgadywanie”, „tak samo jak zgadywanie”. Szczegół
 * techniczny (Brier) zostaje w `opisPrzewagi`. */
export function przewagaPoLudzku(
  przewaga: number,
  t: NapisyPrzewagi = pl.metody.przewaga,
  jf: JezykFormatu = "pl",
): string {
  const ile = procent(Math.abs(przewaga), 1, jf);
  if (ile === procent(0, 1, jf)) return t.tak;
  return wstaw(przewaga > 0 ? t.lepiej : t.gorzej, { ile });
}

/** Opis po zaokrągleniu do 0,1% (różnica względna Briera, jak w karcie agenta): różnica
 * mniejsza niż 0,05% to „tak samo”. */
export function opisPrzewagi(
  przewaga: number,
  t: NapisyPrzewagi = pl.metody.przewaga,
  jf: JezykFormatu = "pl",
): string {
  const ile = procent(Math.abs(przewaga), 1, jf);
  if (ile === procent(0, 1, jf)) return t.opisTak;
  return wstaw(przewaga > 0 ? t.opisNizszy : t.opisWyzszy, { ile });
}
