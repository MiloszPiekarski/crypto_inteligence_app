/**
 * Stacja kalibracji (wizja „Grań”): przyrząd zamiast wyścigu kóz. Każdy agent ma tor ze
 * skalą; środek toru to punkt odniesienia (prosta częstość wzrostów z historii), a odczyt
 * agenta to igła na pozycji jego przewagi Briera. Te same dane i ta sama skala co
 * `WyscigKoz` (`zakresToru`, `opisPrzewagi`): igłę rysują cząstki sceny, bez WebGL znacznik
 * z CSS. Wartości są w tekście przy każdym torze, więc igła jest tylko obrazem.
 */
import { opisPrzewagi, zakresToru } from "@/components/WyscigKoz";
import { agent } from "@/lib/etykiety";
import { procent } from "@/lib/format";
import type { WierszMetod } from "@/lib/metody";

export function PrzyrzadStacji({ wiersze }: { wiersze: WierszMetod[] }) {
  const agenci = wiersze.filter((w) => !w.odniesienie);
  const zakres = zakresToru(agenci.flatMap((w) => (w.przewaga === null ? [] : [w.przewaga])));
  return (
    <figure className="stacja" data-testid="przyrzad-stacji">
      <figcaption className="stos-maly">
        <h2 className="kino-h3">Odczyt względem punktu odniesienia</h2>
        <p className="kino-drugorzedny">
          Pionowa linia w środku każdego toru to prosta częstość wzrostów z historii. Igła na prawo
          od linii: agent przewiduje kierunek lepiej niż ta częstość (niższy Brier); na lewo:
          gorzej. Odległość igły od linii to wielkość różnicy. Agenci bez oceny kierunku albo bez
          wystarczającej liczby prognoz nie mają odczytu.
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
                    : `za mało prognoz (${w.n}/${w.minimum})`
                  : opisPrzewagi(w.przewaga)}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="stacja__skala" aria-hidden="true">
        <span>Brier wyższy o {procent(zakres, 0)}</span>
        <span>punkt odniesienia</span>
        <span>Brier niższy o {procent(zakres, 0)}</span>
      </p>
    </figure>
  );
}
