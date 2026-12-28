/**
 * Zdania o stanie rynku, w którym test nie potwierdził wykresu przyszłości (S27e). Osobny plik,
 * bo używa ich tylko `WykresPrzyszlosci` na stronie aktywa, a `lib/sygnaly.ts` trafia do JS
 * pierwszego wczytania strony startowej (budżet G12p3, `e2e/kino-zasoby.spec.ts`).
 */
import { rezim } from "@/lib/etykiety";
import { liczba, procent } from "@/lib/format";
import type { FutureChart } from "@/lib/typy";

/**
 * S27e (decyzja S47): stan rynku, w którym test nie potwierdził pasma 90% albo szans dotknięcia
 * (etykiety stanu z walk-forward i z produkcji). `null`: liczby potwierdzone albo brak oceny
 * (API bez czytnika analiz). `pasmo`: tekst zamiast „90%” (null: zostaje pasmo ogólne, gdy stan
 * nieznany albo wykres bez kalibracji); `polowa`: czy pokazać pasmo 50% (recenzja W5).
 */
export function stanNiepotwierdzony(
  f: FutureChart,
): { pasmo: string | null; szanse: string; polowa: boolean } | null {
  const r = f.regime_check;
  if (!r || r.reliable) return null;
  if (r.regime == null || r.coverage_90 == null || r.touch_max_abs_error == null) {
    // recenzja W4: brak świeżej oceny stanu rynku, a w części stanów szanse myliły się o > 3 pkt
    return {
      pasmo: null,
      szanse:
        "Nie znamy teraz stanu rynku (brak świeżej oceny), a w części stanów szanse dotknięcia " +
        "myliły się w teście o ponad 3 pkt proc., więc ich nie podajemy.",
      polowa: true,
    };
  }
  const nazwa = rezim(r.regime);
  return {
    // recenzja D4: pokrycie zmierzone dla pasma skalibrowanego, więc tylko przy kalibracji
    pasmo: f.recalibrated
      ? `w paśmie, które w obecnym stanie rynku (${nazwa}) obejmowało w teście ` +
        `${procent(r.coverage_90, 0)} przypadków (nie 90%)`
      : null,
    szanse:
      `W obecnym stanie rynku (${nazwa}) szanse dotknięcia myliły się w teście nawet o ` +
      `${liczba(100 * r.touch_max_abs_error, 1)} pkt proc.${r.days ? ` (${r.days} dni)` : ""}, ` +
      "więc ich nie podajemy.",
    polowa: false,
  };
}
