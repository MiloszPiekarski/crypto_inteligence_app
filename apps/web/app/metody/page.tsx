import type { Metadata } from "next";
import Link from "next/link";
import type { DaneSceny } from "@/components/kino/kontekst";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { PrzyrzadStacji } from "@/components/kino/PrzyrzadStacji";
import { Spis } from "@/components/kino/Spis";
import { Tabela } from "@/components/kino/Tabela";
import { Pierscien } from "@/components/kino/Wskazniki";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { WykresBriera, WykresKalibracji } from "@/components/WykresyMetod";
import { pobierzAgentow, pobierzMetryki, pobierzPrzeglad } from "@/lib/api";
import { AGENCI, agent, rezim } from "@/lib/etykiety";
import { liczba, procent } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import {
  bezRozliczen,
  blokZrodla,
  odpowiedzBriera,
  odpowiedzKalibracji,
  podsumowanieMetod,
  wierszeMetod,
  ZRODLA,
  type Zrodlo,
} from "@/lib/metody";
import { podsumowanie, wiersze as wierszePrzegladu } from "@/lib/przeglad";
import { zakresToru } from "@/lib/przewaga";
import { strefaZadania } from "@/lib/strefa-serwer";
import type { AgentMetrics } from "@/lib/typy";

// Trafność modeli (dawniej „Metody i wiarygodność”; wewnętrzna nazwa miejsca sceny: „stacja”).
// Poprawki interfejsu 10.12.2026, pkt 9: trzy zdania na górze, każdy wykres zatytułowany
// pytaniem z odpowiedzią pod spodem, wersje i opisy techniczne w „Szczegółach dla
// zaawansowanych”, tabela stanów rynku z objaśnieniem kolumn. Odpowiedzi liczone wprost
// z metryk API (`lib/metody.ts`, `odpowiedzKalibracji`, `odpowiedzBriera`).
export const metadata: Metadata = { title: "Trafność modeli" };

type Props = { searchParams: Promise<{ zrodlo?: string | string[]; agent?: string | string[] }> };

function wartosc(x: number | null | undefined, format: (x: number) => string) {
  return x == null ? <span className="drugorzedny">nie dotyczy</span> : format(x);
}

function Wzgledem({ brier, odniesienie }: { brier: number | null; odniesienie: number | null }) {
  if (brier === null || odniesienie === null)
    return <span className="drugorzedny">nie dotyczy</span>;
  const r = odniesienie - brier;
  const tekst = liczba(Math.abs(r), 4);
  if (Number(tekst.replace(",", ".")) === 0) return <span>■ bez różnicy</span>;
  return r > 0 ? (
    <span className="lepszy">▲ Brier niższy o {tekst}</span>
  ) : (
    <span className="gorszy">▼ Brier wyższy o {tekst}</span>
  );
}

function Naglowek({ children }: { children?: React.ReactNode }) {
  return (
    <header className="kino-tytul">
      <Pokoj typ="metody" />
      <p className="kino-kicker">Jak często modele mają rację</p>
      <h1 className="kino-h1">Trafność modeli</h1>
      {children}
    </header>
  );
}

