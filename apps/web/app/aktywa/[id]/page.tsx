import type { Metadata } from "next";
import { cookies } from "next/headers";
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
import { Pokoj } from "@/components/kino/Pokoj";
import { Pracownia } from "@/components/kino/Pracownia";
import { Spis } from "@/components/kino/Spis";
import { StozekKino } from "@/components/kino/StozekKino";
import { LiniaCen } from "@/components/kino/Wskazniki";
import { LinaAgentow } from "@/components/LinaAgentow";
import { PasekRyzyka } from "@/components/PasekRyzyka";
import { PerspektywaCeny } from "@/components/PerspektywaCeny";
import { PlanTransakcji } from "@/components/PlanTransakcji";
import { PrognozaWahan } from "@/components/PrognozaWahan";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { OpisStozka, StozekScenariuszy } from "@/components/StozekScenariuszy";
import { WyjasnienieShap } from "@/components/WyjasnienieShap";
import { WykresCeny } from "@/components/WykresCeny";
import { WykresPrzyszlosci } from "@/components/WykresPrzyszlosci";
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
  pobierzPerspektywe,
  pobierzPrzeglad,
  pobierzPrzyszlosc,
  pobierzSwiece,
  pobierzSygnalAktywa,
  pobierzWahania,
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
import { kapitalZCiasteczka } from "@/lib/sygnaly";
import type { Timeframe } from "@/lib/typy";
import { swieceRosnaco } from "@/lib/wykresy";

