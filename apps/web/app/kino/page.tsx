import type { Metadata } from "next";
import Link from "next/link";
import { BanerPorady } from "@/components/BanerPorady";
import { KartaOceny } from "@/components/KartaOceny";
import { Kino, type Widok } from "@/components/kino/Kino";
import { StozekKino } from "@/components/kino/StozekKino";
import { PasekRyzyka } from "@/components/PasekRyzyka";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { Stopka } from "@/components/Stopka";
import { StozekScenariuszy } from "@/components/StozekScenariuszy";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { pobierzOcene, pobierzPrzeglad, pobierzSwiece } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { jakoscDanych, KOLEJNOSC_AGENTOW, rezim } from "@/lib/etykiety";
import { cena, czasUTC, godzinaUTC, koniecSwiecy } from "@/lib/format";
import { czyAktualna, historiaDoOceny } from "@/lib/ocena";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { swieceRosnaco } from "@/lib/wykresy";
import "./kino.css";

// Prototyp kinowego frontendu (wizja „Grań”, docs/frontend-kinowy/wizja.md): intro z kozą,
// Panorama grani (Przegląd rynku) i Obserwatorium (Strona aktywa BTC) z przejściem
// cząstkowym. Dane z tych samych punktów API co dotychczasowy panel.
export const metadata: Metadata = { title: { absolute: pageTitle("Grań") } };

const WIDOKI: Widok[] = ["panorama", "obserwatorium"];

