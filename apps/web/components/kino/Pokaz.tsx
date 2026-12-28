"use client";

import { useState } from "react";
import { STRATEGIE } from "../strategie";
import { Ikona } from "./Ikona";

// Podgląd bez uruchamiania testu czy wysyłania wiadomości z konta.
const pokazy = {
  laboratorium: {
    ikona: "laboratorium",
    tytul: "Wybór strategii",
    kroki: STRATEGIE,
  },
  stacja: {
    ikona: "metody",
    tytul: "Jak sprawdzamy prognozy",
    kroki: [
      {
        nazwa: "Prognoza na 24 h",
        opis: "Model podaje szansę wzrostu ceny. Później można sprawdzić tę prognozę na tle innych.",
      },
      {
        nazwa: "Rzeczywista cena",
        opis: "Po upływie doby sprawdzamy, czy cena wzrosła od chwili prognozy.",
      },
      {
        nazwa: "Porównanie z punktem odniesienia",
        opis: "W tabeli trafności zobaczysz, jak model wypada na tle zwykłej częstości wzrostów.",
      },
    ],
  },
  rozmowa: {
    ikona: "zapytaj",
    tytul: "Przykładowe pytania",
    kroki: [
      {
        nazwa: "Jak wygląda ocena BTC?",
        opis: "Na stronie BTC znajdziesz ocenę słowami i dowody, na których się opiera.",
      },
      {
        nazwa: "Jak duże jest ryzyko?",
        opis: "Na stronie aktywa możesz zestawić ryzyko z zakresem możliwych cen za dobę.",
      },
      {
        nazwa: "Które modele się zgadzają?",
        opis: "W sekcji „Co mówią agenci” możesz porównać wyniki poszczególnych modeli.",
      },
    ],
  },
} as const;
export function Pokaz({ typ }: { typ: keyof typeof pokazy }) {
  const { ikona, tytul, kroki } = pokazy[typ];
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