export default async function StacjaKalibracji({ searchParams }: Props) {
  const parametry = await searchParams;
  const zrodlo: Zrodlo = parametry.zrodlo === "zywo" ? "zywo" : "historia";
  const [agenci, przeglad] = await Promise.all([pobierzAgentow(), pobierzPrzeglad()]);
  const wp = przeglad.ok ? wierszePrzegladu(przeglad.data.items, new Date()) : [];
  const ostatniaSwieca = wp.length > 0 ? podsumowanie(wp).ostatniaSwieca : null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, await strefaZadania());
  if (!agenci.ok) {
    return (
      <div data-widok="metody" className="kino-tresc">
        <Naglowek />
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={agenci.blad} sekcja="Lista agentów" />
        </div>
        <MiejsceSceny miejsce="stacja" dane={bezDanych(czasDanych)} />
      </div>
    );
  }
  const odpowiedzi = await Promise.all(agenci.data.map((a) => pobierzMetryki(a.name)));
  const metryki: Record<string, AgentMetrics | undefined> = {};
  agenci.data.forEach((a, i) => {
    const o = odpowiedzi[i];
    if (o?.ok) metryki[a.name] = o.data;
  });
  const pierwszyBlad = odpowiedzi.find((o) => !o.ok);
  const wiersze = wierszeMetod(agenci.data, metryki, zrodlo);
  const p = podsumowanieMetod(wiersze);
  const zKierunkiem = wiersze.filter((w) => !w.odniesienie && w.blok?.brier != null);
  const wybrany = zKierunkiem.find((w) => w.nazwa === parametry.agent) ?? zKierunkiem[0] ?? null;
  const pelne = wybrany ? metryki[wybrany.nazwa] : undefined;
  const blok = pelne ? blokZrodla(pelne, zrodlo) : null;
  const link = (z: Zrodlo, a?: string) => `?zrodlo=${z}${a ? `&agent=${a}` : ""}`;
  // tory przyrządu w tej samej kolejności co w PrzyrzadStacji (agenci bez punktów odniesienia)
  const przewagi = wiersze.filter((w) => !w.odniesienie).map((w) => w.przewaga);
  const dane: DaneSceny = {
    ...bezDanych(czasDanych),
    wyscig: bezRozliczen(wiersze)
      ? null
      : { przewagi, zakres: zakresToru(przewagi.filter((x): x is number => x !== null)) },
  };

  return (
    <div data-widok="metody" className="kino-tresc">
      <Naglowek>
        {bezRozliczen(wiersze) ? null : (
          <p className="kino-lead" data-testid="zdanie-odpowiedz">
            <span className="miara-modeli">
              <Pierscien ile={p.lepsi} razem={p.oceniani} />
              <strong>
                {p.lepsi} / {p.oceniani}
              </strong>{" "}
              Modele z przewagą w prognozie kierunku
            </span>
            Każdą prognozę na 24 h sprawdzamy potem z tym, co naprawdę stało się z ceną. Lepiej niż
            zwykłe zgadywanie przewidywało kierunek {p.lepsi} z {p.oceniani} modeli (źródło:{" "}
            {ZRODLA[zrodlo]}). Pokazujemy to także wtedy, gdy przewagi nie ma, bo na 24 h jest ona
            zwykle mała.
          </p>
        )}
      </Naglowek>
      <fieldset className="rzad grupa kino-zrodlo">
        <legend className="drugorzedny">Na czym sprawdzamy</legend>
        {(Object.keys(ZRODLA) as Zrodlo[]).map((z) => (
          <Link
            key={z}
            href={link(z, wybrany?.nazwa)}
            scroll={false}
            className="przycisk przycisk--maly"
            aria-current={z === zrodlo ? "true" : undefined}
          >
            {ZRODLA[z]}
          </Link>
        ))}
        {zrodlo === "historia" && pelne?.walk_forward_period ? (
          <span className="drugorzedny">
            okres: {pelne.walk_forward_period.replaceAll("T00:00:00Z", "")}
          </span>
        ) : null}
      </fieldset>
      {pierwszyBlad && !pierwszyBlad.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={pierwszyBlad.blad} sekcja="Metryki części agentów" />
        </div>
      ) : null}
      {bezRozliczen(wiersze) ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych
            tytul="Brak rozliczonych prognoz"
            powod={
              zrodlo === "zywo"
                ? "Pierwsze prognozy zostaną rozliczone po 24 h od uruchomienia."
                : "Wyniki testu historycznego nie są jeszcze dostępne."
            }
          />
        </div>
      ) : (
        <>
          <Spis
            sekcje={[
              ["porownanie-tytul", "Porównanie"],
              ["kalibracja-tytul", "Kalibracja"],
              ["brier-tytul", "Brier"],
              ["metody-tytul", "Metody"],
            ]}
          />
          <div className="kino-panel kino-stacja" data-kino-panel data-kino-wyscig>
            <PrzyrzadStacji wiersze={wiersze} />
          </div>
          <section
            className="kino-panel kino-panel--tabela stos"
            data-kino-panel
            aria-labelledby="porownanie-tytul"
          >
            <h2 id="porownanie-tytul" className="kino-h3">
              Jak wypadają poszczególne modele?
            </h2>
            <details className="objasnienia">
              <summary>Jak czytać kolumny tabeli?</summary>
              <ul className="lista drugorzedny" data-testid="objasnienie-kolumn">
                <li>
                  Brier: średni błąd podawanej szansy wzrostu. Niżej znaczy lepiej; 0,25 to poziom
                  rzutu monetą.
                </li>
                <li>
                  Pokrycie przedziału 90%: jak często cena trafiała w zakres „9 na 10”. Dobry model
                  ma tu blisko 90%.
                </li>
                <li>
                  „Względem…”: czy model ma niższy błąd niż proste zgadywanie (stałe 50% albo
                  częstość wzrostów z historii).
                </li>
              </ul>
            </details>
            <Tabela data-testid="tabela-metod">
              <thead>
                <tr>
                  <th scope="col">Agent</th>
                  <th scope="col" className="do-prawej">
                    Prognoz
                  </th>
                  <th scope="col" className="do-prawej">
                    Brier
                  </th>
                  <th scope="col" className="do-prawej">
                    Log-loss
                  </th>
                  <th scope="col" className="do-prawej">
                    ECE
                  </th>
                  <th scope="col" className="do-prawej">
                    Pokrycie przedziału 90%
                  </th>
                  <th scope="col">Względem stałych 50%</th>
                  <th scope="col">Względem częstości z historii</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {wiersze.map((w) => (
                  <tr key={w.nazwa}>
                    <th scope="row">
                      <a href={`#metoda-${w.nazwa}`}>{agent(w.nazwa)}</a>
                    </th>
                    {w.blok === null ? (
                      <td colSpan={7} className="drugorzedny">
                        za mało sprawdzonych prognoz ({w.n} z {w.minimum})
                      </td>
                    ) : (
                      <>
                        <td className="do-prawej liczby">{liczba(w.blok.n, 0, true)}</td>
                        <td className="do-prawej liczby">
                          {wartosc(w.blok.brier, (x) => liczba(x, 4))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(w.blok.log_loss, (x) => liczba(x, 4))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(w.blok.ece, (x) => liczba(x, 3))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(w.blok.coverage_90, (x) => procent(x, 1))}
                        </td>
                        <td>
                          <Wzgledem brier={w.blok.brier} odniesienie={w.blok.brier_baseline_50} />
                        </td>
                        <td>
                          <Wzgledem brier={w.blok.brier} odniesienie={w.blok.brier_baseline_freq} />
                        </td>
                      </>
                    )}
                    <td>
                      {w.odniesienie ? (
                        "punkt odniesienia"
                      ) : w.status === "experimental" || w.blok?.experimental ? (
                        <span className="plakietka">eksperymentalny</span>
                      ) : (
                        "aktywny"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
            <details className="szczegoly-zaawansowane">
              <summary>Szczegóły dla zaawansowanych</summary>
              <p className="drugorzedny">
                Brier i log-loss: niżej = lepiej. ECE (błąd kalibracji) powyżej 0,05 oznacza agenta
                jako eksperymentalnego. Pokrycie 90%: jak często wynik mieścił się w przedziale
                q05–q95 (cel: 90%).
              </p>
            </details>
          </section>
          <div className="kino-metody-wykresy">
            <section
              className="kino-panel kino-panel--wykres stos"
              data-kino-panel
              aria-labelledby="kalibracja-tytul"
            >
              <h2 id="kalibracja-tytul" className="kino-h3">
                Czy podawane szanse się sprawdzają?
              </h2>
              {blok && wybrany ? (
                <p data-testid="odpowiedz-kalibracji">
                  {odpowiedzKalibracji(agent(wybrany.nazwa), blok.ece)}
                </p>
              ) : null}
              <fieldset className="rzad grupa" data-testid="wybor-agenta">
                <legend className="tylko-czytnik">Agent na wykresach</legend>
                {zKierunkiem.map((w) => (
                  <Link
                    key={w.nazwa}
                    href={link(zrodlo, w.nazwa)}
                    scroll={false}
                    className="przycisk przycisk--maly"
                    aria-current={w.nazwa === wybrany?.nazwa ? "true" : undefined}
                  >
                    {agent(w.nazwa)}
                  </Link>
                ))}
              </fieldset>
              {blok && blok.calibration.length > 0 ? (
                <WykresKalibracji koszyki={blok.calibration} ece={blok.ece} />
              ) : (
                <StanBrakDanych powod="Dla wybranego źródła nie ma jeszcze koszyków kalibracji żadnego agenta." />
              )}
              {blok && blok.by_regime.length > 0 ? (
                // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
                <section className="przewijanie" tabIndex={0} aria-label="Stany rynku, przewijane">
                  <Tabela data-testid="tabela-rezimow">
                    <caption>
                      Jak wypada model {wybrany ? agent(wybrany.nazwa) : ""} w różnych stanach
                      rynku. Prognoz: ile ich było. Brier: średni błąd szansy (niżej lepiej). ECE:
                      średni rozjazd między podaną szansą a tym, jak często cena rosła (niżej
                      lepiej).
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Stan rynku</th>
                        <th scope="col" className="do-prawej">
                          Prognoz
                        </th>
                        <th scope="col" className="do-prawej">
                          Brier
                        </th>
                        <th scope="col" className="do-prawej">
                          ECE
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {blok.by_regime.map((r) => (
                        <tr key={r.regime}>
                          <th scope="row">{rezim(r.regime)}</th>
                          <td className="do-prawej liczby">{liczba(r.n, 0, true)}</td>
                          <td className="do-prawej liczby">
                            {wartosc(r.brier, (x) => liczba(x, 4))}
                          </td>
                          <td className="do-prawej liczby">
                            {wartosc(r.ece, (x) => liczba(x, 3))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </Tabela>
                </section>
              ) : null}
            </section>
            <section
              className="kino-panel kino-panel--wykres stos"
              data-kino-panel
              aria-labelledby="brier-tytul"
            >
              <h2 id="brier-tytul" className="kino-h3">
                {wybrany
                  ? `Czy model „${agent(wybrany.nazwa)}” jest lepszy niż zgadywanie dzień po dniu?`
                  : "Czy model jest lepszy niż zgadywanie dzień po dniu?"}
              </h2>
              {pelne && pelne.brier_by_day.length >= 2 ? (
                <p data-testid="odpowiedz-briera">{odpowiedzBriera(pelne.brier_by_day)}</p>
              ) : null}
              <p className="drugorzedny">
                Tylko prognozy sprawdzone na żywo, dzień po dniu (bez względu na wybór wyżej). Niżej
                znaczy lepiej.
              </p>
              {pelne && pelne.brier_by_day.length >= 2 ? (
                <WykresBriera punkty={pelne.brier_by_day} />
              ) : (
                <StanBrakDanych
                  tytul="Za mało danych"
                  powod="Wykres pojawi się, gdy rozliczone będą prognozy z co najmniej dwóch dni."
                />
              )}
            </section>
          </div>
        </>
      )}
      <section className="kino-panel stos" data-kino-panel aria-labelledby="metody-tytul">
        <h2 id="metody-tytul" className="kino-h3">
          Jak działają modele
        </h2>
        <div className="akapity">
          {agenci.data.map((a) => (
            <div key={a.name} id={`metoda-${a.name}`} className="stos-maly">
              <h3>{agent(a.name)}</h3>
              <p>{AGENCI[a.name]?.krotko ?? "metoda opisana niżej"}.</p>
              {/* opis z API jest techniczny (cechy, pliki konfiguracji): na żądanie, nie
                  w pierwszym czytaniu (audyt E12b, nr 19) */}
              <details className="szczegoly-zaawansowane">
                <summary>Szczegóły dla zaawansowanych</summary>
                <p>{a.description}</p>
                <p className="drugorzedny mono">
                  wersja {a.version}
                  {a.model_version ? ` · model ${a.model_version}` : ""}
                </p>
              </details>
            </div>
          ))}
        </div>
        <h3>Zasady</h3>
        <ul className="lista">
          <li>
            Bez zaglądania w przyszłość: każda ocena używa tylko danych znanych w chwili oceny.
          </li>
          <li>
            Każda prognoza jest zapisywana i po 24 h sprawdzana z tym, co stało się z ceną; stąd
            wyniki „na żywo”.
          </li>
          <li>
            Wyniki pokazujemy uczciwie, także gdy agent nie ma przewagi nad prostym punktem
            odniesienia.
          </li>
          <li>Ocena łączna powstaje z modeli, które w teście na historii poprawiają wynik.</li>
        </ul>
      </section>
      <MiejsceSceny miejsce="stacja" dane={dane} przebudowa="lot" />
    </div>
  );
}

function bezDanych(czasDanych: string | null): DaneSceny {
  return { ryzyko: null, stozek: null, czasDanych, wyscig: null };
}
