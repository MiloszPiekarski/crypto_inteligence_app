import type { NapisyLaboratorium } from "@/lib/napisy";
import type pl from "@/messages/pl.json";

// Osobny plik, bo lib/napisy.ts importują komponenty klienckie każdej strony (budżet JS G12p3):
// tu tylko strona Laboratorium na serwerze i testy.

/** Kolejność opcji strategii w formularzu (= podgląd Laboratorium na starcie, `STRATEGIE`). */
export const STRATEGIE_FORMULARZA = ["buy_and_hold", "ema_cross", "assessment_threshold"] as const;

export function napisyLaboratorium(
  s: Pick<typeof pl, "laboratorium" | "start" | "aktywo" | "stany">,
): NapisyLaboratorium {
  const l = s.laboratorium;
  return {
    nazwyStrategii: l.nazwyStrategii,
    formularz: l.formularz,
    wyniki: l.wyniki,
    stol: l.stol,
    papierowe: l.papierowe,
    generator: l.generator,
    przeszlosc: l.przeszlosc,
    // krok podglądu dobierany po `id`, nie po pozycji: zmiana kolejności w słowniku nie
    // pomyli etykiet (uwaga N4 recenzji E12-en-laboratorium)
    strategie: STRATEGIE_FORMULARZA.map((id) => {
      const krok = s.start.pokazy.laboratorium.kroki.find((k) => k.id === id);
      return { id, nazwa: krok?.nazwa ?? l.nazwyStrategii[id], opis: krok?.opis ?? "" };
    }),
    komunikat: s.aktywo.komunikat,
    ladowanie: s.stany.ladowanie,
  };
}
