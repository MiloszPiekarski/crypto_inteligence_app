"use client";

import { useState } from "react";
import { Ikona } from "./Ikona";

// Podgląd bez uruchamiania testu czy wysyłania wiadomości z konta. Napisy (tytuł i kroki)
// w języku interfejsu daje strona startowa ze słownika `start.pokazy` (E12, EN część 3);
// kroki Laboratorium = STRATEGIE (components/strategie.ts, pilnuje lib/jezyk.test.ts).
const ikony = { laboratorium: "laboratorium", stacja: "metody", rozmowa: "zapytaj" } as const;

export type NapisyPokazu = { tytul: string; kroki: { nazwa: string; opis: string }[] };

export function Pokaz({ typ, napisy }: { typ: keyof typeof ikony; napisy: NapisyPokazu }) {
  const ikona = ikony[typ];
  const { tytul, kroki } = napisy;
  const [wybor, ustaw] = useState(typ === "laboratorium" ? 1 : 0);
  return (
    <div className={`pokaz pokaz--${typ}`}>
      <span>
        <Ikona nazwa={ikona} />
        {tytul}
      </span>
      {kroki.map((k, i) => (
        <button key={k.nazwa} type="button" aria-pressed={wybor === i} onClick={() => ustaw(i)}>
          <span aria-hidden="true">
            {typ === "rozmowa" ? "↗" : typ === "stacja" ? `0${i + 1}` : wybor === i ? "◉" : "○"}
          </span>
          {k.nazwa}
        </button>
      ))}
      <p aria-live="polite">{kroki[wybor]?.opis}</p>
    </div>
  );
}