// Strona aktywa w scenie (wizja „Grań”, docs/frontend-kinowy/wizja.md; wewnętrzna nazwa
// miejsca: „obserwatorium”). Od poprawek interfejsu 10.12.2026 (punkt 5) na górze „Co może się
// stać w ciągu 24 h”: zakres ceny, szanse ruchu o więcej niż 5%, wahania, stan rynku, zły dzień
// i podobne sytuacje z historii; potem możliwe ceny (stożek z cząstek na całą szerokość),
// kierunek, ryzyko, wykres, ocena słowami, „Dlaczego?” i agenci. Te same punkty API i stany.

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
    perspektywa,
    ocena,
    dowody,
    agenci,
    wyjasnienie,
    narracja,
    sygnal,
    przyszloscDzien,
    przyszloscTydzien,
    wahania,
    ...metryki
  ] = await Promise.all([
    pobierzAktywo(id),
    pobierzPrzeglad(),
    pobierzSwiece(id, interwal),
    pobierzWskazniki(id, interwal),
    pobierzSwiece(id, "1h"),
    pobierzPerspektywe(id),
    pobierzOcene(id),
    pobierzDowody(id),
    pobierzAgentow(),
    pobierzWyjasnienie(id),
    pobierzNarracje(id),
    pobierzSygnalAktywa(id),
    pobierzPrzyszlosc(id, "24h"),
    pobierzPrzyszlosc(id, "7d"),
    pobierzWahania(id),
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
        <div data-widok="aktywa" className="kino-tresc">
          <header className="kino-tytul">
            <Pokoj typ="aktywa" />
            <p className="kino-kicker">Aktywo</p>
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
  // kapitał i ryzyko na transakcję z Mojego konta (ciasteczko, E19b S3); bez nich plan bez ilości
  const kapital = kapitalZCiasteczka((await cookies()).get("gc_kapital")?.value);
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
      <div data-widok="aktywa" className="kino-tresc">
        <nav aria-label="Okruszki">
          <ol className="okruszki kino-okruszki">
            <li>
              <Link href="/rynek">Przegląd rynku</Link>
            </li>
            <li aria-current="page">{a.symbol}</li>
          </ol>
        </nav>
        <header className="kino-tytul">
          <Pokoj typ="aktywa" />
          <p className="kino-kicker">Aktywo</p>
          <h1 className="kino-h1">
            {a.symbol} <span className="kino-h1__dopisek">{a.name}</span>
          </h1>
          {wiersz ? (
            <dl className="wynik-notowanie liczby">
              <div>
                <dt>Cena</dt>
                <dd data-testid="cena-aktywa">{cena(wiersz.close)} USDT</dd>
              </div>
              <div>
                <dt>zmiana 24 h</dt>
                <dd>
                  <ZmianaProcentowa wartosc={wiersz.change_24h} />
                </dd>
              </div>
              <div>
                <dt>Dane: {jakoscDanych(wiersz.dq_status)}</dt>
                <dd>
                  cena z godziny {czas(wiersz.ts, strefa)}–
                  {godzina(koniecSwiecy(wiersz.ts), strefa)}
                </dd>
              </div>
              {historia && historia.length > 1 ? (
                <div>
                  <dt>Historia do oceny · {historia.length} świec 1 h</dt>
                  <dd>
                    <LiniaCen ceny={historia.map((s) => s.close)} />
                  </dd>
                </div>
              ) : null}
            </dl>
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
        <Spis
          sekcje={[
            ["scenariusze-tytul", "Scenariusze"],
            ["narracja-tytul", "Ocena słowami"],
            ["dlaczego-tytul", "Wyjaśnienie"],
            ["agenci-tytul", "Agenci"],
          ]}
        />

        <div className="kino-trzy">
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
            <PasekRyzyka
              ryzyko={aktualna?.risk ?? null}
              zmiennosc={
                perspektywa.ok && perspektywa.data.assessment_id === aktualna?.assessment_id
                  ? perspektywa.data.volatility
                  : null
              }
            />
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

        {sygnal.ok ? (
          <PlanTransakcji dane={sygnal.data} strefa={strefa} kapital={kapital} />
        ) : sygnal.blad.status !== 404 ? (
          <section className="kino-panel" data-kino-panel aria-labelledby="plan-tytul">
            <h2 id="plan-tytul" className="kino-h3">
              Plan transakcji
            </h2>
            <StanBledu blad={sygnal.blad} sekcja="Plan transakcji" />
          </section>
        ) : null}

        {przyszloscDzien.ok || przyszloscTydzien.ok ? (
          <section
            className="kino-panel stos"
            data-kino-panel
            aria-labelledby="sciezki-tytul"
            data-testid="panel-przyszlosc"
          >
            <h2 id="sciezki-tytul" className="kino-h3">
              Możliwe ścieżki ceny i kalkulator stopu
            </h2>
            <WykresPrzyszlosci
              dzien={przyszloscDzien.ok ? przyszloscDzien.data : null}
              tydzien={przyszloscTydzien.ok ? przyszloscTydzien.data : null}
              sygnal={sygnal.ok ? (sygnal.data.signal ?? null) : null}
            />
          </section>
        ) : null}

        {aktualna ? (
          <PerspektywaCeny
            symbol={a.symbol}
            ocena={aktualna}
            zamkniecie={stozek?.zamkniecie ?? null}
            dowody={dowody.ok ? dowody.data.items : []}
            perspektywa={perspektywa.ok ? perspektywa.data : null}
          />
        ) : null}

        {wahania.ok ? <PrognozaWahan dane={wahania.data} symbol={a.symbol} /> : null}

        <section
          className="kino-panel kino-panel--stozek"
          data-kino-panel
          aria-labelledby="scenariusze-tytul"
        >
          <h2 id="scenariusze-tytul" className="kino-h3">
            Możliwe ceny za 24 h
          </h2>
          {stozek && aktualna && historia ? (
            <>
              <p className="kino-drugorzedny">
                Po lewej cena {a.symbol} z ostatnich 3 dni, po prawej możliwe ceny za 24 h według
                modelu (ocena z {czas(aktualna.as_of, strefa)}).
              </p>
              <StozekKino
                zamkniecia={stozek.zamkniecia}
                zamkniecie={stozek.zamkniecie}
                q={stozek.q}
                symbol={a.symbol}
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
              tytul="Brak możliwych cen dla tego aktywa"
              powod={
                aktualna
                  ? aktualna.quantiles
                    ? `Brak ceny z chwili oceny (godzina kończąca się ${czas(aktualna.as_of, strefa)}), więc nie da się pokazać możliwych cen od tej chwili.`
                    : "Aktualna ocena nie zawiera zakresu możliwych zmian ceny."
                  : "Możliwe ceny pojawią się razem z aktualną oceną."
              }
            />
          )}
        </section>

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
            Dlaczego model tak ocenia?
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
              <Pracownia />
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
