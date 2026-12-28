import { Tabela } from "@/components/kino/Tabela";
import { chwila } from "@/lib/biurko";
import {
  godziny,
  NAZWY_SWIATEL,
  nazwaStanu,
  podsumowaniePogody,
  SWIATLA,
  zdaniePogody,
} from "@/lib/dziennik";
import { czas, liczba, procent } from "@/lib/format";
import type { BrainDesk } from "@/lib/typy";

// Stan systemu i pogoda rynkowa (E21b, BA8, część 4; docs/mozg-ai/zespol-i-ekran.md).

export function Swiatla({ swiatla }: { swiatla: BrainDesk["lights"] }) {
  if (swiatla.length === 0) return null;
  const zle = swiatla.filter((s) => s.state !== "ok").length;
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-swiatla">
      <h2 id="biurko-swiatla" className="kino-h3">
        Stan systemu
      </h2>
      <p>
        {zle === 0
          ? "Wszystko, czego mózg potrzebuje do decyzji, jest w porządku."
          : "Nie wszystko jest w porządku. Szczegóły przy każdej części."}
      </p>
      <ul className="stos-maly" data-testid="biurko-swiatla-lista">
        {swiatla.map((s) => (
          <li key={s.name} data-swiatlo={s.name} data-stan={s.state}>
            <strong>{NAZWY_SWIATEL[s.name]}</strong>{" "}
            <span className={SWIATLA[s.state].klasa}>{SWIATLA[s.state].slowo}</span> {s.text}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PogodaRynkowa({ b, strefa }: { b: BrainDesk; strefa: string }) {
  const { history } = b.weather;
  const swiatlo = b.lights.find((s) => s.name === "regime");
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-pogoda">
      <h2 id="biurko-pogoda" className="kino-h3">
        Pogoda rynkowa
      </h2>
      <p data-testid="biurko-pogoda-zdanie">{zdaniePogody(b.weather, swiatlo, strefa)}</p>
      {history.length === 0 ? null : (
        <>
          <p className="drugorzedny">
            Ostatnie 7 dni:{" "}
            {podsumowaniePogody(history)
              .map((p) => `${p.stan} ${procent(p.udzial, 0)} czasu`)
              .join(", ")}
            . Mózg nazywa stan rynku raz na godzinę.
          </p>
          <details>
            <summary>Historia stanów rynku ({history.length})</summary>
            {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
            <section className="przewijanie" tabIndex={0} aria-label="Stany rynku, przewijane">
              <Tabela data-testid="biurko-pogoda-tabela">
                <thead>
                  <tr>
                    <th scope="col">Stan rynku</th>
                    <th scope="col">Od</th>
                    <th scope="col">Do</th>
                    <th scope="col">Godziny</th>
                  </tr>
                </thead>
                <tbody>
                  {[...history].reverse().map((o) => (
                    <tr key={o.from_ms}>
                      <th scope="row">{nazwaStanu(o.name)}</th>
                      <td>{czas(chwila(o.from_ms), strefa)}</td>
                      <td>{o.to_ms === b.now_ms ? "teraz" : czas(chwila(o.to_ms), strefa)}</td>
                      <td className="liczby">{liczba(godziny(o), 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            </section>
          </details>
        </>
      )}
    </section>
  );
}
