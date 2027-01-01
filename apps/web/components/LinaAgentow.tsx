import { czyOdniesienie } from "@/lib/etykiety";
import { type JezykFormatu, liczba, szansa } from "@/lib/format";
import { agentN, type NapisyAktywa, type NapisyEtykiet, wstaw } from "@/lib/napisy";
import { szansaAgentaDoPokazania, szansaDoPokazania } from "@/lib/sygnaly";
import type { Assessment, Evidence } from "@/lib/typy";
import pl from "@/messages/pl.json";

/** Zakres osi: symetryczny wokół 50%, co najmniej ±10 pkt proc., zaokrąglony do 10. */
export function zakresLiny(wartosci: number[]): number {
  const odchylenie = Math.max(0, ...wartosci.map((p) => Math.abs(p - 0.5)));
  return Math.min(0.5, Math.max(0.1, Math.ceil(odchylenie * 10 - 1e-9) / 10));
}

/**
 * Zgodność modeli: szanse wzrostu agentów (poprawki interfejsu 10.12.2026, punkt 7).
 * Uwaga właściciela 11.12.2026 (telefon: „dalej źle się to czyta”): zamiast numerów na jednej
 * osi i legendy obok każdy model ma własny wiersz: nazwa, tor z kropką w miejscu jego szansy
 * i liczba. Wszystkie tory mają tę samą skalę i wspólną linię 50%, więc rozrzut widać od razu,
 * a podpisy nie mogą na siebie nachodzić (test geometryczny w `e2e/lina.spec.ts`). Ostatni
 * wiersz to ocena łączna: złoty romb, a złoty pas to rozrzut agentów (bez punktów odniesienia).
 * Decyzja S21 (14.12.2026, ADR-0011 pkt 2): na linie trafiają tylko szanse co najmniej 60%
 * w którąś stronę; modele bliżej 50% są wymienione jako „brak przewagi”, bez liczby i kropki.
 */
