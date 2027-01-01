import type { Metadata } from "next";
import Link from "next/link";
import { GranZmian } from "@/components/kino/GranZmian";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { Podpowiedz } from "@/components/Podpowiedz";
import { NajnowszeWiadomosci, PogodaRynkowa } from "@/components/PogodaRynkowa";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { pobierzDaneMozgu, pobierzOcene, pobierzPrzeglad, pobierzSygnaly } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { czas, godzina, koniecSwiecy, zmiana } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { kolejnoscGrani } from "@/lib/kino/uklad";
import { rezimN, wstaw } from "@/lib/napisy";
import { czyAktualna } from "@/lib/ocena";
import { pogoda } from "@/lib/pogoda";
import { podsumowanie, wiersze, zdaniaRynku } from "@/lib/przeglad";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";

// Przegląd rynku w scenie (wizja „Grań”, docs/frontend-kinowy/wizja.md; wewnętrzna nazwa
// miejsca: „panorama”). Od poprawek interfejsu 10.12.2026 pod adresem `/rynek` (strona główna
// jest pod `/`, stare `/?szukaj=` przekierowuje next.config.ts), bez intro i bez legendy sceny:
// na górze podsumowanie rynku zwykłym językiem. Dane z tych samych punktów API.
// Napisy w języku interfejsu (E12, EN część 2): słownik `rynek` (messages/*.json), komponenty
// klienckie dostają gotowe teksty we właściwościach.

export async function generateMetadata(): Promise<Metadata> {
  const { s } = await slownik();
  return { title: { absolute: pageTitle(s.rynek.tytul) } };
}

