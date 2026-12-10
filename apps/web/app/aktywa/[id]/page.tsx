import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { przelaczObserwowane } from "@/app/aktywa/[id]/obserwowane-akcje";
import { TYTUL_404 } from "@/app/not-found";
import { FormularzKonta } from "@/components/FormularzKonta";
import { KartaAgenta } from "@/components/KartaAgenta";
import { KartaOceny } from "@/components/KartaOceny";
import { KartyNarracji } from "@/components/KartyNarracji";
import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { StozekKino } from "@/components/kino/StozekKino";
import { LinaAgentow } from "@/components/LinaAgentow";
import { PasekRyzyka } from "@/components/PasekRyzyka";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { OpisStozka, StozekScenariuszy } from "@/components/StozekScenariuszy";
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
  pobierzObserwowane,
  pobierzOcene,
  pobierzPrzeglad,
  pobierzSwiece,
  pobierzWskazniki,
  pobierzWyjasnienie,
} from "@/lib/api";
import { logowanieDostepne } from "@/lib/auth";
import { jakoscDanych, KOLEJNOSC_AGENTOW } from "@/lib/etykiety";
import { cena, czas, godzina, koniecSwiecy } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { cenyScenariuszy, czyAktualna, historiaDoOceny } from "@/lib/ocena";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { daneDlaApi } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";
import type { Timeframe } from "@/lib/typy";
import { swieceRosnaco } from "@/lib/wykresy";

// Obserwatorium = Strona aktywa w kinowym frontendzie (wizja „Grań”,
// docs/frontend-kinowy/wizja.md): stożek scenariuszy jako wachlarz mgły z cząstek nad tłem,
// a cała dotychczasowa treść strony aktywa (wykres z interwałami i wskaźnikami, ocena łączna,
// ryzyko, komunikaty, ocena słowami, „Dlaczego?”, agenci z dowodami) w szklanych panelach. Te same punkty API, te same
// stany błędu i braku danych co app/aktywa/[id]/page.tsx.

const INTERWALY: Timeframe[] = ["1h", "4h", "1d"];

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ interwal?: string | string[] }>;
};

// Tytuł czeka na API najwyżej tyle (E12d, PR #238): metadane są częścią wstępnego pobrania
// trasy przez routera Next, więc gdy API odpowiada wolno, czekające `generateMetadata`
// wstrzymuje pobranie razem ze szkieletem `loading.tsx` i przejście do aktywa pokazuje
// pustą scenę aż do odpowiedzi API (odtworzone lokalnie, ślad z CI w docs/gates/G12p3.md).
// Po tym czasie zostaje tytuł ogólny „Aktywo”.
const TYTUL_CZEKA_MS = 300;

const poCzasie = (ms: number) =>
  new Promise<null>((wynik) => {
    setTimeout(() => wynik(null), ms);
  });

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  if (!UUID.test(id)) return { title: TYTUL_404 };
  // `pobierzAktywo` jest w `cache` Reacta: strona dostaje tę samą odpowiedź, bez drugiego pytania
  const aktywo = await Promise.race([pobierzAktywo(id), poCzasie(TYTUL_CZEKA_MS)]);
  if (!aktywo) return { title: "Aktywo" };
  if (aktywo.ok) return { title: `${aktywo.data.symbol} · ${aktywo.data.name}` };
  return { title: aktywo.blad.status === 404 ? TYTUL_404 : "Aktywo" };
}

