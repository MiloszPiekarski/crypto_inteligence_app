import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { TYTUL_404 } from "@/app/not-found";
import { KartaAgenta } from "@/components/KartaAgenta";
import { KartaOceny } from "@/components/KartaOceny";
import { KartyNarracji } from "@/components/KartyNarracji";
import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { LinaAgentow } from "@/components/LinaAgentow";
import { PasekRyzyka } from "@/components/PasekRyzyka";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { StozekScenariuszy } from "@/components/StozekScenariuszy";
import { WyjasnienieShap } from "@/components/WyjasnienieShap";
import { WykresCeny } from "@/components/WykresCeny";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { UUID } from "@/lib/adresy";
import {
  pobierzAgentow,
  pobierzAktywo,
  pobierzDowody,
  pobierzMetryki,
  pobierzNarracje,
  pobierzOcene,
  pobierzPrzeglad,
  pobierzSwiece,
  pobierzWskazniki,
  pobierzWyjasnienie,
} from "@/lib/api";
import { jakoscDanych, KOLEJNOSC_AGENTOW } from "@/lib/etykiety";
import { cena, czasUTC, godzinaUTC, koniecSwiecy } from "@/lib/format";
import { czyAktualna, historiaDoOceny } from "@/lib/ocena";
import type { Timeframe } from "@/lib/typy";
import { swieceRosnaco } from "@/lib/wykresy";

const INTERWALY: Timeframe[] = ["1h", "4h", "1d"];

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ interwal?: string | string[] }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  if (!UUID.test(id)) return { title: TYTUL_404 };
  const aktywo = await pobierzAktywo(id);
  if (aktywo.ok) return { title: `${aktywo.data.symbol} · ${aktywo.data.name}` };
  // tytuł zgodny z treścią strony 404 (drugi audyt E12b, U14: był „Aktywo”)
  return { title: aktywo.blad.status === 404 ? TYTUL_404 : "Aktywo" };
}

