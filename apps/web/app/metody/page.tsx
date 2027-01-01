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
import { Zdania } from "@/components/Zdania";
import { pobierzAgentow, pobierzMetryki, pobierzPrzeglad } from "@/lib/api";
import { type JezykFormatu, liczba, procent } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import {
  bezRozliczen,
  blokZrodla,
  odpowiedzBriera,
  odpowiedzKalibracji,
  podsumowanieMetod,
  wierszeMetod,
  type Zrodlo,
} from "@/lib/metody";
import {
  agentN,
  type NapisyEtykiet,
  type NapisySali,
  opisAgentaN,
  rezimN,
  wstaw,
} from "@/lib/napisy";
import { podsumowanie, wiersze as wierszePrzegladu } from "@/lib/przeglad";
import { zakresToru } from "@/lib/przewaga";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";
import type { AgentMetrics } from "@/lib/typy";
import type pl from "@/messages/pl.json";

// Trafność modeli (dawniej „Metody i wiarygodność”; wewnętrzna nazwa miejsca sceny: „stacja”).
// Poprawki interfejsu 10.12.2026, pkt 9: trzy zdania na górze, każdy wykres zatytułowany
// pytaniem z odpowiedzią pod spodem, wersje i opisy techniczne w „Szczegółach dla
// zaawansowanych”, tabela stanów rynku z objaśnieniem kolumn. Odpowiedzi liczone wprost
// z metryk API (`lib/metody.ts`, `odpowiedzKalibracji`, `odpowiedzBriera`).
export async function generateMetadata(): Promise<Metadata> {
  const { s } = await slownik();
  return { title: s.metody.tytul };
}

type NapisyMetod = (typeof pl)["metody"];

type Props = { searchParams: Promise<{ zrodlo?: string | string[]; agent?: string | string[] }> };

function wartosc(t: NapisyMetod, x: number | null | undefined, format: (x: number) => string) {
  return x == null ? <span className="drugorzedny">{t.nieDotyczy}</span> : format(x);
}

function Wzgledem({
  t,
  brier,
  odniesienie,
  jf,
}: {
  t: NapisyMetod;
  brier: number | null;
  odniesienie: number | null;
  jf: JezykFormatu;
}) {
  if (brier === null || odniesienie === null)
    return <span className="drugorzedny">{t.nieDotyczy}</span>;
  const r = odniesienie - brier;
  const ile = liczba(Math.abs(r), 4, false, jf);
  if (Number(ile.replace(",", ".")) === 0) return <span>{t.bezRoznicy}</span>;
  return r > 0 ? (
    <span className="lepszy">{wstaw(t.nizszy, { ile })}</span>
  ) : (
    <span className="gorszy">{wstaw(t.wyzszy, { ile })}</span>
  );
}

function Naglowek({
  t,
  sala,
  children,
}: {
  t: NapisyMetod;
  sala: NapisySali;
  children?: React.ReactNode;
}) {
  return (
    <header className="kino-tytul">
      <Pokoj typ="metody" napisy={sala} />
      <p className="kino-kicker">{t.kicker}</p>
      <h1 className="kino-h1">{t.tytul}</h1>
      {children}
    </header>
  );
}

