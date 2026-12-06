import type { Metadata } from "next";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { pobierzOcene, pobierzPrzeglad } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { rezim } from "@/lib/etykiety";
import { czasUTC, godzinaUTC, koniecSwiecy } from "@/lib/format";
import { czyAktualna } from "@/lib/ocena";
import { podsumowanie, wiersze } from "@/lib/przeglad";

// Panorama grani = Przegląd rynku w kinowym frontendzie (wizja „Grań”,
// docs/frontend-kinowy/wizja.md). Pierwsze wejście wita intro z kozą (bez intro: `?intro=0`
// albo wyszukiwanie). Dane z tych samych punktów API co dotychczasowy przegląd rynku.
export const metadata: Metadata = { title: { absolute: pageTitle("Przegląd rynku") } };

export default async function PanoramaGrani({
  searchParams,
}: {
  searchParams: Promise<{ szukaj?: string | string[]; intro?: string | string[] }>;
}) {
  const { szukaj, intro } = await searchParams;
  const fraza = typeof szukaj === "string" ? szukaj.slice(0, 40) : "";
  const teraz = new Date();
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const btc = przeglad.ok ? przeglad.data.items.find((i) => i.asset.symbol === "BTC") : undefined;

  // wiatr sceny = ryzyko z aktualnej oceny BTC (ta sama ocena co na stronie aktywa)
  const ocena = btc ? await pobierzOcene(btc.asset.id) : null;
  const aktualna = ocena?.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = ostatniaSwieca ? godzinaUTC(koniecSwiecy(ostatniaSwieca)) : null;
  const ryzykoBtc = aktualna?.risk.level ?? null;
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
                <dt>Wiatr (dryf drobin)</dt>
                <dd>ryzyko BTC: {ryzykoBtc ?? "brak aktualnej oceny (bezwietrznie)"}</dd>
              </div>
              <div>
                <dt>Nurty wzdłuż grani</dt>
                <dd>dostawa danych z OKX i Bybit, świece 1 h; ostatnia do {czasDanych ?? "—"}</dd>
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
            <TabelaPrzegladu wiersze={w} szukaj={fraza} />
          </section>
        </>
      )}
    </div>
  );

  return (
    <>
      {panorama}
      <MiejsceSceny
        miejsce="panorama"
        dane={{ ryzyko: ryzykoBtc, stozek: null, czasDanych }}
        intro={szukaj === undefined && intro !== "0"}
      />
    </>
  );
}