export default async function Obserwatorium({ params, searchParams }: Props) {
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

  const teraz = new Date();
  // czas danych w nagłówku sceny: ten sam co na Panoramie (ostatnia świeca przeglądu rynku)
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const ostatniaSwieca = w.length > 0 ? podsumowanie(w).ostatniaSwieca : null;
  const strefa = await strefaZadania();
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa);

  if (!aktywo.ok) {
    if (aktywo.blad.status === 404) notFound();
    return (
      <>
        <div className="kino-tresc">
          <header className="kino-tytul">
            <p className="kino-kicker">Obserwatorium · Strona aktywa</p>
            <h1 className="kino-h1">Aktywo</h1>
          </header>
          <div className="kino-panel" data-kino-panel>
            <StanBledu blad={aktywo.blad} sekcja="Dane aktywa" />
          </div>
        </div>
        <MiejsceSceny miejsce="obserwatorium" dane={{ ryzyko: null, stozek: null, czasDanych }} />
      </>
    );
  }

  const a = aktywo.data;
  // obserwowanie tylko dla zalogowanych (audyt końcowy, F1); gość nie widzi przycisku
  const konto = logowanieDostepne() ? await daneDlaApi() : null;
  const obserwowane = konto ? await pobierzObserwowane(konto) : null;
  const wiersz = przeglad.ok ? przeglad.data.items.find((i) => i.asset.id === id) : undefined;
  const brakOceny = !ocena.ok && ocena.blad.status === 404;
  const aktualna = ocena.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const historia =
    aktualna && swiece1h.ok
      ? historiaDoOceny(swieceRosnaco(swiece1h.data.items), aktualna.as_of)
      : null;
  const stozek =
    aktualna?.quantiles && historia
      ? {
          zamkniecia: historia.map((s) => s.close),
          zamkniecie: (historia.at(-1) as { close: number }).close,
          q: aktualna.quantiles,
        }
      : null;

  return (
    <>
      <div className="kino-tresc">
        <nav aria-label="Okruszki">
          <ol className="okruszki kino-okruszki">
            <li>
              <Link href="/">Przegląd rynku</Link>
            </li>
            <li aria-current="page">{a.symbol}</li>
          </ol>
        </nav>
        <header className="kino-tytul">
          <p className="kino-kicker">Obserwatorium · Strona aktywa</p>
          <h1 className="kino-h1">
            {a.symbol} <span className="kino-h1__dopisek">{a.name}</span>
          </h1>
          {wiersz ? (
            <>
              <p className="kino-lead liczby">
                <span data-testid="cena-aktywa">{cena(wiersz.close)} USDT</span>{" "}
                <span className="kino-drugorzedny">
                  · zmiana 24 h <ZmianaProcentowa wartosc={wiersz.change_24h} />
                </span>
              </p>
              <p className="kino-drugorzedny">
                Dane: {jakoscDanych(wiersz.dq_status)} · ostatnia świeca {czas(wiersz.ts, strefa)}–
                {godzina(koniecSwiecy(wiersz.ts), strefa)}
              </p>
            </>
          ) : (
            <p className="kino-drugorzedny">
              Cena chwilowo niedostępna (brak danych z przeglądu rynku).
            </p>
          )}
          {obserwowane?.ok ? (
            <FormularzKonta
              akcja={przelaczObserwowane}
              etykieta="Obserwowanie aktywa"
              przycisk={
                obserwowane.data.assets.includes(a.id)
                  ? "Usuń z obserwowanych"
                  : "Dodaj do obserwowanych"
              }
              testId="obserwowanie"
            >
              <input type="hidden" name="aktywo" value={a.id} />
            </FormularzKonta>
          ) : null}
        </header>

        <div className="kino-obserwatorium">
          <section
            className="kino-panel kino-panel--stozek"
            data-kino-panel
            aria-labelledby="scenariusze-tytul"
          >
            <h2 id="scenariusze-tytul" className="kino-h3">
              Scenariusze ceny na 24 h
            </h2>
            {stozek && aktualna && historia ? (
              <>
                <p className="kino-drugorzedny">
                  Każda cząstka to jeden możliwy scenariusz ceny {a.symbol} za 24 h; gęstsza mgła =
                  bardziej prawdopodobny. Pasmo 5–95% z kwantyli oceny z{" "}
                  {czas(aktualna.as_of, strefa)}, po lewej cena z ostatnich 72 h.
                </p>
                <StozekKino
                  zamkniecia={stozek.zamkniecia}
                  zamkniecie={stozek.zamkniecie}
                  q={stozek.q}
                />
                <div data-kino-zapas hidden>
                  <StozekScenariuszy
                    historia={historia}
                    kwantyle={stozek.q}
                    asOf={aktualna.as_of}
                    opis={false}
                  />
                </div>
                {/* liczby słowami zawsze widoczne: z WebGL wykres ECharts jest ukryty */}
                <OpisStozka ceny={cenyScenariuszy(stozek.zamkniecie, stozek.q)} />
              </>
            ) : (
              <StanBrakDanych
                tytul="Brak scenariuszy dla tego aktywa"
                powod={
                  aktualna
                    ? aktualna.quantiles
                      ? `Brak ceny z chwili oceny (świeca kończąca się ${czas(aktualna.as_of, strefa)}), więc stożka nie da się zaczepić w cenie z tej chwili.`
                      : "Aktualna ocena nie zawiera przedziałów zwrotu."
                    : "Scenariusze pojawią się razem z aktualną oceną łączną."
                }
              />
            )}
          </section>
          <div className="kino-kolumna">
            <div className="kino-panel" data-kino-panel>
              {ocena.ok || brakOceny ? (
                <KartaOceny
                  ocena={ocena.ok ? ocena.data : null}
                  teraz={teraz}
                  liczbaAgentow={KOLEJNOSC_AGENTOW.length}
                  strefa={strefa}
                />
              ) : (
                <StanBledu blad={ocena.blad} sekcja="Ocena łączna" />
              )}
            </div>
            <div className="kino-panel" data-kino-panel>
              <PasekRyzyka ryzyko={aktualna?.risk ?? null} />
            </div>
            {aktualna && aktualna.messages.length > 0 ? (
              <section
                className="kino-panel stos-maly"
                data-kino-panel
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

        <div className="kino-panel kino-panel--wykres" data-kino-panel>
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

        <section
          className="kino-panel stos"
          data-kino-panel
          aria-labelledby="narracja-tytul"
          data-testid="sekcja-narracji"
        >
          <h2 id="narracja-tytul" className="kino-h3">
            Ocena słowami
          </h2>
          {narracja.ok ? (
            <KartyNarracji
              narracja={narracja.data}
              dowody={dowody.ok ? dowody.data.items : []}
              strefa={strefa}
            />
          ) : narracja.blad.status === 404 ? (
            <StanBrakDanych
              tytul="Brak opisu słowami"
              powod="Opis słowami powstaje po każdej nowej ocenie łącznej; dla bieżącej oceny jeszcze go nie ma."
            />
          ) : (
            <StanBledu blad={narracja.blad} sekcja="Ocena słowami" />
          )}
        </section>

        <section
          className="kino-panel stos"
          data-kino-panel
          aria-labelledby="dlaczego-tytul"
          data-testid="sekcja-dlaczego"
        >
          <h2 id="dlaczego-tytul" className="kino-h3">
            Dlaczego? Wyjaśnienie prognozy modelu ML
          </h2>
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

        <section className="kino-panel kino-agenci" data-kino-panel aria-labelledby="agenci-tytul">
          <h2 id="agenci-tytul" className="kino-h3">
            Co mówią agenci
          </h2>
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
                      strefa={strefa}
                    />
                  );
                })}
              </div>
            </>
          )}
        </section>
      </div>
      <MiejsceSceny
        miejsce="obserwatorium"
        podpis={a.symbol}
        dane={{ ryzyko: aktualna?.risk.level ?? null, stozek, czasDanych }}
      />
    </>
  );
}
