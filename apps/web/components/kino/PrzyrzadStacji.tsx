/**
 * Stacja kalibracji (wizja „Grań”): przyrząd zamiast wyścigu kóz. Każdy agent ma tor ze
 * skalą; środek toru to punkt odniesienia (prosta częstość wzrostów z historii), a odczyt
 * agenta to igła na pozycji jego przewagi Briera. Te same dane i ta sama skala co
 * `lib/przewaga.ts` (`zakresToru`, `opisPrzewagi`): igłę rysują cząstki sceny, bez WebGL znacznik
 * z CSS. Wartości są w tekście przy każdym torze, więc igła jest tylko obrazem.
 */

import { agent } from "@/lib/etykiety";
import { procent } from "@/lib/format";
import type { WierszMetod } from "@/lib/metody";
import { opisPrzewagi, przewagaPoLudzku, zakresToru } from "@/lib/przewaga";

export function PrzyrzadStacji({ wiersze }: { wiersze: WierszMetod[] }) {
  const agenci = wiersze.filter((w) => !w.odniesienie);
  const zakres = zakresToru(agenci.flatMap((w) => (w.przewaga === null ? [] : [w.przewaga])));
  return (
    <figure className="stacja" data-testid="przyrzad-stacji">
      <figcaption className="stos-maly">
        <h2 className="kino-h3">Czy modele zgadują kierunek lepiej niż przypadek?</h2>
        <p className="kino-drugorzedny">
          Linia w środku każdego paska to „zgadywanie”: zawsze podawać, jak często cena rosła w
          przeszłości. Znacznik na prawo od linii: model trafia lepiej; na lewo: gorzej. Im dalej od
          linii, tym większa różnica.
        </p>
      </figcaption>
      <ol className="stacja__tory">
        {agenci.map((w) => {
          const pozycja = w.przewaga === null ? null : 50 + (w.przewaga / zakres) * 50;
          const lepszy = w.przewaga !== null && w.przewaga > 0;
          return (
            <li key={w.nazwa} className="stacja__tor">
              <span className="stacja__nazwa">{agent(w.nazwa)}</span>
              <span className="stacja__pas" aria-hidden="true">
                {pozycja === null ? (
                  <span className="stacja__brak">brak odczytu</span>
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
                    ? "bez oceny kierunku"
                    : `za mało prognoz (${w.n} z ${w.minimum})`
                  : przewagaPoLudzku(w.przewaga)}
                {w.przewaga === null ? null : (
                  <span className="tylko-czytnik"> ({opisPrzewagi(w.przewaga)})</span>
                )}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="stacja__skala" aria-hidden="true">
        <span>gorzej o {procent(zakres, 0)}</span>
        <span>zgadywanie</span>
        <span>lepiej o {procent(zakres, 0)}</span>
      </p>
    </figure>
  );
}