export default async function StacjaKalibracji({ searchParams }: Props) {
  const [parametry, { jezyk: jf, s }] = await Promise.all([searchParams, slownik()]);
  const t = s.metody;
  const e: NapisyEtykiet = s.etykiety;
  const agent = (nazwa: string) => agentN(e, nazwa);
  const sala: NapisySali = {
    planBiura: s.rama.planBiura,
    doTresci: s.rama.doTresci,
    ilustracja: s.rama.ilustracja,
    sale: s.rama.sale,
  };
  const zrodlo: Zrodlo = parametry.zrodlo === "zywo" ? "zywo" : "historia";
  const [agenci, przeglad] = await Promise.all([pobierzAgentow(), pobierzPrzeglad()]);
  const wp = przeglad.ok ? wierszePrzegladu(przeglad.data.items, new Date()) : [];
  const ostatniaSwieca = wp.length > 0 ? podsumowanie(wp).ostatniaSwieca : null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, await strefaZadania(), jf);
  if (!agenci.ok) {
    return (
      <div data-widok="metody" className="kino-tresc">
        <Naglowek t={t} sala={sala} />
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={agenci.blad} sekcja={t.sekcjaListy} />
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
      <Naglowek t={t} sala={sala}>
        {bezRozliczen(wiersze) ? null : (
          <p className="kino-lead" data-testid="zdanie-odpowiedz">
            <span className="miara-modeli">
              <Pierscien ile={p.lepsi} razem={p.oceniani} />
              <strong>
                {p.lepsi} / {p.oceniani}
              </strong>{" "}
              {t.miara}
            </span>
            <span className="opis-miary">
              {wstaw(t.lead, {
                lepsi: String(p.lepsi),
                oceniani: String(p.oceniani),
                zrodlo: t.zrodla[zrodlo],
              })}
            </span>
          </p>
        )}
      </Naglowek>
      <fieldset className="rzad grupa kino-zrodlo">
        <legend className="drugorzedny">{t.naCzym}</legend>
        {(Object.keys(t.zrodla) as Zrodlo[]).map((z) => (
          <Link
            key={z}
            href={link(z, wybrany?.nazwa)}
            scroll={false}
            className="przycisk przycisk--maly"
            aria-current={z === zrodlo ? "true" : undefined}
          >
            {t.zrodla[z]}
          </Link>
        ))}
        {zrodlo === "historia" && pelne?.walk_forward_period ? (
          <span className="drugorzedny">
            {wstaw(t.okres, { okres: pelne.walk_forward_period.replaceAll("T00:00:00Z", "") })}
          </span>
        ) : null}
      </fieldset>
      {pierwszyBlad && !pierwszyBlad.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={pierwszyBlad.blad} sekcja={t.sekcjaMetryk} />
        </div>
      ) : null}
      {bezRozliczen(wiersze) ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych
            tytul={t.brakRozliczonych}
            powod={zrodlo === "zywo" ? t.brakZywo : t.brakHistorii}
            napisOstatnie={s.stany.ostatnie}
          />
        </div>
      ) : (
        <>
          <Spis
            etykieta={s.aktywo.strona.spis}
            sekcje={[
              ["porownanie-tytul", t.spis[0] ?? ""],
              ["kalibracja-tytul", t.spis[1] ?? ""],
              ["brier-tytul", t.spis[2] ?? ""],
              ["metody-tytul", t.spis[3] ?? ""],
            ]}
          />
          <div className="kino-panel kino-stacja" data-kino-panel data-kino-wyscig>
            <PrzyrzadStacji wiersze={wiersze} napisy={{ ...t, etykiety: e }} jezyk={jf} />
          </div>
          <section
            className="kino-panel kino-panel--tabela stos"
            data-kino-panel
            aria-labelledby="porownanie-tytul"
          >
            <h2 id="porownanie-tytul" className="kino-h3">
              {t.porownanie}
            </h2>
            <details className="objasnienia">
              <summary>{t.jakCzytac}</summary>
              <ul className="lista drugorzedny" data-testid="objasnienie-kolumn">
                {t.objasnienia.map((o) => (
                  <li key={o}>{o}</li>
                ))}
              </ul>
            </details>
            <Tabela data-testid="tabela-metod">
              <thead>
                <tr>
                  <th scope="col">{t.kolumny.agent}</th>
                  <th scope="col" className="do-prawej">
                    {t.kolumny.prognoz}
                  </th>
                  <th scope="col" className="do-prawej">
                    {t.kolumny.brier}
                  </th>
                  <th scope="col" className="do-prawej">
                    {t.kolumny.logLoss}
                  </th>
                  <th scope="col" className="do-prawej">
                    {t.kolumny.ece}
                  </th>
                  <th scope="col" className="do-prawej">
                    {t.kolumny.pokrycie}
                  </th>
                  <th scope="col">{t.kolumny.wzgl50}</th>
                  <th scope="col">{t.kolumny.wzglHistorii}</th>
                  <th scope="col">{t.kolumny.status}</th>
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
                        {wstaw(t.zaMalo, { n: String(w.n), minimum: String(w.minimum) })}
                      </td>
                    ) : (
                      <>
                        <td className="do-prawej liczby">{liczba(w.blok.n, 0, true, jf)}</td>
                        <td className="do-prawej liczby">
                          {wartosc(t, w.blok.brier, (x) => liczba(x, 4, false, jf))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(t, w.blok.log_loss, (x) => liczba(x, 4, false, jf))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(t, w.blok.ece, (x) => liczba(x, 3, false, jf))}
                        </td>
                        <td className="do-prawej liczby">
                          {wartosc(t, w.blok.coverage_90, (x) => procent(x, 1, jf))}
                        </td>
                        <td>
                          <Wzgledem
                            jf={jf}
                            t={t}
                            brier={w.blok.brier}
                            odniesienie={w.blok.brier_baseline_50}
                          />
                        </td>
                        <td>
                          <Wzgledem
                            jf={jf}
                            t={t}
                            brier={w.blok.brier}
                            odniesienie={w.blok.brier_baseline_freq}
                          />
                        </td>
                      </>
                    )}
                    <td>
                      {w.odniesienie ? (
                        t.odniesienie
                      ) : w.status === "experimental" || w.blok?.experimental ? (
                        <span className="plakietka">{t.eksperymentalny}</span>
                      ) : (
                        t.aktywny
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
            <details className="szczegoly-zaawansowane">
              <summary>{t.zaawansowane}</summary>
              <p className="drugorzedny">{t.zaawansowaneOpis}</p>
            </details>
          </section>
          <div className="kino-metody-wykresy">
            <section
              className="kino-panel kino-panel--wykres stos"
              data-kino-panel
              aria-labelledby="kalibracja-tytul"
            >
              <h2 id="kalibracja-tytul" className="kino-h3">
                {t.kalibracja}
              </h2>
              {blok && wybrany ? (
                <p data-testid="odpowiedz-kalibracji">
                  {odpowiedzKalibracji(agent(wybrany.nazwa), blok.ece, t.odpowiedz, jf)}
                </p>
              ) : null}
              <fieldset className="rzad grupa" data-testid="wybor-agenta">
                <legend className="tylko-czytnik">{t.agentNaWykresach}</legend>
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
                <WykresKalibracji koszyki={blok.calibration} ece={blok.ece} napisy={t.wykresy} />
              ) : (
                <StanBrakDanych
                  tytul={s.stany.brakDanych}
                  powod={t.brakKoszykow}
                  napisOstatnie={s.stany.ostatnie}
                />
              )}
              {blok && blok.by_regime.length > 0 ? (
                // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
                <section className="przewijanie" tabIndex={0} aria-label={t.stanyPrzewijane}>
                  <Tabela data-testid="tabela-rezimow">
                    <caption>
                      {wstaw(t.podpisRezimow, { nazwa: wybrany ? agent(wybrany.nazwa) : "" })}
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">{t.kolumny.stanRynku}</th>
                        <th scope="col" className="do-prawej">
                          {t.kolumny.prognoz}
                        </th>
                        <th scope="col" className="do-prawej">
                          {t.kolumny.brier}
                        </th>
                        <th scope="col" className="do-prawej">
                          {t.kolumny.ece}
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {blok.by_regime.map((r) => (
                        <tr key={r.regime}>
                          <th scope="row">{rezimN(e, r.regime)}</th>
                          <td className="do-prawej liczby">{liczba(r.n, 0, true, jf)}</td>
                          <td className="do-prawej liczby">
                            {wartosc(t, r.brier, (x) => liczba(x, 4, false, jf))}
                          </td>
                          <td className="do-prawej liczby">
                            {wartosc(t, r.ece, (x) => liczba(x, 3, false, jf))}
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
                {wybrany ? wstaw(t.brierModelu, { nazwa: agent(wybrany.nazwa) }) : t.brierOgolnie}
              </h2>
              {pelne && pelne.brier_by_day.length >= 2 ? (
                <p data-testid="odpowiedz-briera">
                  <Zdania tekst={odpowiedzBriera(pelne.brier_by_day, t.odpowiedz)} />
                </p>
              ) : null}
              <p className="drugorzedny">{t.brierOpis}</p>
              {pelne && pelne.brier_by_day.length >= 2 ? (
                <WykresBriera punkty={pelne.brier_by_day} napisy={t.wykresy} />
              ) : (
                <StanBrakDanych
                  tytul={t.zaMaloDanych}
                  powod={t.zaMaloDanychPowod}
                  napisOstatnie={s.stany.ostatnie}
                />
              )}
            </section>
          </div>
        </>
      )}
      <section className="kino-panel stos" data-kino-panel aria-labelledby="metody-tytul">
        <h2 id="metody-tytul" className="kino-h3">
          {t.jakDzialaja}
        </h2>
        <div className="akapity">
          {agenci.data.map((a) => (
            <div key={a.name} id={`metoda-${a.name}`} className="stos-maly">
              <h3>{agent(a.name)}</h3>
              <p>{opisAgentaN(e, a.name)?.krotko ?? t.metodaNizej}.</p>
              {/* opis z API jest techniczny (cechy, pliki konfiguracji): na żądanie, nie
                  w pierwszym czytaniu (audyt E12b, nr 19) */}
              <details className="szczegoly-zaawansowane">
                <summary>{t.zaawansowane}</summary>
                <p data-z-api>{a.description}</p>
                <p className="drugorzedny mono">
                  {wstaw(t.wersja, { wersja: a.version })}
                  {a.model_version ? wstaw(t.model, { model: a.model_version }) : ""}
                </p>
              </details>
            </div>
          ))}
        </div>
        <h3>{t.zasady}</h3>
        <ul className="lista">
          {t.listaZasad.map((z) => (
            <li key={z}>{z}</li>
          ))}
        </ul>
      </section>
      <MiejsceSceny miejsce="stacja" dane={dane} przebudowa="lot" />
    </div>
  );
}

function bezDanych(czasDanych: string | null): DaneSceny {
  return { ryzyko: null, stozek: null, czasDanych, wyscig: null };
}
