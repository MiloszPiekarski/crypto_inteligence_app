import { agent, czyOdniesienie } from "@/lib/etykiety";
import { liczba, szansa } from "@/lib/format";
import type { Assessment, Evidence } from "@/lib/typy";

/** Zakres osi: symetryczny wokół 50%, co najmniej ±10 pkt proc., zaokrąglony do 10. */
export function zakresLiny(wartosci: number[]): number {
  const odchylenie = Math.max(0, ...wartosci.map((p) => Math.abs(p - 0.5)));
  return Math.min(0.5, Math.max(0.1, Math.ceil(odchylenie * 10 - 1e-9) / 10));
}

/** Poziomy podpisów pod osią: podpis trafia na najniższy poziom, na którym poprzedni podpis
 * jest dalej niż `odstep` (w % szerokości osi); bliskie wartości nie nachodzą na siebie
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

/** „Przeciąganie liny”: szanse wzrostu poszczególnych agentów na jednej osi. Odległość
 * między skrajnymi agentami to niezgoda; złoty romb oznacza ocenę łączną. */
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
  const poziomy = poziomyPodpisow(posortowani.map((d) => procentOsi(d.p_up as number)));
  return (
    <figure className="lina" data-testid="lina-agentow">
      <figcaption className="stos-maly">
        <p className="gran__tytul">Zgodność agentów: szansa wzrostu w 24 h</p>
        <p className="gran__opis">
          Każdy znacznik to jeden agent. Im dalej od siebie stoją, tym większa niezgoda
          {ocena?.disagreement
            ? ` (odchylenie standardowe szans agentów: ${liczba(ocena.disagreement.spread * 100, 1)} pkt proc.)`
            : ""}
          . Złoty pas to zakres od najniższej do najwyższej szansy agentów (bez punktów
          odniesienia), złoty romb to ocena łączna.
        </p>
      </figcaption>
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
            <span className="lina__kropka" />
            <span className="lina__odnosnik" />
            <span className="lina__podpis">
              {agent(d.agent.name)} {szansa(d.p_up as number)}
            </span>
          </div>
        ))}
        {laczna !== null ? (
          <div className="lina__laczna" style={{ left: pozycja(laczna) }}>
            <span className="lina__laczna-podpis">ocena łączna {szansa(laczna)}</span>
            <span className="lina__laczna-znak" />
          </div>
        ) : null}
        <span className="lina__skala lina__skala--lewa">{szansa(0.5 - zakres)} (spadek)</span>
        <span className="lina__skala lina__skala--srodek">50%</span>
        <span className="lina__skala lina__skala--prawa">(wzrost) {szansa(0.5 + zakres)}</span>
      </div>
      <ul className="tylko-czytnik">
        {posortowani.map((d) => (
          <li key={d.agent.name}>
            {agent(d.agent.name)}: szansa wzrostu {szansa(d.p_up as number)}
          </li>
        ))}
        {laczna !== null ? <li>Ocena łączna: {szansa(laczna)}</li> : null}
      </ul>
    </figure>
  );
}