export default async function PrzegladRynku({
  searchParams,
}: {
  searchParams: Promise<{ szukaj?: string | string[] }>;
}) {
  const { szukaj } = await searchParams;
  const fraza = typeof szukaj === "string" ? szukaj.slice(0, 40) : "";
  const teraz = new Date();
  const [strefa, { jezyk, s }] = await Promise.all([strefaZadania(), slownik()]);
  const jf = jezyk;
  const n = s.rynek;
  const e = s.etykiety;
  // E12-4: wiadomości z tego samego punktu API co zakładka Mózg AI (zbieranie RSS, M1)
  const [przeglad, sygnalyTeraz, daneMozgu] = await Promise.all([
    pobierzPrzeglad(),
    pobierzSygnaly(),
    pobierzDaneMozgu(),
  ]);
  // kolumna „Sygnał” (E19b): aktywne i otwarte sygnały; błąd sygnałów = same kreski
  const sygnaly: Record<string, "long" | "short"> = Object.fromEntries(
    (sygnalyTeraz.ok ? sygnalyTeraz.data.signals : []).map((s) => [s.asset, s.side]),
  );
  // recenzja S26, W5: typ bez potwierdzenia na żywo oznaczony także w tabeli
  const testowe = new Set(
    (sygnalyTeraz.ok ? sygnalyTeraz.data.signals : [])
      .filter((s) => s.type_status === "testowy")
      .map((s) => s.asset),
  );
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const btc = przeglad.ok ? przeglad.data.items.find((i) => i.asset.symbol === "BTC") : undefined;

  // wiatr sceny = ryzyko z aktualnej oceny BTC (ta sama ocena co na stronie aktywa)
  const ocena = btc ? await pobierzOcene(btc.asset.id) : null;
  const aktualna = ocena?.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa, jezyk);
  const ryzykoBtc = aktualna?.risk.level ?? null;
  // grań rynku: pary z danymi o zmianie 24 h, od największego wzrostu (jak „Grań rynku”)
  const gran = kolejnoscGrani(w);
  const mapa = gran.flatMap(({ id, symbol, zmiana: ruch, wyszarzony }) =>
    ruch === null || wyszarzony ? [] : [{ id, symbol, ...zmiana(ruch, 2, jf) }],
  );
  const ruchBtc = mapa.find((para) => para.symbol === "BTC");
  const zOcena = p ? p.pary - p.bezOceny : 0;
  // światło tła = stan rynku BTC z aktualnej oceny (scena bez opisu słowami, ADR-0010 „Zmiany”)
  const rezimBtc = p?.rezimBtc ?? null;

  const wiadomosciPanel = (
    <NajnowszeWiadomosci wynik={daneMozgu} napisy={n.wiadomosci} strefa={strefa} jezyk={jezyk} />
  );

  const panorama = (
    <div data-widok="rynek" className="kino-tresc">
      <header className="kino-tytul kino-tytul--scena">
        <Pokoj
          typ="rynek"
          napisy={{
            planBiura: s.rama.planBiura,
            doTresci: s.rama.doTresci,
            ilustracja: s.rama.ilustracja,
            sale: s.rama.sale,
          }}
        />
        <p className="kino-kicker">{n.kicker}</p>
        <h1 className="kino-h1">{n.tytul}</h1>
        {p ? (
          <>
            <div className="wynik-siatka wynik-rynek" data-testid="zdanie-odpowiedz">
              {zdaniaRynku(p, p.rezimBtc ? rezimN(e, p.rezimBtc) : null, jezyk).map((z, i) => {
                const kierunek = p.rosnace + p.spadajace + p.bezZmiany > 0;
                const ruch = kierunek && i === 0;
                const ryzyko = zOcena > 0 && i === (kierunek ? 1 : 0);
                return (
                  <Karta
                    key={z}
                    ikona={ruch ? "rynek" : ryzyko ? "skaner" : "sygnaly"}
                    tytul={ruch ? n.kartaKierunek : ryzyko ? n.kartaRyzyko : n.kartaBitcoin}
                    miary={
                      ruch || ryzyko ? (
                        <dl className="bilans-liczby">
                          <div>
                            <dt>{ruch ? n.rosnace : e.ryzyko.niskie}</dt>
                            <dd>{ruch ? p.rosnace : p.ryzyko.niskie}</dd>
                          </div>
                          <div>
                            <dt>{ruch ? n.bezZmiany : e.ryzyko.podwyzszone}</dt>
                            <dd>{ruch ? p.bezZmiany : p.ryzyko.podwyższone}</dd>
                          </div>
                          <div>
                            <dt>{ruch ? n.spadajace : e.ryzyko.wysokie}</dt>
                            <dd>{ruch ? p.spadajace : p.ryzyko.wysokie}</dd>
                          </div>
                        </dl>
                      ) : ruchBtc ? (
                        <dl className="bilans-liczby">
                          <div>
                            <dt>BTC · 24 h</dt>
                            <dd>{ruchBtc.tekst}</dd>
                          </div>
                        </dl>
                      ) : null
                    }
                  >
                    {z}{" "}
                    {ruch ? (
                      <Pasek proporcje={[p.rosnace, 0, p.spadajace, p.bezZmiany]} />
                    ) : ryzyko ? (
                      <Pasek
                        proporcje={[p.ryzyko.niskie, p.ryzyko.podwyższone, p.ryzyko.wysokie, 0]}
                      />
                    ) : null}
                  </Karta>
                );
              })}
            </div>
            <p className="kino-drugorzedny">
              {n.daneNa}{" "}
              {ostatniaSwieca
                ? wstaw(n.ostatniaGodzina, {
                    czas: czas(koniecSwiecy(ostatniaSwieca), strefa, jf),
                    od: godzina(ostatniaSwieca, strefa, jf),
                    do: godzina(koniecSwiecy(ostatniaSwieca), strefa, jf),
                  })
                : n.czasNieznany}
            </p>
          </>
        ) : null}
      </header>
      {!przeglad.ok ? (
        <>
          <div className="kino-panel" data-kino-panel>
            <StanBledu blad={przeglad.blad} sekcja={n.sekcjaBledu} />
          </div>
          {/* to, co działa dalej: wiadomości mają osobne źródło; przy awarii obu jeden błąd */}
          {daneMozgu.ok ? wiadomosciPanel : null}
        </>
      ) : !p ? (
        <>
          <div className="kino-panel" data-kino-panel>
            <StanBrakDanych tytul={n.brakTytul} powod={n.brakPowod} />
          </div>
          {wiadomosciPanel}
        </>
      ) : (
        <>
          <div className="bilans-rynku">
            {mapa.length > 0 ? (
              <div className="mapa-zmian">
                <p>{n.mapa}</p>
                <div className="mapa-zmian__pola">
                  {mapa.map((para) => (
                    <Link
                      key={para.id}
                      aria-label={wstaw(n.mapaPole, { symbol: para.symbol, zmiana: para.tekst })}
                      href={`/aktywa/${para.id}`}
                      prefetch={false}
                      className={`pole-zmiany pole-zmiany--${para.kierunek}`}
                    >
                      <strong>{para.symbol}</strong>
                      <span>{para.tekst}</span>
                    </Link>
                  ))}
                </div>
              </div>
            ) : null}
            <section className="kino-statystyki" aria-label={n.podsumowanie}>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-rezim">
                <p className="kino-stat__etykieta">
                  {n.stanRynku} <Podpowiedz nazwa={e.wyjasnienie} tresc={n.stanRynkuOpis} />
                </p>
                {p.rezimBtc ? (
                  <p className="kino-stat__wartosc kino-stat__wartosc--slowo">
                    {rezimN(e, p.rezimBtc)}
                  </p>
                ) : (
                  <p className="kino-stat__brak">
                    {p.rezimBtcZnany ? n.nieRozpoznal : n.brakOcenyBtc}
                  </p>
                )}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-ryzyko">
                <p className="kino-stat__etykieta">
                  {n.ryzyko} <Podpowiedz nazwa={e.wyjasnienie} tresc={n.ryzykoOpis} />
                </p>
                {zOcena === 0 ? (
                  <p className="kino-stat__brak">{n.brakOcen}</p>
                ) : (
                  <dl className="licznik kino-licznik">
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--niskie"
                          aria-hidden="true"
                        />
                        {e.ryzyko.niskie}
                      </dt>
                      <dd className="liczby">{p.ryzyko.niskie}</dd>
                    </div>
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--podwyzszone"
                          aria-hidden="true"
                        />
                        {e.ryzyko.podwyzszone}
                      </dt>
                      <dd className="liczby">{p.ryzyko.podwyższone}</dd>
                    </div>
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--wysokie"
                          aria-hidden="true"
                        />
                        {e.ryzyko.wysokie}
                      </dt>
                      <dd className="liczby">{p.ryzyko.wysokie}</dd>
                    </div>
                  </dl>
                )}
                <Pasek
                  proporcje={[p.ryzyko.niskie, p.ryzyko.podwyższone, p.ryzyko.wysokie, p.bezOceny]}
                />
                {p.bezOceny > 0 && zOcena > 0 ? (
                  <p className="kino-stat__dopisek">
                    {wstaw(n.bezOceny, { n: String(p.bezOceny) })}
                  </p>
                ) : null}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-kierunek">
                <p className="kino-stat__etykieta">{n.kierunek}</p>
                <dl className="licznik kino-licznik">
                  <div>
                    <dt className="kierunek-wzrost">{n.rosnace}</dt>
                    <dd className="liczby">{p.rosnace}</dd>
                  </div>
                  <div>
                    <dt className="kierunek-spadek">{n.spadajace}</dt>
                    <dd className="liczby">{p.spadajace}</dd>
                  </div>
                  <div>
                    <dt className="kierunek-neutralny">{n.bezZmiany}</dt>
                    <dd className="liczby">{p.bezZmiany}</dd>
                  </div>
                </dl>
                <Pasek proporcje={[p.rosnace, 0, p.spadajace, p.bezZmiany + p.bezDanychZmiany]} />
                {p.bezDanychZmiany > 0 ? (
                  <p className="kino-stat__dopisek">
                    {wstaw(n.brakDanychZmiany, { n: String(p.bezDanychZmiany) })}
                  </p>
                ) : null}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-jakosc">
                <p className="kino-stat__etykieta">
                  {n.aktualne} <Podpowiedz nazwa={e.wyjasnienie} tresc={n.aktualneOpis} />
                </p>
                <p className="kino-stat__wartosc liczby">
                  {p.daneAktualne}
                  <span className="kino-stat__z">/{p.pary}</span>
                </p>
                <p className="kino-stat__dopisek">{n.parZDanymi}</p>
                <Pasek proporcje={[p.daneAktualne, 0, 0, p.pary - p.daneAktualne]} />
              </div>
            </section>
          </div>
          {gran.length > 0 ? (
            <section
              className="kino-panel kino-panel--gran"
              data-kino-panel
              aria-label={s.gran.tytul}
            >
              <GranZmian
                pary={gran}
                bezDanych={w.length - gran.length}
                napisy={{ ...s.gran, etykiety: e }}
                jezyk={jf}
              />
            </section>
          ) : null}
          <PogodaRynkowa p={pogoda(w)} napisy={n.pogoda} etykiety={e} jezyk={jezyk} />
          {wiadomosciPanel}
          <section
            className="kino-panel kino-panel--tabela kino-panel--pozniej"
            data-kino-panel
            aria-label={n.pary}
          >
            {/* klucz: nowa fraza z wyszukiwarki w nagłówku (ta sama zakładka, bez przeładowania)
                ustawia filtr tabeli od nowa */}
            <TabelaPrzegladu
              key={fraza}
              wiersze={w}
              napisy={{ ...s.tabela, etykiety: e }}
              jezyk={jezyk}
              szukaj={fraza}
              sygnaly={sygnaly}
              testowe={testowe}
            />
          </section>
        </>
      )}
    </div>
  );

  return (
    <>
      {panorama}
      {/* znacznik pogody dla kino.css (światło tła Panoramy); bez oceny BTC brak znacznika */}
      {rezimBtc ? <span data-kino-pogoda={rezimBtc} hidden /> : null}
      <MiejsceSceny
        miejsce="panorama"
        dane={{
          ryzyko: ryzykoBtc,
          stozek: null,
          czasDanych,
          gran: gran.length > 0 ? { zmiany: gran.map((x) => x.zmiana as number) } : null,
        }}
      />
    </>
  );
}

// Te same liczby są dostępne tekstowo w każdej karcie.
function Pasek({ proporcje }: { proporcje: [number, number, number, number] }) {
  const [dobre, ostrzezenia, slabe, pozostale] = proporcje;
  return (
    <span className="udzialy" aria-hidden="true">
      <i style={{ flexGrow: dobre }} />
      <i style={{ flexGrow: ostrzezenia }} />
      <i style={{ flexGrow: slabe }} />
      <i style={{ flexGrow: pozostale }} />
    </span>
  );
}