export function LinaAgentow({
  dowody,
  ocena,
  napisy: n = pl.aktywo.lina,
  etykiety: e = pl.etykiety,
  jezyk: jf = "pl",
}: {
  dowody: Evidence[];
  ocena: Assessment | null;
  napisy?: NapisyAktywa["lina"];
  etykiety?: NapisyEtykiet;
  jezyk?: JezykFormatu;
}) {
  const agent = (nazwa: string) => agentN(e, nazwa);
  const aktywne = dowody.filter((d) => d.status === "active" && d.p_up !== null);
  if (aktywne.length === 0) return null;
  // recenzja S26, B1: kropka i liczba tylko dla agenta z potwierdzoną przewagą (dziś żaden)
  const zKierunkiem = aktywne.filter((d) => szansaAgentaDoPokazania(d.agent.name, d.p_up));
  const bezPrzewagi = aktywne.filter((d) => !szansaAgentaDoPokazania(d.agent.name, d.p_up));
  // ocena łączna z liczbą tylko przy werdykcie strony (reguła awaryjna z częstością: bez liczby)
  const zeStrona = ocena?.direction === "up" || ocena?.direction === "down";
  const laczna = zeStrona && szansaDoPokazania(ocena?.p_up) ? (ocena?.p_up as number) : null;
  if (zKierunkiem.length === 0 && laczna === null) {
    return (
      <figure className="lina" data-testid="lina-agentow">
        <figcaption className="stos-maly">
          <p className="gran__tytul">{n.tytulBez}</p>
          <p className="gran__opis" data-testid="lina-bez-przewagi">
            {n.zadenModel}
          </p>
        </figcaption>
      </figure>
    );
  }
  const wartosci = zKierunkiem.map((d) => d.p_up as number);
  const zakres = zakresLiny(laczna === null ? wartosci : [...wartosci, laczna]);
  const procentOsi = (p: number) => ((p - (0.5 - zakres)) / (2 * zakres)) * 100;
  const pozycja = (p: number) => `${procentOsi(p)}%`;
  const agenci = zKierunkiem.filter((d) => !czyOdniesienie(d.agent.name));
  const min = Math.min(...agenci.map((d) => d.p_up as number));
  const nazwyBez = bezPrzewagi.map((d) => agent(d.agent.name)).join(", ");
  const maks = Math.max(...agenci.map((d) => d.p_up as number));
  // najpierw agenci od najniższej szansy, potem punkty odniesienia
  const wgSzansy = (a: Evidence, b: Evidence) => (a.p_up as number) - (b.p_up as number);
  const posortowani = [
    ...agenci.sort(wgSzansy),
    ...zKierunkiem.filter((d) => czyOdniesienie(d.agent.name)).sort(wgSzansy),
  ];
  return (
    <figure className="lina" data-testid="lina-agentow">
      <figcaption className="stos-maly">
        <p className="gran__tytul">{n.tytul}</p>
        <p className="gran__opis">{n.opis}</p>
      </figcaption>
      <ol className="lina__wiersze" data-testid="lina-legenda">
        {posortowani.map((d, i) => (
          <li
            key={d.agent.name}
            className={`lina__wiersz${czyOdniesienie(d.agent.name) ? " lina__wiersz--odniesienie" : ""}`}
          >
            <span className="lina__nazwa">{agent(d.agent.name)}</span>
            <span className="tylko-czytnik">{n.szansaCzytnik} </span>
            <span className="lina__tor" aria-hidden="true">
              <span
                className="lina__kropka"
                style={{ left: pozycja(d.p_up as number), ["--i" as string]: i }}
              />
            </span>
            <span className="lina__wartosc liczby">{szansa(d.p_up as number, jf)}</span>
          </li>
        ))}
        {laczna !== null ? (
          <li className="lina__wiersz lina__wiersz--laczna">
            <span className="lina__nazwa">{n.laczna}</span>
            <span className="tylko-czytnik">: </span>
            <span className="lina__tor" aria-hidden="true">
              {/* pas rozrzutu tylko, gdy żaden agent nie jest ukryty (S21, recenzja D9):
                  z części agentów pokazywałby mniejszą niezgodę niż prawdziwa */}
              {agenci.length > 1 && !bezPrzewagi.some((d) => !czyOdniesienie(d.agent.name)) ? (
                <span
                  className="lina__rozrzut"
                  style={{
                    left: pozycja(min),
                    width: `calc(${pozycja(maks)} - ${pozycja(min)})`,
                  }}
                />
              ) : null}
              <span className="lina__laczna" style={{ left: pozycja(laczna) }}>
                <span className="lina__laczna-znak" />
              </span>
            </span>
            <span className="lina__wartosc liczby">{szansa(laczna, jf)}</span>
          </li>
        ) : null}
      </ol>
      <div className="lina__skala-wiersz" aria-hidden="true">
        <span className="lina__skala-tor">
          <span className="lina__skala lina__skala--lewa">{szansa(0.5 - zakres, jf)}</span>
          <span className="lina__skala lina__skala--srodek">50%</span>
          <span className="lina__skala lina__skala--prawa">{szansa(0.5 + zakres, jf)}</span>
        </span>
      </div>
      {bezPrzewagi.length > 0 ? (
        <p className="drugorzedny" data-testid="lina-bez-przewagi">
          {wstaw(n.bezPrzewagi, { nazwy: nazwyBez })}
        </p>
      ) : null}
      {laczna === null && ocena?.p_up != null ? (
        <p className="drugorzedny">
          {n.laczna}: {e.bezPrzewagi}.
        </p>
      ) : null}
      {ocena?.disagreement ? (
        <details className="szczegoly-zaawansowane">
          <summary>{n.szczegoly}</summary>
          <p className="drugorzedny">
            {n.rozrzut}{" "}
            <span className="liczby">{liczba(ocena.disagreement.spread * 100, 1, false, jf)}</span>{" "}
            {n.rozrzutOpis}
          </p>
        </details>
      ) : null}
    </figure>
  );
}
