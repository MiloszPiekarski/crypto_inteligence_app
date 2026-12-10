import { agent, czyOdniesienie } from "@/lib/etykiety";
import { liczba, szansa } from "@/lib/format";
import type { Assessment, Evidence } from "@/lib/typy";

/** Zakres osi: symetryczny wokół 50%, co najmniej ±10 pkt proc., zaokrąglony do 10. */
export function zakresLiny(wartosci: number[]): number {
  const odchylenie = Math.max(0, ...wartosci.map((p) => Math.abs(p - 0.5)));
  return Math.min(0.5, Math.max(0.1, Math.ceil(odchylenie * 10 - 1e-9) / 10));
}

/** Poziomy znaczników nad osią: znacznik trafia na najniższy poziom, na którym poprzedni jest
 * dalej niż `odstep` (w % szerokości osi), więc bliskie wartości nie zasłaniają się
 * (audyt E12b, nr 10). `pozycje` rosnąco. */
export function poziomyPodpisow(pozycje: number[], odstep = 18, maks = 7): number[] {
  const ostatnie: number[] = [];
  return pozycje.map((x) => {
    let poziom = ostatnie.findIndex((p) => x - p >= odstep);
    if (poziom === -1)
      poziom = ostatnie.length < maks ? ostatnie.length : ostatnie.indexOf(Math.min(...ostatnie));
    ostatnie[poziom] = x;
    return poziom;
  });
}

/**
 * Zgodność modeli: szanse wzrostu agentów na jednej osi (poprawki interfejsu 10.12.2026,
 * punkt 7). Na osi tylko znaczniki z numerem, a nazwy i liczby w legendzie obok, więc
 * podpisy nigdy na siebie nie nachodzą (test geometryczny w `e2e/lina.spec.ts`). Złoty pas to
 * rozrzut agentów (bez punktów odniesienia), złoty romb to ocena łączna.
 */
export function LinaAgentow({ dowody, ocena }: { dowody: Evidence[]; ocena: Assessment | null }) {
  const zKierunkiem = dowody.filter((d) => d.status === "active" && d.p_up !== null);
  if (zKierunkiem.length === 0) return null;
  const wartosci = zKierunkiem.map((d) => d.p_up as number);
  const laczna = ocena?.p_up ?? null;
  const zakres = zakresLiny(laczna === null ? wartosci : [...wartosci, laczna]);
  const procentOsi = (p: number) => ((p - (0.5 - zakres)) / (2 * zakres)) * 100;
  const pozycja = (p: number) => `${procentOsi(p)}%`;
  const agenci = zKierunkiem.filter((d) => !czyOdniesienie(d.agent.name));
  const min = Math.min(...agenci.map((d) => d.p_up as number));
  const maks = Math.max(...agenci.map((d) => d.p_up as number));
  const posortowani = [...zKierunkiem].sort((a, b) => (a.p_up as number) - (b.p_up as number));
  // znaczniki 22 px; na telefonie oś ma ok. 260 px, więc bliżej niż 9% osi idą piętro wyżej;
  // pięter tyle, ilu agentów (każdy może dostać własne, bez nakładania)
  const poziomy = poziomyPodpisow(
    posortowani.map((d) => procentOsi(d.p_up as number)),
    9,
    posortowani.length,
  );
  return (
    <figure className="lina" data-testid="lina-agentow">
      <figcaption className="stos-maly">
        <p className="gran__tytul">Czy modele się zgadzają? Szansa wzrostu w 24 h</p>
        <p className="gran__opis">
          Każdy numer na osi to jeden model; nazwy i liczby są w legendzie. Im dalej od siebie
          stoją, tym bardziej modele się różnią. Złoty romb to ocena łączna.
        </p>
      </figcaption>
      <div className="lina__uklad">
        <div className="lina__tor" aria-hidden="true">
          <div className="lina__os" />
          <div className="lina__polowa" />
          {agenci.length > 1 ? (
            <div
              className="lina__rozrzut"
              style={{ left: pozycja(min), width: `calc(${pozycja(maks)} - ${pozycja(min)})` }}
            />
          ) : null}
          {posortowani.map((d, i) => (
            <div
              key={d.agent.name}
              className={`lina__agent${czyOdniesienie(d.agent.name) ? " lina__agent--odniesienie" : ""}`}
              style={{
                left: pozycja(d.p_up as number),
                ["--i" as string]: i,
                ["--poziom" as string]: poziomy[i] ?? 0,
              }}
            >
              <span className="lina__kropka">{i + 1}</span>
            </div>
          ))}
          {laczna !== null ? (
            <div className="lina__laczna" style={{ left: pozycja(laczna) }}>
              <span className="lina__laczna-znak" />
            </div>
          ) : null}
          <span className="lina__skala lina__skala--lewa">{szansa(0.5 - zakres)}</span>
          <span className="lina__skala lina__skala--srodek">50%</span>
          <span className="lina__skala lina__skala--prawa">{szansa(0.5 + zakres)}</span>
        </div>
        <ol className="lina__legenda" data-testid="lina-legenda">
          {posortowani.map((d, i) => (
            <li
              key={d.agent.name}
              className={czyOdniesienie(d.agent.name) ? "lina__pozycja--odniesienie" : undefined}
            >
              <span className="lina__numer" aria-hidden="true">
                {i + 1}
              </span>
              <span>
                {agent(d.agent.name)}: szansa wzrostu {szansa(d.p_up as number)}
              </span>
            </li>
          ))}
          {laczna !== null ? (
            <li className="lina__pozycja--laczna">
              <span className="lina__numer lina__numer--laczna" aria-hidden="true">
                ◆
              </span>
              <span>Ocena łączna: {szansa(laczna)}</span>
            </li>
          ) : null}
        </ol>
      </div>
      {ocena?.disagreement ? (
        <details className="szczegoly-zaawansowane">
          <summary>Szczegóły dla zaawansowanych</summary>
          <p className="drugorzedny">
            Rozrzut ocen (odchylenie standardowe szans agentów):{" "}
            <span className="liczby">{liczba(ocena.disagreement.spread * 100, 1)}</span> pkt proc.
            Punkty odniesienia (stałe 50% i częstość z historii) są na osi dla porównania, ale nie
            są liczone do złotego pasa.
          </p>
        </details>
      ) : null}
    </figure>
  );
}