export default async function StronaKino({
  searchParams,
}: {
  searchParams: Promise<{ widok?: string | string[] }>;
}) {
  const { widok } = await searchParams;
  const poczatek = WIDOKI.find((w) => w === widok) ?? "intro";
  const teraz = new Date();
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const btc = przeglad.ok ? przeglad.data.items.find((i) => i.asset.symbol === "BTC") : undefined;

  const [ocena, swiece1h] = btc
    ? await Promise.all([pobierzOcene(btc.asset.id), pobierzSwiece(btc.asset.id, "1h")])
    : [null, null];
  const aktualna = ocena?.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const historia =
    aktualna && swiece1h?.ok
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
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = ostatniaSwieca ? godzinaUTC(koniecSwiecy(ostatniaSwieca)) : null;
  const ryzykoBtc = aktualna?.risk.level ?? null;
  const rezimBtc = aktualna?.regime ?? null;
  const podwyzszone = p ? p.ryzyko.podwyższone + p.ryzyko.wysokie : 0;

  const panorama = (
    <div className="kino-tresc">
      <header className="kino-tytul kino-tytul--scena">
        <p className="kino-kicker">Panorama grani · Przegląd rynku</p>
        <h1 className="kino-h1">Przegląd rynku</h1>
        {p ? (
          <>
            <p className="kino-lead" data-testid="zdanie-odpowiedz">
              Pary rosnące w ostatnich 24 h: {p.rosnace} z {p.pary}. Pary z ryzykiem podwyższonym
              albo wysokim: {podwyzszone}.
            </p>
            <p className="kino-drugorzedny">
              Stan na{" "}
              {ostatniaSwieca
                ? `${czasUTC(koniecSwiecy(ostatniaSwieca))} (koniec ostatniej pełnej świecy 1 h)`
                : "czas nieznany"}
            </p>
          </>
        ) : null}
      </header>
      {!przeglad.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={przeglad.blad} sekcja="Dane rynkowe" />
        </div>
      ) : !p ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych
            tytul="Brak danych rynkowych"
            powod="Ostatnie pobranie nie powiodło się albo trwa uzupełnianie historii."
          />
        </div>
      ) : (
        <>
          <section
            className="kino-panel kino-legenda"
            data-kino-panel
            aria-labelledby="legenda-tytul"
          >
            <h2 id="legenda-tytul" className="kino-h3">
              Jak czytać scenę
            </h2>
            <dl className="kino-legenda__lista">
              <div>
                <dt>Pogoda</dt>
                <dd>reżim rynku BTC: {rezimBtc ? rezim(rezimBtc) : "brak aktualnej oceny"}</dd>
              </div>
              <div>
                <dt>Wiatr</dt>
                <dd>ryzyko BTC: {ryzykoBtc ?? "brak aktualnej oceny (bezwietrznie)"}</dd>
              </div>
              <div>
                <dt>Smugi z dolin</dt>
                <dd>
                  dostawa danych z OKX i Bybit, świece 1 h; ostatnia do {czasDanych ?? "—"} UTC
                </dd>
              </div>
            </dl>
          </section>
          <section className="kino-statystyki" aria-label="Podsumowanie rynku">
            <div className="kino-panel kino-stat" data-kino-panel>
              <p className="kino-stat__etykieta">Rosnące w 24 h</p>
              <p className="kino-stat__wartosc liczby">
                {p.rosnace}
                <span className="kino-stat__z"> / {p.pary}</span>
              </p>
            </div>
            <div className="kino-panel kino-stat" data-kino-panel>
              <p className="kino-stat__etykieta">Ryzyko podwyższone lub wysokie</p>
              <p className="kino-stat__wartosc liczby">
                {podwyzszone}
                <span className="kino-stat__z"> / {p.pary - p.bezOceny} z oceną</span>
              </p>
            </div>
            <div className="kino-panel kino-stat" data-kino-panel>
              <p className="kino-stat__etykieta">Reżim BTC</p>
              <p className="kino-stat__wartosc kino-stat__wartosc--slowo">
                {p.rezimBtc ? rezim(p.rezimBtc) : "brak oceny"}
              </p>
            </div>
            <div className="kino-panel kino-stat" data-kino-panel>
              <p className="kino-stat__etykieta">Dane aktualne</p>
              <p className="kino-stat__wartosc liczby">
                {p.daneAktualne}
                <span className="kino-stat__z"> / {p.pary} par</span>
              </p>
            </div>
          </section>
          <section className="kino-panel kino-panel--tabela" data-kino-panel aria-label="Pary">
            <TabelaPrzegladu wiersze={w} szukaj="" />
          </section>
        </>
      )}
    </div>
  );

  const obserwatorium = (
    <div className="kino-tresc">
      <header className="kino-tytul">
        <p className="kino-kicker">Obserwatorium · Strona aktywa</p>
        <h1 className="kino-h1">
          BTC <span className="kino-h1__dopisek">{btc?.asset.name ?? "Bitcoin"}</span>
        </h1>
        {btc ? (
          <p className="kino-lead liczby">
            {cena(btc.close)} USDT{" "}
            <span className="kino-drugorzedny">
              · zmiana 24 h <ZmianaProcentowa wartosc={btc.change_24h} />
            </span>
          </p>
        ) : null}
        {btc ? (
          <p className="kino-drugorzedny">
            Dane: {jakoscDanych(btc.dq_status)} · ostatnia świeca {czasUTC(btc.ts)}–
            {godzinaUTC(koniecSwiecy(btc.ts))}
          </p>
        ) : null}
      </header>
      <div className="kino-obserwatorium">
        <section
          className="kino-panel kino-panel--stozek"
          data-kino-panel
          aria-labelledby="stozek-tytul"
        >
          <h2 id="stozek-tytul" className="kino-h3">
            Scenariusze ceny na 24 h
          </h2>
          {stozek && aktualna && historia ? (
            <>
              <p className="kino-drugorzedny">
                Każda cząstka to jeden możliwy scenariusz ceny za 24 h; gęstsza mgła = bardziej
                prawdopodobny. Pasmo 5–95% z kwantyli oceny z {czasUTC(aktualna.as_of)}, po lewej
                cena z ostatnich 72 h.
              </p>
              <StozekKino
                zamkniecia={stozek.zamkniecia}
                zamkniecie={stozek.zamkniecie}
                q={stozek.q}
              />
              <div data-kino-zapas hidden>
                <StozekScenariuszy historia={historia} kwantyle={stozek.q} asOf={aktualna.as_of} />
              </div>
            </>
          ) : (
            <StanBrakDanych
              tytul="Brak scenariuszy"
              powod="Stożek pojawia się razem z aktualną oceną łączną i historią ceny do chwili oceny."
            />
          )}
        </section>
        <div className="kino-kolumna">
          <div className="kino-panel" data-kino-panel>
            <KartaOceny
              ocena={ocena?.ok ? ocena.data : null}
              teraz={teraz}
              liczbaAgentow={KOLEJNOSC_AGENTOW.length}
            />
          </div>
          <div className="kino-panel" data-kino-panel>
            <PasekRyzyka ryzyko={aktualna?.risk ?? null} />
          </div>
        </div>
      </div>
      {btc ? (
        <p className="kino-dalej">
          <Link href={`/aktywa/${btc.asset.id}`}>
            Pełna strona aktywa: wykres świecowy, wskaźniki, dowody i agenci
          </Link>
        </p>
      ) : null}
    </div>
  );

  return (
    <Kino
      poczatek={poczatek}
      panorama={panorama}
      obserwatorium={obserwatorium}
      baner={<BanerPorady />}
      stopka={<Stopka />}
      dane={{ ryzykoBtc, stozek, czasDanych }}
    />
  );
}
