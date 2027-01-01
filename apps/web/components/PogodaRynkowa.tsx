import { Fragment } from "react";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import type { Wynik } from "@/lib/api";
import { WERDYKT } from "@/lib/etykiety";
import { czas } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { czesciTytulu } from "@/lib/mozg";
import { type NapisyEtykiet, rezimN, werdyktN, wstaw } from "@/lib/napisy";
import {
  nazwaZrodlaN,
  type Pogoda,
  udzial,
  wiadomosci,
  zdaniePrzewagi,
  zdanieStanu,
} from "@/lib/pogoda";
import type { BrainDataStatus } from "@/lib/typy";
import type pl from "@/messages/pl.json";

// E12-4 (rozmowa 07): Pogoda rynkowa i najnowsze wiadomości na Przeglądzie rynku. Komponenty
// serwerowe bez JS klienta (budżet G12p3), wspólne klasy sceny, bez własnych kolorów i animacji
// (docs/frontend-kinowy/spojnosc.md). Odnośniki jako zwykłe `<a>`: przejście i tak prowadzi scena
// (przechwytuje kliknięcia w `Scena.tsx`), a `next/link` to komponent kliencki do hydratacji
// przy każdej z kilkudziesięciu par (Lighthouse na telefonie). Liczby i zdania z lib/pogoda.ts (testy w lib/pogoda.test.ts).

type NapisyPogody = (typeof pl)["rynek"]["pogoda"];
type NapisyWiadomosci = (typeof pl)["rynek"]["wiadomosci"];

export function PogodaRynkowa({
  p,
  napisy: n,
  etykiety: e,
  jezyk,
}: {
  p: Pogoda;
  napisy: NapisyPogody;
  etykiety: NapisyEtykiet;
  jezyk: Jezyk;
}) {
  const stan = zdanieStanu(p, (r) => rezimN(e, r), jezyk);
  const przewaga = zdaniePrzewagi(p, jezyk);
  return (
    <section
      className="kino-panel kino-panel--pozniej stos"
      data-kino-panel
      data-testid="pogoda-rynkowa"
      aria-labelledby="pogoda-rynkowa-tytul"
    >
      <h2 id="pogoda-rynkowa-tytul">{n.tytul}</h2>
      {stan === null ? (
        <StanBrakDanych tytul={n.brakTytul} powod={n.brakPowod} />
      ) : (
        <>
          <p className="kino-lead" data-testid="pogoda-zdanie">
            {stan} {przewaga}
          </p>
          <p className="kino-drugorzedny">{n.opis}</p>
          <div className="wynik-siatka">
            {p.stany.map((g) => (
              <div className="karta" key={g.rezim} data-rezim={g.rezim}>
                <div className="stos-maly">
                  <p className="etykieta-karty">{rezimN(e, g.rezim)}</p>
                  <p className="liczby">{udzial(g.pary.length, p.zOcena, jezyk)}</p>
                  <Pary pary={g.pary} opis={rezimN(e, g.rezim)} szablon={n.pole} />
                </div>
              </div>
            ))}
            {p.bezStanu.length > 0 ? (
              <div className="karta" data-rezim="brak">
                <div className="stos-maly">
                  <p className="etykieta-karty">{n.bezStanu}</p>
                  <p className="liczby">{udzial(p.bezStanu.length, p.zOcena, jezyk)}</p>
                  <Pary pary={p.bezStanu} opis={n.bezStanu} szablon={n.pole} />
                </div>
              </div>
            ) : null}
            {p.przewaga.length > 0 ? (
              <div className="karta" data-testid="pogoda-przewaga">
                <div className="stos-maly">
                  <p className="etykieta-karty">{n.przewagaTytul}</p>
                  <p className="liczby">{udzial(p.przewaga.length, p.zOcena, jezyk)}</p>
                  <div className="mapa-zmian__pola">
                    {p.przewaga.map((x) => (
                      <a
                        key={x.id}
                        href={`/aktywa/${x.id}`}
                        aria-label={wstaw(n.pole, {
                          symbol: x.symbol,
                          stan: werdyktN(e, x.kierunek),
                        })}
                        className={`pole-zmiany pole-zmiany--${x.kierunek === "up" ? "wzrost" : "spadek"}`}
                      >
                        <strong>{x.symbol}</strong>
                        <span aria-hidden="true">{WERDYKT[x.kierunek].znak}</span>
                      </a>
                    ))}
                  </div>
                  <p className="kino-drugorzedny">{n.przewagaOpis}</p>
                </div>
              </div>
            ) : null}
          </div>
          {p.bezOceny > 0 ? (
            <p className="kino-drugorzedny">{wstaw(n.bezOceny, { n: String(p.bezOceny) })}</p>
          ) : null}
        </>
      )}
    </section>
  );
}

