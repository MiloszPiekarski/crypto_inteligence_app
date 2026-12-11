import { procent } from "@/lib/format";

/** Zakres toru przyrządu Stacji kalibracji: symetryczny wokół punktu odniesienia, co najmniej
 * ±2%. */
export function zakresToru(przewagi: number[]): number {
  const maks = Math.max(0, ...przewagi.map(Math.abs));
  return Math.max(0.02, Math.ceil(maks * 100 - 1e-9) / 100);
}

/** Ten sam odczyt prostym językiem (przyrząd na stronie „Trafność modeli”, poprawki interfejsu
 * 10.12.2026, pkt 9): „trafniej o 2,1% niż zgadywanie”, „tak samo jak zgadywanie”. Szczegół
 * techniczny (Brier) zostaje w `opisPrzewagi`. */
export function przewagaPoLudzku(przewaga: number): string {
  const tekst = procent(Math.abs(przewaga), 1);
  if (tekst === "0,0%") return "tak samo jak zgadywanie";
  return przewaga > 0
    ? `trafniej o ${tekst} niż zgadywanie`
    : `mniej trafnie o ${tekst} niż zgadywanie`;
}

/** Opis po zaokrągleniu do 0,1% (różnica względna Briera, jak w karcie agenta): różnica
 * mniejsza niż 0,05% to „tak samo”. */
export function opisPrzewagi(przewaga: number): string {
  const tekst = procent(Math.abs(przewaga), 1);
  if (tekst === "0,0%") return "tak samo jak punkt odniesienia";
  return przewaga > 0 ? `Brier niższy o ${tekst}` : `Brier wyższy o ${tekst}`;
}
