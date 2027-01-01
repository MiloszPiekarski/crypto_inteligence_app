/**
 * Stacja kalibracji (wizja „Grań”): przyrząd zamiast wyścigu kóz. Każdy agent ma tor ze
 * skalą; środek toru to punkt odniesienia (prosta częstość wzrostów z historii), a odczyt
 * agenta to igła na pozycji jego przewagi Briera. Te same dane i ta sama skala co
 * `lib/przewaga.ts` (`zakresToru`, `opisPrzewagi`): igłę rysują cząstki sceny, bez WebGL znacznik
 * z CSS. Wartości są w tekście przy każdym torze, więc igła jest tylko obrazem.
 */

import { type JezykFormatu, procent } from "@/lib/format";
import type { WierszMetod } from "@/lib/metody";
import { agentN, type NapisyEtykiet, wstaw } from "@/lib/napisy";
import { opisPrzewagi, przewagaPoLudzku, zakresToru } from "@/lib/przewaga";
import pl from "@/messages/pl.json";

/** Napisy przyrządu i odczytu przewagi w języku interfejsu (E12, EN część 4). */
export type NapisyPrzyrzadu = Pick<(typeof pl)["metody"], "przyrzad" | "przewaga"> & {
  etykiety: NapisyEtykiet;
};

export function PrzyrzadStacji({
  wiersze,
  napisy: n = { ...pl.metody, etykiety: pl.etykiety },
  jezyk: jf = "pl",
}: {
  wiersze: WierszMetod[];
  napisy?: NapisyPrzyrzadu;
  jezyk?: JezykFormatu;
}) {
  const t = n.przyrzad;
  const agenci = wiersze.filter((w) => !w.odniesienie);
  const zakres = zakresToru(agenci.flatMap((w) => (w.przewaga === null ? [] : [w.przewaga])));
  return (
    <figure className="stacja" data-testid="przyrzad-stacji">
      <figcaption className="stos-maly">
        <h2 className="kino-h3">{t.tytul}</h2>
        <p className="kino-drugorzedny">{t.opis}</p>
      </figcaption>
      <ol className="stacja__tory">
        {agenci.map((w) => {
          const pozycja = w.przewaga === null ? null : 50 + (w.przewaga / zakres) * 50;
          const lepszy = w.przewaga !== null && w.przewaga > 0;
          return (
            <li key={w.nazwa} className="stacja__tor">
              <span className="stacja__nazwa">{agentN(n.etykiety, w.nazwa)}</span>
              <span className="stacja__pas" aria-hidden="true">
                {pozycja === null ? (
                  <span className="stacja__brak">{t.brakOdczytu}</span>
                ) : (
                  <span
                    className={`stacja__igla${lepszy ? " stacja__igla--lepsza" : ""}`}
                    style={{ ["--x" as string]: `${pozycja}%` }}
                  />
                )}
              </span>
              <span className={`stacja__wynik liczby${lepszy ? " stacja__wynik--lepszy" : ""}`}>
                {w.przewaga === null
                  ? w.blok
                    ? t.bezOceny
                    : wstaw(t.zaMalo, { n: String(w.n), minimum: String(w.minimum) })
                  : przewagaPoLudzku(w.przewaga, n.przewaga, jf)}
                {w.przewaga === null ? null : (
                  <span className="tylko-czytnik">
                    {" "}
                    ({opisPrzewagi(w.przewaga, n.przewaga, jf)})
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="stacja__skala" aria-hidden="true">
        <span>{wstaw(t.gorzej, { ile: procent(zakres, 0, jf) })}</span>
        <span>{t.zgadywanie}</span>
        <span>{wstaw(t.lepiej, { ile: procent(zakres, 0, jf) })}</span>
      </p>
    </figure>
  );
}