function Pary({
  pary,
  opis,
  szablon,
}: {
  pary: { id: string; symbol: string }[];
  opis: string;
  szablon: string;
}) {
  // zwykła lista w zdaniu zamiast kafli: kilkadziesiąt par bez siatki i bez dodatkowych
  // elementów (mniej pracy stylów i układu przy wczytaniu, Lighthouse na telefonie)
  return (
    <p>
      {pary.map((x, i) => (
        <Fragment key={x.id}>
          {i > 0 ? ", " : null}
          <a href={`/aktywa/${x.id}`} aria-label={wstaw(szablon, { symbol: x.symbol, stan: opis })}>
            {x.symbol}
          </a>
        </Fragment>
      ))}
    </p>
  );
}

/** Najnowsze nagłówki z `GET /v1/brain/data-status` (zbieranie RSS, Mózg AI M1) bez oceny
 * i bez modelu językowego; tytuły to treść z API (`data-z-api`), odnośniki tylko https. */
export function NajnowszeWiadomosci({
  wynik,
  napisy: n,
  strefa,
  jezyk,
}: {
  wynik: Wynik<BrainDataStatus>;
  napisy: NapisyWiadomosci;
  strefa: string;
  jezyk: Jezyk;
}) {
  const lista = wynik.ok ? wiadomosci(wynik.data) : [];
  return (
    <section
      className="kino-panel kino-panel--pozniej stos"
      data-kino-panel
      data-testid="wiadomosci"
      aria-labelledby="wiadomosci-tytul"
    >
      <h2 id="wiadomosci-tytul">{n.tytul}</h2>
      <p className="kino-drugorzedny">{n.opis}</p>
      {!wynik.ok ? (
        <StanBledu blad={wynik.blad} sekcja={n.sekcjaBledu} />
      ) : lista.length === 0 ? (
        <StanBrakDanych tytul={n.brakTytul} powod={n.brakPowod} />
      ) : (
        <>
          {wynik.data.news_available && !wynik.data.news_fresh ? (
            <p data-testid="wiadomosci-nieaktualne">
              {n.nieaktualne}{" "}
              {wynik.data.news_updated_at
                ? wstaw(n.ostatnio, { czas: czas(wynik.data.news_updated_at, strefa, jezyk) })
                : null}
            </p>
          ) : null}
          <ul className="stos-maly" data-testid="lista-wiadomosci">
            {lista.map((w) => (
              <li key={`${w.zrodlo}-${w.kiedy}-${w.tytul}-${w.adres ?? ""}`}>
                {w.adres ? (
                  <a href={w.adres} target="_blank" rel="noopener noreferrer nofollow" data-z-api>
                    <Tytul tytul={w.tytul} />
                  </a>
                ) : (
                  <span data-z-api>
                    <Tytul tytul={w.tytul} />
                  </span>
                )}{" "}
                <span className="drugorzedny">
                  ({nazwaZrodlaN(n.zrodla, w.zrodlo)}, {czas(w.kiedy, strefa, jezyk)})
                </span>
              </li>
            ))}
          </ul>
          <p>
            <a href="/mozg">{n.wiecej}</a>
          </p>
        </>
      )}
    </section>
  );
}

// Długie ciągi bez spacji dostają miejsca łamania (czesciTytulu z lib/mozg.ts), żeby tytuł
// nie poszerzał strony na telefonie.
function Tytul({ tytul }: { tytul: string }) {
  return czesciTytulu(tytul).map((czesc, i, wszystkie) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: stała lista części jednego tytułu, bez zmiany kolejności
    <Fragment key={i}>
      {czesc}
      {i < wszystkie.length - 1 ? <wbr /> : null}
    </Fragment>
  ));
}
