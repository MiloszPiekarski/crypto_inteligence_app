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
import { SuroweLiczby } from "@/components/SuroweLiczby";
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
import { KOLEJNOSC_AGENTOW } from "@/lib/etykiety";
import { cena, czas, godzina, koniecSwiecy } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { jakoscDanychN, napisyBiura, wstaw } from "@/lib/napisy";
import { cenyScenariuszy, czyAktualna, historiaDoOceny } from "@/lib/ocena";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { surowe } from "@/lib/quant";
import { daneDlaApi } from "@/lib/sesja";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";
import { kapitalZCiasteczka } from "@/lib/sygnaly";
import { CIASTECZKO_TRYBU, trybZCiasteczka } from "@/lib/tryb";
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
  const [aktywo, { s }] = await Promise.all([
    Promise.race([pobierzAktywo(id), poCzasie(TYTUL_CZEKA_MS)]),
    slownik(),
  ]);
  if (!aktywo) return { title: s.aktywo.strona.tytul };
  if (aktywo.ok) return { title: `${aktywo.data.symbol} · ${aktywo.data.name}` };
  return { title: aktywo.blad.status === 404 ? s.brak.tytul : s.aktywo.strona.tytul };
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
  const [strefa, { jezyk, s }] = await Promise.all([strefaZadania(), slownik()]);
  const jf = jezyk;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa, jezyk);
  const n = s.aktywo.strona;
  const t = s.aktywo;
  const e = s.etykiety;
  const sala = s.rama;

  if (!aktywo.ok) {
    if (aktywo.blad.status === 404) notFound();
    return (
      <>
        <div data-widok="aktywa" className="kino-tresc">
          <header className="kino-tytul">
            <Pokoj typ="aktywa" napisy={sala} />
            <p className="kino-kicker">{n.tytul}</p>
            <h1 className="kino-h1">{n.tytul}</h1>
          </header>
          <div className="kino-panel" data-kino-panel>
            <StanBledu blad={aktywo.blad} sekcja={n.sekcjaDane} />
          </div>
        </div>
        <MiejsceSceny miejsce="obserwatorium" dane={{ ryzyko: null, stozek: null, czasDanych }} />
      </>
    );
  }

  const a = aktywo.data;
  // kapitał i ryzyko na transakcję z Mojego konta (ciasteczko, E19b S3); bez nich plan bez ilości
  const ciasteczka = await cookies();
  const kapital = kapitalZCiasteczka(ciasteczka.get("gc_kapital")?.value);
  // tryb zaawansowany (E12-2, persona quant): panel „Surowe liczby” pod agentami
  const tryb = trybZCiasteczka(ciasteczka.get(CIASTECZKO_TRYBU)?.value);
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
        <nav aria-label={n.okruszki}>
          <ol className="okruszki kino-okruszki">
            <li>
              <Link href="/rynek">{n.rynek}</Link>
            </li>
            <li aria-current="page">{a.symbol}</li>
          </ol>
        </nav>
        <header className="kino-tytul">
          <Pokoj typ="aktywa" napisy={sala} />
          <p className="kino-kicker">{n.tytul}</p>
          <h1 className="kino-h1">
            {a.symbol} <span className="kino-h1__dopisek">{a.name}</span>
          </h1>
          {wiersz ? (
            <dl className="wynik-notowanie liczby">
              <div>
                <dt>{n.cena}</dt>
                <dd data-testid="cena-aktywa">{cena(wiersz.close, jf)} USDT</dd>
              </div>
              <div>
                <dt>{n.zmiana24}</dt>
                <dd>
                  <ZmianaProcentowa wartosc={wiersz.change_24h} jezyk={jf} />
                </dd>
              </div>
              <div>
                <dt>{wstaw(n.dane, { stan: jakoscDanychN(e, wiersz.dq_status) })}</dt>
                <dd>
                  {wstaw(n.cenaZGodziny, {
                    od: czas(wiersz.ts, strefa, jf),
                    do: godzina(koniecSwiecy(wiersz.ts), strefa, jf),
                  })}
                </dd>
              </div>
              {historia && historia.length > 1 ? (
                <div>
                  <dt>{wstaw(n.historia, { n: String(historia.length) })}</dt>
                  <dd>
                    <LiniaCen ceny={historia.map((s) => s.close)} />
                  </dd>
                </div>
              ) : null}
            </dl>
          ) : (
            <p className="kino-drugorzedny">{n.cenaNiedostepna}</p>
          )}
          {obserwowane?.ok ? (
            <FormularzKonta
              akcja={przelaczObserwowane}
              etykieta={n.obserwowanie}
              przycisk={obserwowane.data.assets.includes(a.id) ? n.usun : n.dodaj}
              testId="obserwowanie"
            >
              <input type="hidden" name="aktywo" value={a.id} />
            </FormularzKonta>
          ) : null}
        </header>
        <Spis
          etykieta={n.spis}
          sekcje={[
            ["scenariusze-tytul", n.spisScenariusze],
            ["narracja-tytul", n.spisNarracja],
            ["dlaczego-tytul", n.spisWyjasnienie],
            ["agenci-tytul", n.spisAgenci],
          ]}
        />

        <div className="kino-trzy">
          <div className="kino-panel" data-kino-panel>
            {ocena.ok || brakOceny ? (
              <KartaOceny
                jezyk={jf}
                ocena={ocena.ok ? ocena.data : null}
                teraz={teraz}
                liczbaAgentow={KOLEJNOSC_AGENTOW.length}
                strefa={strefa}
                napisy={t.ocena}
                etykiety={e}
              />
            ) : (
              <StanBledu blad={ocena.blad} sekcja={n.sekcjaOcena} />
            )}
          </div>
          <div className="kino-panel" data-kino-panel>
            <PasekRyzyka
              jezyk={jf}
              ryzyko={aktualna?.risk ?? null}
              zmiennosc={
                perspektywa.ok && perspektywa.data.assessment_id === aktualna?.assessment_id
                  ? perspektywa.data.volatility
                  : null
              }
              napisy={t.ryzyko}
              etykiety={e}
            />
          </div>
          {aktualna && aktualna.messages.length > 0 ? (
            <section
              className="kino-panel stos-maly"
              data-kino-panel
              aria-label={n.komunikaty}
              data-testid="komunikaty"
            >
              {aktualna.messages.map((m) => (
                <KomunikatOstrzegawczy
                  key={m.id}
                  rodzaj={m.kind}
                  tekst={m.text}
                  napisy={t.komunikat}
                />
              ))}
            </section>
          ) : null}
        </div>

        {sygnal.ok ? (
          <PlanTransakcji dane={sygnal.data} strefa={strefa} kapital={kapital} />
        ) : sygnal.blad.status !== 404 ? (
          <section className="kino-panel" data-kino-panel aria-labelledby="plan-tytul">
            <h2 id="plan-tytul" className="kino-h3">
              {n.plan}
            </h2>
            <StanBledu blad={sygnal.blad} sekcja={n.plan} />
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
              {n.sciezki}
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
            jezyk={jf}
            symbol={a.symbol}
            ocena={aktualna}
            zamkniecie={stozek?.zamkniecie ?? null}
            dowody={dowody.ok ? dowody.data.items : []}
            perspektywa={perspektywa.ok ? perspektywa.data : null}
            napisy={t.perspektywa}
            etykiety={e}
          />
        ) : null}

        {wahania.ok ? <PrognozaWahan dane={wahania.data} symbol={a.symbol} /> : null}

        <section
          className="kino-panel kino-panel--stozek"
          data-kino-panel
          aria-labelledby="scenariusze-tytul"
        >
          <h2 id="scenariusze-tytul" className="kino-h3">
            {n.scenariuszeTytul}
          </h2>
          {stozek && aktualna && historia ? (
            <>
              <p className="kino-drugorzedny">
                {wstaw(n.scenariuszeOpis, {
                  symbol: a.symbol,
                  czas: czas(aktualna.as_of, strefa, jf),
                })}
              </p>
              <StozekKino
                zamkniecia={stozek.zamkniecia}
                zamkniecie={stozek.zamkniecie}
                q={stozek.q}
                symbol={a.symbol}
                napisy={t.stozek}
              />
              <div data-kino-zapas hidden>
                <StozekScenariuszy
                  historia={historia}
                  kwantyle={stozek.q}
                  asOf={aktualna.as_of}
                  opis={false}
                  napisy={t.stozek}
                />
              </div>
              {/* liczby słowami zawsze widoczne: z WebGL wykres ECharts jest ukryty */}
              <OpisStozka ceny={cenyScenariuszy(stozek.zamkniecie, stozek.q)} napisy={t.stozek} />
            </>
          ) : (
            <StanBrakDanych
              tytul={n.brakCenTytul}
              powod={
                aktualna
                  ? aktualna.quantiles
                    ? wstaw(n.brakCenBezCeny, { czas: czas(aktualna.as_of, strefa, jf) })
                    : n.brakCenBezZakresu
                  : n.brakCenBezOceny
              }
            />
          )}
        </section>

        <div className="kino-panel kino-panel--wykres" data-kino-panel>
          {!swiece.ok ? (
            <StanBledu blad={swiece.blad} sekcja={n.sekcjaWykres} />
          ) : swiece.data.items.length === 0 ? (
            <section className="stos" aria-labelledby="wykres-pusty">
              <h2 id="wykres-pusty">{wstaw(t.wykres.tytul, { symbol: a.symbol })}</h2>
              <StanBrakDanych tytul={n.brakDanych} powod={n.brakSwiec} />
            </section>
          ) : (
            <WykresCeny
              symbol={a.symbol}
              interwal={interwal}
              swiece={swiece.data.items}
              wskazniki={wskazniki.ok ? wskazniki.data.items : null}
              napisy={t.wykres}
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
            {n.narracjaTytul}
          </h2>
          {narracja.ok ? (
            <KartyNarracji
              jezyk={jf}
              narracja={narracja.data}
              dowody={dowody.ok ? dowody.data.items : []}
              strefa={strefa}
              napisy={t.narracja}
              etykiety={e}
            />
          ) : narracja.blad.status === 404 ? (
            <StanBrakDanych tytul={n.brakNarracjiTytul} powod={n.brakNarracji} />
          ) : (
            <StanBledu blad={narracja.blad} sekcja={n.narracjaTytul} />
          )}
        </section>

        <section
          className="kino-panel stos"
          data-kino-panel
          aria-labelledby="dlaczego-tytul"
          data-testid="sekcja-dlaczego"
        >
          <h2 id="dlaczego-tytul" className="kino-h3">
            {n.dlaczegoTytul}
          </h2>
          {wyjasnienie.ok ? (
            <WyjasnienieShap
              wyjasnienie={wyjasnienie.data}
              napisy={t.shap}
              etykiety={e}
              jezyk={jezyk}
            />
          ) : wyjasnienie.blad.status === 404 ? (
            <StanBrakDanych tytul={n.brakWyjasnieniaTytul} powod={n.brakWyjasnienia} />
          ) : (
            <StanBledu blad={wyjasnienie.blad} sekcja={n.sekcjaWyjasnienie} />
          )}
        </section>

        <section className="kino-panel kino-agenci" data-kino-panel aria-labelledby="agenci-tytul">
          <h2 id="agenci-tytul" className="kino-h3">
            {n.agenciTytul}
          </h2>
          {!dowody.ok ? (
            <StanBledu blad={dowody.blad} sekcja={n.sekcjaDowody} />
          ) : (
            <>
              <LinaAgentow
                jezyk={jf}
                dowody={dowody.data.items}
                ocena={aktualna}
                napisy={t.lina}
                etykiety={e}
              />
              <Pracownia napisy={napisyBiura(s)} />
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
                      napisy={t.agent}
                      etykiety={e}
                      jezyk={jezyk}
                    />
                  );
                })}
              </div>
            </>
          )}
        </section>

        <SuroweLiczby
          tryb={tryb}
          symbol={a.symbol}
          dane={surowe(aktualna, dowody.ok ? dowody.data.items : [])}
          bladDowodow={
            dowody.ok ? null : <StanBledu blad={dowody.blad} sekcja={t.quant.sekcjaDowody} />
          }
          zastrzezenie={s.porada.tekst}
          strefa={strefa}
          jezyk={jf}
          napisy={t.quant}
        />
      </div>
      <MiejsceSceny
        miejsce="obserwatorium"
        podpis={a.symbol}
        dane={{ ryzyko: aktualna?.risk.level ?? null, stozek, czasDanych }}
      />
    </>
  );
}
