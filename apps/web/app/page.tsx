import type { Metadata } from "next";
import { GranZmian } from "@/components/kino/GranZmian";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Podpowiedz } from "@/components/Podpowiedz";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { pobierzOcene, pobierzPrzeglad } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { rezim } from "@/lib/etykiety";
import { czas, godzina, koniecSwiecy } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { kolejnoscGrani } from "@/lib/kino/uklad";
import { czyAktualna } from "@/lib/ocena";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";

// Panorama grani = Przegląd rynku w kinowym frontendzie (wizja „Grań”,
// docs/frontend-kinowy/wizja.md). Pierwsze wejście wita intro z kozą (bez intro: `?intro=0`
// albo wyszukiwanie). Dane z tych samych punktów API co dotychczasowy przegląd rynku.
/** Jak reżim BTC zmienia światło tła Panoramy (`kino.css`, `data-kino-pogoda`). */
const POGODA: Record<string, string> = {
  trend_up: "przejrzyście",
  trend_down: "przygaszone światło",
  range: "mgła",
  high_volatility: "drgająca mgła",
  crisis: "mrok",
};

export const metadata: Metadata = { title: { absolute: pageTitle("Przegląd rynku") } };

export default async function PanoramaGrani({
  searchParams,
}: {
  searchParams: Promise<{ szukaj?: string | string[]; intro?: string | string[] }>;
}) {
  const { szukaj, intro } = await searchParams;
  const fraza = typeof szukaj === "string" ? szukaj.slice(0, 40) : "";
  const teraz = new Date();
  const strefa = await strefaZadania();
  const przeglad = await pobierzPrzeglad();
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const btc = przeglad.ok ? przeglad.data.items.find((i) => i.asset.symbol === "BTC") : undefined;

  // wiatr sceny = ryzyko z aktualnej oceny BTC (ta sama ocena co na stronie aktywa)
  const ocena = btc ? await pobierzOcene(btc.asset.id) : null;
  const aktualna = ocena?.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa);
  const ryzykoBtc = aktualna?.risk.level ?? null;
  const podwyzszone = p ? p.ryzyko.podwyższone + p.ryzyko.wysokie : 0;
  // grań rynku: pary z danymi o zmianie 24 h, od największego wzrostu (jak „Grań rynku”)
  const gran = kolejnoscGrani(w);
  const zOcena = p ? p.pary - p.bezOceny : 0;
  // pogoda w tle = reżim BTC z aktualnej oceny (wizja „Grań”: przejrzyście, mrok, mgła…)
  const rezimBtc = p?.rezimBtc ?? null;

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
                ? `${czas(koniecSwiecy(ostatniaSwieca), strefa)} (koniec ostatniej pełnej świecy 1 h, ${godzina(ostatniaSwieca, strefa)}–${godzina(koniecSwiecy(ostatniaSwieca), strefa)})`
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
              <div>
                <dt>Pogoda (światło tła)</dt>
                <dd>
                  reżim BTC:{" "}
                  {rezimBtc
                    ? `${rezim(rezimBtc)} (${POGODA[rezimBtc] ?? "bez zmian"})`
                    : "brak oceny (bez pogody)"}
                </dd>
              </div>
            </dl>
          </section>
          <section className="kino-statystyki" aria-label="Podsumowanie rynku">
            <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-rezim">
              <p className="kino-stat__etykieta">
                Reżim rynku (BTC){" "}
                <Podpowiedz tresc="Stan rynku rozpoznany przez agenta Reżim dla BTC: trend wzrostowy, trend spadkowy, ruch boczny, wysoka zmienność albo kryzys." />
              </p>
              {p.rezimBtc ? (
                <p className="kino-stat__wartosc kino-stat__wartosc--slowo">{rezim(p.rezimBtc)}</p>
              ) : (
                <p className="kino-stat__brak">
                  {p.rezimBtcZnany ? "agent Reżim nie podał stanu" : "brak aktualnej oceny BTC"}
                </p>
              )}
            </div>
            <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-ryzyko">
              <p className="kino-stat__etykieta">Ryzyko (liczba par)</p>
              {zOcena === 0 ? (
                <p className="kino-stat__brak">brak aktualnych ocen</p>
              ) : (
                <dl className="licznik kino-licznik">
                  <div>
                    <dt>
                      <span
                        className="znacznik-ryzyka znacznik-ryzyka--niskie"
                        aria-hidden="true"
                      />
                      niskie
                    </dt>
                    <dd className="liczby">{p.ryzyko.niskie}</dd>
                  </div>
                  <div>
                    <dt>
                      <span
                        className="znacznik-ryzyka znacznik-ryzyka--podwyzszone"
                        aria-hidden="true"
                      />
                      podwyższone
                    </dt>
                    <dd className="liczby">{p.ryzyko.podwyższone}</dd>
                  </div>
                  <div>
                    <dt>
                      <span
                        className="znacznik-ryzyka znacznik-ryzyka--wysokie"
                        aria-hidden="true"
                      />
                      wysokie
                    </dt>
                    <dd className="liczby">{p.ryzyko.wysokie}</dd>
                  </div>
                </dl>
              )}
              {p.bezOceny > 0 && zOcena > 0 ? (
                <p className="kino-stat__dopisek">bez aktualnej oceny: {p.bezOceny}</p>
              ) : null}
            </div>
            <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-kierunek">
              <p className="kino-stat__etykieta">Rosnące i spadające (24 h)</p>
              <dl className="licznik kino-licznik">
                <div>
                  <dt className="kierunek-wzrost">▲ rosnące</dt>
                  <dd className="liczby">{p.rosnace}</dd>
                </div>
                <div>
                  <dt className="kierunek-spadek">▼ spadające</dt>
                  <dd className="liczby">{p.spadajace}</dd>
                </div>
                <div>
                  <dt className="kierunek-neutralny">■ bez zmiany</dt>
                  <dd className="liczby">{p.bezZmiany}</dd>
                </div>
              </dl>
              {p.bezDanychZmiany > 0 ? (
                <p className="kino-stat__dopisek">brak danych o zmianie: {p.bezDanychZmiany}</p>
              ) : null}
            </div>
            <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-jakosc">
              <p className="kino-stat__etykieta">
                Jakość danych{" "}
                <Podpowiedz tresc="Liczba par, dla których ostatnie świece przeszły kontrole jakości i są aktualne." />
              </p>
              <p className="kino-stat__wartosc liczby">
                {p.daneAktualne}
                <span className="kino-stat__z">/{p.pary}</span>
              </p>
              <p className="kino-stat__dopisek">par z danymi aktualnymi</p>
            </div>
          </section>
          {gran.length > 0 ? (
            <section
              className="kino-panel kino-panel--gran"
              data-kino-panel
              aria-label="Grań rynku"
            >
              <GranZmian pary={gran} bezDanych={w.length - gran.length} />
            </section>
          ) : null}
          <section className="kino-panel kino-panel--tabela" data-kino-panel aria-label="Pary">
            {/* klucz: nowa fraza z wyszukiwarki w nagłówku (ta sama zakładka, bez przeładowania)
                ustawia filtr tabeli od nowa */}
            <TabelaPrzegladu key={fraza} wiersze={w} szukaj={fraza} />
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
        intro={szukaj === undefined && intro !== "0"}
      />
    </>
  );
}