export default async function StronaAktywa({ params, searchParams }: Props) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const { interwal: surowy } = await searchParams;
  const interwal = INTERWALY.find((i) => i === surowy) ?? "1h";

  const [
    aktywo,
    przeglad,
    swiece,
    wskazniki,
    swiece1h,
    ocena,
    dowody,
    agenci,
    wyjasnienie,
    narracja,
    ...metryki
  ] = await Promise.all([
    pobierzAktywo(id),
    pobierzPrzeglad(),
    pobierzSwiece(id, interwal),
    pobierzWskazniki(id, interwal),
    pobierzSwiece(id, "1h"),
    pobierzOcene(id),
    pobierzDowody(id),
    pobierzAgentow(),
    pobierzWyjasnienie(id),
    pobierzNarracje(id),
    ...KOLEJNOSC_AGENTOW.map((n) => pobierzMetryki(n)),
  ]);

  if (!aktywo.ok) {
    if (aktywo.blad.status === 404) notFound();
    return (
      <>
        <h1>Aktywo</h1>
        <StanBledu blad={aktywo.blad} sekcja="Dane aktywa" />
      </>
    );
  }
  const teraz = new Date();
  const a = aktywo.data;
  const wiersz = przeglad.ok ? przeglad.data.items.find((i) => i.asset.id === id) : undefined;
  const brakOceny = !ocena.ok && ocena.blad.status === 404;
  const aktualna = ocena.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const historia =
    aktualna && swiece1h.ok
      ? historiaDoOceny(swieceRosnaco(swiece1h.data.items), aktualna.as_of)
      : null;

  return (
    <>
      <nav aria-label="Okruszki">
        <ol className="okruszki">
          <li>
            <Link href="/">Przegląd rynku</Link>
          </li>
          <li aria-current="page">{a.symbol}</li>
        </ol>
      </nav>
      <div className="naglowek-aktywa">
        <h1>
          {a.symbol} <span className="drugorzedny">{a.name}</span>
        </h1>
        {wiersz ? (
          <>
            <p className="naglowek-aktywa__cena liczby" data-testid="cena-aktywa">
              {cena(wiersz.close)} USDT
            </p>
            <p>
              <span className="drugorzedny">Zmiana 24 h: </span>
              <ZmianaProcentowa wartosc={wiersz.change_24h} />
            </p>
            <p className="drugorzedny">
              Dane: {jakoscDanych(wiersz.dq_status)} · ostatnia świeca {czasUTC(wiersz.ts)}–
              {godzinaUTC(koniecSwiecy(wiersz.ts))}
            </p>
          </>
        ) : (
          <p className="drugorzedny">Cena chwilowo niedostępna (brak danych z przeglądu rynku).</p>
        )}
      </div>

      <div className="siatka">
        <div className="kol-8">
          {!swiece.ok ? (
            <StanBledu blad={swiece.blad} sekcja="Wykres ceny" />
          ) : swiece.data.items.length === 0 ? (
            <section className="stos" aria-labelledby="wykres-pusty">
              <h2 id="wykres-pusty">Cena {a.symbol}/USDT</h2>
              <StanBrakDanych powod="Dla tego aktywa nie ma jeszcze świec w wybranym interwale." />
            </section>
          ) : (
            <WykresCeny
              symbol={a.symbol}
              interwal={interwal}
              swiece={swiece.data.items}
              wskazniki={wskazniki.ok ? wskazniki.data.items : null}
            />
          )}
        </div>
        <div className="kol-4 stos">
          {ocena.ok || brakOceny ? (
            <KartaOceny
              ocena={ocena.ok ? ocena.data : null}
              teraz={teraz}
              liczbaAgentow={KOLEJNOSC_AGENTOW.length}
            />
          ) : (
            <StanBledu blad={ocena.blad} sekcja="Ocena łączna" />
          )}
          <PasekRyzyka ryzyko={aktualna?.risk ?? null} />
          {aktualna && aktualna.messages.length > 0 ? (
            <section
              className="stos-maly"
              aria-label="Ostrzeżenia i podpowiedzi"
              data-testid="komunikaty"
            >
              {aktualna.messages.map((m) => (
                <KomunikatOstrzegawczy key={m.id} rodzaj={m.kind} tekst={m.text} />
              ))}
            </section>
          ) : null}
        </div>
      </div>

      <section className="stos" aria-labelledby="scenariusze-tytul">
        <h2 id="scenariusze-tytul">Scenariusze na 24 h</h2>
        {aktualna?.quantiles && historia ? (
          <StozekScenariuszy
            historia={historia}
            kwantyle={aktualna.quantiles}
            asOf={aktualna.as_of}
          />
        ) : (
          <StanBrakDanych
            tytul="Brak scenariuszy dla tego aktywa"
            powod={
              aktualna
                ? aktualna.quantiles
                  ? `Brak ceny z chwili oceny (świeca kończąca się ${czasUTC(aktualna.as_of)}), więc stożka nie da się zaczepić w cenie z tej chwili.`
                  : "Aktualna ocena nie zawiera przedziałów zwrotu."
                : "Scenariusze pojawią się razem z aktualną oceną łączną."
            }
          />
        )}
      </section>

      <section className="stos" aria-labelledby="narracja-tytul" data-testid="sekcja-narracji">
        <h2 id="narracja-tytul">Ocena słowami</h2>
        {narracja.ok ? (
          <KartyNarracji narracja={narracja.data} dowody={dowody.ok ? dowody.data.items : []} />
        ) : narracja.blad.status === 404 ? (
          <StanBrakDanych
            tytul="Brak opisu słowami"
            powod="Opis słowami powstaje po każdej nowej ocenie łącznej; dla bieżącej oceny jeszcze go nie ma."
          />
        ) : (
          <StanBledu blad={narracja.blad} sekcja="Ocena słowami" />
        )}
      </section>

      <section className="stos" aria-labelledby="dlaczego-tytul" data-testid="sekcja-dlaczego">
        <h2 id="dlaczego-tytul">Dlaczego? Wyjaśnienie prognozy modelu ML</h2>
        {wyjasnienie.ok ? (
          <WyjasnienieShap wyjasnienie={wyjasnienie.data} />
        ) : wyjasnienie.blad.status === 404 ? (
          <StanBrakDanych
            tytul="Brak wyjaśnienia"
            powod="Model ML nie ma aktualnej prognozy z wyjaśnieniem dla tego aktywa."
          />
        ) : (
          <StanBledu blad={wyjasnienie.blad} sekcja="Wyjaśnienie prognozy" />
        )}
      </section>

      <section className="stos" aria-labelledby="agenci-tytul">
        <h2 id="agenci-tytul">Co mówią agenci</h2>
        {!dowody.ok ? (
          <StanBledu blad={dowody.blad} sekcja="Dowody agentów" />
        ) : (
          <>
            <LinaAgentow dowody={dowody.data.items} ocena={aktualna} />
            <div className="karty-agentow">
              {KOLEJNOSC_AGENTOW.map((nazwa, i) => {
                const m = metryki[i];
                return (
                  <KartaAgenta
                    key={nazwa}
                    nazwa={nazwa}
                    opis={agenci.ok ? (agenci.data.find((x) => x.name === nazwa) ?? null) : null}
                    dowod={dowody.data.items.find((d) => d.agent.name === nazwa) ?? null}
                    metryki={m?.ok ? m.data : null}
                  />
                );
              })}
            </div>
          </>
        )}
      </section>
    </>
  );
}
