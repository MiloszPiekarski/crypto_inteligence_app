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
    strategie: STRATEGIE_FORMULARZA.map((id, i) => ({
      id,
      nazwa: s.start.pokazy.laboratorium.kroki[i]?.nazwa ?? l.nazwyStrategii[id],
      opis: s.start.pokazy.laboratorium.kroki[i]?.opis ?? "",
    })),
    komunikat: s.aktywo.komunikat,
    ladowanie: s.stany.ladowanie,
  };
}
