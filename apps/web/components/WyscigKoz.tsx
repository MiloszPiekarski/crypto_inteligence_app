import { Koza } from "@/components/Koza";
import { agent } from "@/lib/etykiety";
import { procent } from "@/lib/format";
import type { WierszMetod } from "@/lib/metody";

/** Zakres toru: symetryczny wokół punktu odniesienia, co najmniej ±2%. */
export function zakresToru(przewagi: number[]): number {
  const maks = Math.max(0, ...przewagi.map(Math.abs));
  return Math.max(0.02, Math.ceil(maks * 100 - 1e-9) / 100);
}

/** Opis po zaokrągleniu do 0,1% (różnica względna Briera, jak w karcie agenta): różnica
 * mniejsza niż 0,05% to „tak samo”. */
export function opisPrzewagi(przewaga: number): string {
  const tekst = procent(Math.abs(przewaga), 1);
  if (tekst === "0,0%") return "tak samo jak punkt odniesienia";
  return przewaga > 0 ? `Brier niższy o ${tekst}` : `Brier wyższy o ${tekst}`;
}

/** „Wyścig z punktem odniesienia”: każda koza to agent; pozycja na torze to przewaga wyniku
 * Briera nad prostą częstością z historii. Na prawo od linii = lepiej niż punkt odniesienia. */
export function WyscigKoz({ wiersze }: { wiersze: WierszMetod[] }) {
  const agenci = wiersze.filter((w) => !w.odniesienie);
  const zakres = zakresToru(agenci.flatMap((w) => (w.przewaga === null ? [] : [w.przewaga])));
  return (
    <figure className="wyscig" data-testid="wyscig-koz">
      <figcaption className="stos-maly">
        <p className="gran__tytul">Wyścig z punktem odniesienia</p>
        <p className="gran__opis">
          Linia w środku to prosta częstość wzrostów z historii. Koza na prawo od linii: agent
          przewiduje kierunek lepiej niż ta częstość (niższy Brier); na lewo: gorzej. Agenci bez
          oceny kierunku albo bez wystarczającej liczby prognoz nie biorą udziału w wyścigu.
        </p>
      </figcaption>
      <ol className="wyscig__tory">
        {agenci.map((w, i) => {
          const pozycja = w.przewaga === null ? null : 50 + (w.przewaga / zakres) * 50;
          return (
            <li key={w.nazwa} className="wyscig__tor">
              <span className="wyscig__nazwa">{agent(w.nazwa)}</span>
              <span className="wyscig__pas">
                <span className="wyscig__linia" aria-hidden="true" />
                {pozycja === null ? (
                  // brak pozycji na skali (audyt E12b, nr 12): bez kozy, żeby lewy koniec toru
                  // nie sugerował wyniku „gorzej”
                  <span className="wyscig__nie-dotyczy" aria-hidden="true">
                    nie dotyczy
                  </span>
                ) : (
                  <span
                    className="wyscig__koza"
                    style={{ ["--x" as string]: `${pozycja}%`, ["--i" as string]: i }}
                    aria-hidden="true"
                  >
                    <Koza ruch="stoi" rozmiar={26} />
                  </span>
                )}
              </span>
              <span className="wyscig__wynik liczby">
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
      <p className="wyscig__skala" aria-hidden="true">
        <span>Brier wyższy o {procent(zakres, 0)}</span>
        <span>punkt odniesienia</span>
        <span>Brier niższy o {procent(zakres, 0)}</span>
      </p>
    </figure>
  );
}
