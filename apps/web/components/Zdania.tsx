import type { ReactNode } from "react";

/** Tekst pozostaje identyczny. Podziały i wyróżnienia liczb nie służą do obliczeń. */
export function Zdania({ tekst }: { tekst: string }) {
  let od = 0;
  return (
    <span className="zdania">
      {tekst.split(/(?<=[.!?])(?=[ \t]+[A-ZĄĆĘŁŃÓŚŹŻ])|(?<=\n)(?=\S)/u).map((zdanie) => {
        od += zdanie.length;
        const czesci: ReactNode[] = [];
        let poczatek = 0;
        for (const wynik of zdanie.matchAll(/[+−-]?\d+(?:[,.]\d+)?%/gu)) {
          czesci.push(zdanie.slice(poczatek, wynik.index), <b key={wynik.index}>{wynik[0]}</b>);
          poczatek = wynik.index + wynik[0].length;
        }
        return (
          <span key={od}>
            {czesci}
            {zdanie.slice(poczatek)}
          </span>
        );
      })}
    </span>
  );
}
